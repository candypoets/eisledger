from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _optional_int(name: str) -> int | None:
    value = os.getenv(name)
    return int(value) if value else None


@dataclass(frozen=True)
class Settings:
    data_root: Path
    host_data_root: Path
    agent_image: str
    agent_runtime: str
    agent_engine: str
    agent_network: str
    agent_egress_network: str | None
    agent_timeout_seconds: int
    host_codex_home: Path
    odoo_provisioner: str
    odoo_url: str
    odoo_api_network: str
    odoo_bootstrap_image: str
    odoo_bootstrap_network: str
    odoo_host_env_file: Path
    odoo_host_addons: Path
    odoo_host_data: Path
    auto_bootstrap_unknown_senders: bool
    workspace_uid: int | None
    workspace_gid: int | None

    @property
    def database_path(self) -> Path:
        return self.data_root / "control" / "eisledger.sqlite3"

    @property
    def codex_home(self) -> Path:
        return self.data_root / "codex"

    @classmethod
    def from_env(cls) -> "Settings":
        data_root = Path(os.getenv("EISLEDGER_DATA_ROOT", "./runtime")).resolve()
        host_root = Path(os.getenv("EISLEDGER_HOST_DATA_ROOT", str(data_root))).resolve()
        return cls(
            data_root=data_root,
            host_data_root=host_root,
            agent_image=os.getenv("EISLEDGER_AGENT_IMAGE", "eisledger-agent:local"),
            agent_runtime=os.getenv("EISLEDGER_AGENT_RUNTIME", "local"),
            agent_engine=os.getenv("EISLEDGER_AGENT_ENGINE", "deterministic"),
            agent_network=os.getenv("EISLEDGER_AGENT_NETWORK", "none"),
            agent_egress_network=os.getenv("EISLEDGER_AGENT_EGRESS_NETWORK") or None,
            agent_timeout_seconds=int(os.getenv("EISLEDGER_AGENT_TIMEOUT_SECONDS", "300")),
            host_codex_home=Path(
                os.getenv("EISLEDGER_HOST_CODEX_HOME", "/srv/eisledger/codex")
            ),
            odoo_provisioner=os.getenv("EISLEDGER_ODOO_PROVISIONER", "mock"),
            odoo_url=os.getenv("EISLEDGER_ODOO_URL", "http://odoo-app:8069"),
            odoo_api_network=os.getenv(
                "EISLEDGER_ODOO_API_NETWORK", "eisledger-odoo-api"
            ),
            odoo_bootstrap_image=os.getenv(
                "EISLEDGER_ODOO_BOOTSTRAP_IMAGE",
                "eisledger-odoo-bootstrap:local",
            ),
            odoo_bootstrap_network=os.getenv(
                "EISLEDGER_ODOO_BOOTSTRAP_NETWORK", "odoo-docker_default"
            ),
            odoo_host_env_file=Path(
                os.getenv("EISLEDGER_ODOO_HOST_ENV_FILE", "/root/odoo-docker/.env")
            ),
            odoo_host_addons=Path(
                os.getenv(
                    "EISLEDGER_ODOO_HOST_ADDONS", "/root/odoo-docker/odoo-addons"
                )
            ),
            odoo_host_data=Path(
                os.getenv("EISLEDGER_ODOO_HOST_DATA", "/root/odoo-docker/odoo-data")
            ),
            auto_bootstrap_unknown_senders=_bool(
                "EISLEDGER_AUTO_BOOTSTRAP_UNKNOWN_SENDERS", True
            ),
            workspace_uid=_optional_int("EISLEDGER_WORKSPACE_UID"),
            workspace_gid=_optional_int("EISLEDGER_WORKSPACE_GID"),
        )
