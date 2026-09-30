from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Protocol

from .agent_runner import run_job


class AgentRuntime(Protocol):
    def run(
        self,
        job_path: Path,
        host_job_dir: Path,
        host_workspace: Path,
        host_odoo_secret: Path | None = None,
    ) -> dict: ...


class LocalAgentRuntime:
    def __init__(self, engine: str = "deterministic"):
        self.engine = engine

    def run(
        self,
        job_path: Path,
        host_job_dir: Path,
        host_workspace: Path,
        host_odoo_secret: Path | None = None,
    ) -> dict:
        return run_job(job_path, engine=self.engine)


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
        host_typesafe_key_file: Path | None = None,
        host_openrouter_key_file: Path | None = None,
    ):
        self.image = image
        self.engine = engine
        self.network = network
        self.egress_network = egress_network
        self.timeout_seconds = timeout_seconds
        self.codex_home = codex_home
        self.host_codex_home = host_codex_home
        self.host_typesafe_key_file = host_typesafe_key_file
        self.host_openrouter_key_file = host_openrouter_key_file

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
        environment = {
            "EISLEDGER_WORKSPACE": "/workspace",
            "EISLEDGER_AGENT_ENGINE": self.engine,
            "EISLEDGER_COMPANY_RESEARCH_URL": os.getenv(
                "EISLEDGER_COMPANY_RESEARCH_URL", "http://company-research:8080"
            ),
        }
        if self.engine in {"codex", "jev"}:
            if not self.codex_home.is_dir():
                raise RuntimeError(
                    "Codex profile directory is not initialized; run the boundary setup"
                )
            volumes[str(self.host_codex_home)] = {
                "bind": "/run/codex",
                "mode": "rw",
            }
            environment["CODEX_HOME"] = "/run/codex"
            if self.host_typesafe_key_file is None:
                raise RuntimeError("Configure EISLEDGER_HOST_TYPESAFE_KEY_FILE for the tenant workflow engine")
            volumes[str(self.host_typesafe_key_file)] = {"bind": "/run/secrets/typesafe.key", "mode": "ro"}
            environment["EISLEDGER_TYPESAFE_KEY_FILE"] = "/run/secrets/typesafe.key"
            if self.host_openrouter_key_file is not None:
                volumes[str(self.host_openrouter_key_file)] = {"bind": "/run/secrets/openrouter.key", "mode": "ro"}
                environment["EISLEDGER_OPENROUTER_KEY_FILE"] = "/run/secrets/openrouter.key"
        if host_odoo_secret is not None:
            volumes[str(host_odoo_secret)] = {
                "bind": "/run/secrets/odoo.json",
                "mode": "ro",
            }
            environment["EISLEDGER_ODOO_SECRET"] = "/run/secrets/odoo.json"
            job = json.loads(job_path.read_text(encoding="utf-8"))
            environment["EISLEDGER_TENANT_ID"] = job["tenant"]["id"]
            environment["EISLEDGER_ODOO_DATABASE"] = job["tenant"]["odoo_database"]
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
            "cap_drop": ["ALL"],
            "security_opt": ["no-new-privileges:true"],
            "tmpfs": {"/tmp": "rw,noexec,nosuid,size=64m"},
        }
        if self.engine in {"codex", "jev"}:
            # Codex >=0.159 builds a bubblewrap sandbox even for read-only
            # shell tools. Docker's default seccomp/AppArmor mount restrictions
            # prevent its nested user namespace from starting. Retain the
            # default syscall policy, opening only namespace/mount operations.
            # The worker remains non-root, rootfs read-only, without capabilities,
            # Docker/PG access, or another tenant's mounts.
            profile = json.loads(Path(__file__).with_name("agent_seccomp.json").read_text())
            kwargs["security_opt"] += ["apparmor=unconfined", "seccomp=" + json.dumps(profile)]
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
            response = container.wait(timeout=self.timeout_seconds)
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
    host_typesafe_key_file: Path | None = None,
    host_openrouter_key_file: Path | None = None,
) -> AgentRuntime:
    if kind == "local":
        return LocalAgentRuntime(engine)
    if kind == "docker":
        return DockerAgentRuntime(
            image,
            engine,
            network,
            egress_network,
            timeout_seconds,
            codex_home,
            host_codex_home,
            host_typesafe_key_file,
            host_openrouter_key_file,
        )
    raise ValueError(f"Unknown agent runtime: {kind}")
