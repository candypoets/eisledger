from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Protocol

from .agent_runner import run_job
from .acceptance_profile import profile_for_job
from .pipeline import limits

JEV_KEY_ENV = "EISLEDGER_JEV_KEY_FILE"
JEV_KEY_MOUNT = "/run/secrets/jev.key"


class AgentRuntime(Protocol):
    def run(
        self,
        job_path: Path,
        host_job_dir: Path,
        host_workspace: Path,
        host_odoo_secret: Path | None = None,
    ) -> dict: ...


class LocalAgentRuntime:
    def run(
        self,
        job_path: Path,
        host_job_dir: Path,
        host_workspace: Path,
        host_odoo_secret: Path | None = None,
    ) -> dict:
        return run_job(job_path)


class DockerAgentRuntime:
    def __init__(
        self,
        image: str,
        engine: str,
        network: str,
        egress_network: str | None,
        timeout_seconds: int,
        codex_home: Path,
        host_codex_home: Path,
    ):
        self.image = image
        self.engine = engine
        self.network = network
        self.egress_network = egress_network
        self.timeout_seconds = timeout_seconds
        self.codex_home = codex_home
        self.host_codex_home = host_codex_home

    def run(
        self,
        job_path: Path,
        host_job_dir: Path,
        host_workspace: Path,
        host_odoo_secret: Path | None = None,
    ) -> dict:
        import docker

        volumes = {
            str(host_workspace): {"bind": "/workspace", "mode": "rw"},
            str(host_job_dir): {"bind": "/run/job", "mode": "rw"},
        }
        # Per-session limit; the pipeline limit bounds the job and this wait.
        pipeline_seconds = int(limits.pipeline_seconds(
            {limits.PIPELINE_ENV: os.getenv(limits.PIPELINE_ENV, "")},
            session=self.timeout_seconds,
        ))
        environment = {
            "EISLEDGER_WORKSPACE": "/workspace",
            "EISLEDGER_AGENT_ENGINE": self.engine,
            "EISLEDGER_AGENT_TIMEOUT_SECONDS": str(self.timeout_seconds),
            limits.PIPELINE_ENV: str(pipeline_seconds),
            # The runner refuses to start sessions unless it can run them as
            # another uid (pipeline/isolation.py).
            "EISLEDGER_SESSION_ISOLATION": "required",
            "EISLEDGER_COMPANY_RESEARCH_URL": os.getenv(
                "EISLEDGER_COMPANY_RESEARCH_URL", "http://company-research:8080"
            ),
        }
        if self.engine == "codex":
            model, reasoning = profile_for_job(job_path)
            if reasoning is not None:
                environment.update({
                    "EISLEDGER_ACCEPTANCE_CODEX_MODEL": model,
                    "EISLEDGER_ACCEPTANCE_CODEX_REASONING_EFFORT": reasoning,
                    "EISLEDGER_SIMULATION_MODE": "1",
                    "EISLEDGER_MAIL_MODE": "mock",
                })
            if not self.codex_home.is_dir():
                raise RuntimeError(
                    "Codex profile directory is not initialized; run the boundary setup"
                )
            volumes[str(self.host_codex_home)] = {
                "bind": "/run/codex",
                "mode": "rw",
            }
            environment["CODEX_HOME"] = "/run/codex"
        if host_odoo_secret is not None:
            volumes[str(host_odoo_secret)] = {
                "bind": "/run/secrets/odoo.json",
                "mode": "ro",
            }
            environment["EISLEDGER_ODOO_SECRET"] = "/run/secrets/odoo.json"
            job = json.loads(job_path.read_text(encoding="utf-8"))
            environment["EISLEDGER_TENANT_ID"] = job["tenant"]["id"]
            environment["EISLEDGER_ODOO_DATABASE"] = job["tenant"]["odoo_database"]
        # Orchestrator-owned host path of the TypeSafe (Jev) key; empty means no Jev.
        # Private (0600/0400) on the host: owned by root (the runner keeps a
        # runner-only copy) or by the runner uid. Sessions cannot read it.
        host_jev_key = os.getenv(JEV_KEY_ENV, "").strip()
        if host_jev_key:
            volumes[host_jev_key] = {"bind": JEV_KEY_MOUNT, "mode": "ro"}
            environment[JEV_KEY_ENV] = JEV_KEY_MOUNT
        kwargs = {
            "image": self.image,
            "command": ["/run/job/job.json"],
            "read_only": True,
            "volumes": volumes,
            "environment": environment,
            "labels": {
                "com.eisledger.role": "agent-job",
                "com.eisledger.job": job_path.parent.name,
            },
            "mem_limit": "1g",
            "nano_cpus": 2_000_000_000,
            "pids_limit": 256,
            # Starts as root only to split runner (10001) from sessions (10003):
            # SETUID/SETGID and nothing else (no DAC override, no chown).
            "user": "0:0",
            "cap_drop": ["ALL"],
            "cap_add": ["SETUID", "SETGID"],
            "security_opt": ["no-new-privileges:true"],
            # Reaps session processes the runner kills after each session.
            "init": True,
            # Private Codex transcripts share this tmpfs with CLI scratch data.
            # Allocated on demand, within the existing 1 GiB container RAM cap.
            "tmpfs": {"/tmp": "rw,noexec,nosuid,size=512m"},
        }
        if self.network == "none":
            kwargs["network_mode"] = "none"
        else:
            kwargs["network"] = self.network
        client = docker.from_env()
        container = None
        try:
            container = client.containers.create(**kwargs)
            if self.egress_network:
                client.networks.get(self.egress_network).connect(container)
            container.start()
            response = container.wait(
                timeout=pipeline_seconds + limits.CONTAINER_GRACE_SECONDS
            )
            if response.get("StatusCode") != 0:
                logs = container.logs(tail=200).decode("utf-8", errors="replace")
                raise RuntimeError(f"Agent exited with {response.get('StatusCode')}: {logs}")
            result_path = job_path.parent / "result.json"
            if not result_path.exists():
                raise RuntimeError("Agent completed without result.json")
            return json.loads(result_path.read_text(encoding="utf-8"))
        except Exception:
            if container is not None:
                try:
                    container.kill()
                except Exception:
                    pass
            raise
        finally:
            if container is not None:
                try:
                    container.remove(force=True)
                except Exception:
                    pass
            client.close()


def build_runtime(
    kind: str,
    image: str,
    engine: str,
    network: str,
    egress_network: str | None,
    timeout_seconds: int,
    codex_home: Path,
    host_codex_home: Path,
) -> AgentRuntime:
    if kind == "local":
        return LocalAgentRuntime()
    if kind == "docker":
        return DockerAgentRuntime(
            image,
            engine,
            network,
            egress_network,
            timeout_seconds,
            codex_home,
            host_codex_home,
        )
    raise ValueError(f"Unknown agent runtime: {kind}")
