from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Protocol

from .agent_runner import run_job


class AgentRuntime(Protocol):
    def run(self, job_path: Path, host_job_dir: Path, host_workspace: Path) -> dict: ...


class LocalAgentRuntime:
    def run(self, job_path: Path, host_job_dir: Path, host_workspace: Path) -> dict:
        return run_job(job_path)


class DockerAgentRuntime:
    def __init__(self, image: str, network: str, timeout_seconds: int):
        self.image = image
        self.network = network
        self.timeout_seconds = timeout_seconds

    def run(self, job_path: Path, host_job_dir: Path, host_workspace: Path) -> dict:
        import docker

        client = docker.from_env()
        kwargs = {
            "image": self.image,
            "command": ["/run/job/job.json"],
            "detach": True,
            "remove": False,
            "read_only": True,
            "volumes": {
                str(host_workspace): {"bind": "/workspace", "mode": "rw"},
                str(host_job_dir): {"bind": "/run/job", "mode": "rw"},
            },
            "environment": {"EISLEDGER_WORKSPACE": "/workspace"},
            "labels": {
                "com.eisledger.role": "agent-job",
                "com.eisledger.job": job_path.parent.name,
            },
            "mem_limit": "512m",
            "nano_cpus": 1_000_000_000,
            "pids_limit": 128,
            "cap_drop": ["ALL"],
            "security_opt": ["no-new-privileges:true"],
            "tmpfs": {"/tmp": "rw,noexec,nosuid,size=64m"},
        }
        if self.network == "none":
            kwargs["network_mode"] = "none"
        else:
            kwargs["network"] = self.network
        container = client.containers.run(**kwargs)
        try:
            response = container.wait(timeout=self.timeout_seconds)
            if response.get("StatusCode") != 0:
                logs = container.logs(tail=200).decode("utf-8", errors="replace")
                raise RuntimeError(f"Agent exited with {response.get('StatusCode')}: {logs}")
            result_path = job_path.parent / "result.json"
            if not result_path.exists():
                raise RuntimeError("Agent completed without result.json")
            return json.loads(result_path.read_text(encoding="utf-8"))
        except Exception:
            try:
                container.kill()
            except Exception:
                pass
            raise
        finally:
            try:
                container.remove(force=True)
            except Exception:
                pass


def build_runtime(kind: str, image: str, network: str, timeout_seconds: int) -> AgentRuntime:
    if kind == "local":
        return LocalAgentRuntime()
    if kind == "docker":
        return DockerAgentRuntime(image, network, timeout_seconds)
    raise ValueError(f"Unknown agent runtime: {kind}")

