from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from .util import normalize_email
from .stripe_sandbox import StripeSandboxSettings


_AUTHSERV_ID = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62})(?:\.[a-z0-9](?:[a-z0-9-]{0,62}))*$")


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
    workspace_uid: int | None
    workspace_gid: int | None
    free_usage_budget_usd: str = "1.00"
    subscription_enforcement: bool = False
    ecdf_allocator_database: Path | None = None
    ecdf_allocator_url: str | None = None
    vault_reader_gid: int | None = None
    mail_mode: str = "mock"
    simulation_mode: bool = False
    imap_host: str | None = None
    imap_port: int | None = None
    imap_tls_mode: str | None = None
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_tls_mode: str | None = None
    mail_username: str | None = field(default=None, repr=False)
    mail_password: str | None = field(default=None, repr=False)
    imap_mailbox: str | None = None
    mail_sender: str | None = None
    mail_poll_interval_seconds: float = 30.0
    mail_authentication_mode: str = "synthetic"
    trusted_authserv_ids: tuple[str, ...] = ()
    auth_results_receiver_guarantee: bool = False
    verification_expiry_hours: int = 24
    verification_resend_cooldown_seconds: int = 3600
    verification_max_resends: int = 2
    vault_base_url: str | None = None
    vault_public_root: Path | None = None
    vault_control_socket: Path | None = None
    vault_magic_link_minutes: int = 60
    vault_session_hours: int = 8
    vault_grant_minutes: int = 5
    vault_resend_cooldown_seconds: int = 60
    review_enabled: bool = False
    review_control_socket: Path | None = None
    stripe_sandbox: StripeSandboxSettings | None = field(default=None, repr=False)

    @property
    def database_path(self) -> Path:
        return self.data_root / "control" / "eisledger.sqlite3"

    @property
    def codex_home(self) -> Path:
        return self.data_root / "codex"

    @property
    def resolved_vault_public_root(self) -> Path:
        return self.vault_public_root or self.data_root / "vault-public"

    @property
    def resolved_vault_control_socket(self) -> Path:
        return self.vault_control_socket or self.data_root / "control" / "vault.sock"

    @property
    def resolved_review_control_socket(self) -> Path:
        return self.review_control_socket or self.data_root / "control" / "review.sock"

    @property
    def vault_enabled(self) -> bool:
        return bool(self.vault_base_url)

    def validate_allocator(self) -> None:
        from urllib.parse import urlsplit
        if bool(self.ecdf_allocator_database) != bool(self.ecdf_allocator_url):
            raise ValueError("Allocator database and URL must be configured together")
        if self.ecdf_allocator_url:
            parsed = urlsplit(self.ecdf_allocator_url)
            if (parsed.scheme not in {"http", "https"} or not parsed.hostname
                    or parsed.username or parsed.password or parsed.query or parsed.fragment
                    or parsed.path not in {"", "/"}):
                raise ValueError("Allocator URL must be a credential-free HTTP(S) base URL")
            if not self.ecdf_allocator_database.is_absolute():
                raise ValueError("Allocator database must be an absolute shared path")

    def validate_mail(self) -> None:
        if self.mail_mode not in {"mock", "imap_smtp"}:
            raise ValueError(
                "EISLEDGER_MAIL_MODE must be 'mock' or 'imap_smtp'"
            )
        if self.verification_expiry_hours <= 0:
            raise ValueError("EISLEDGER_VERIFICATION_EXPIRY_HOURS must be positive")
        if self.verification_resend_cooldown_seconds < 0:
            raise ValueError(
                "EISLEDGER_VERIFICATION_RESEND_COOLDOWN_SECONDS cannot be negative"
            )
        if self.verification_max_resends < 0:
            raise ValueError("EISLEDGER_VERIFICATION_MAX_RESENDS cannot be negative")
        if self.vault_magic_link_minutes <= 0:
            raise ValueError("EISLEDGER_VAULT_MAGIC_LINK_MINUTES must be positive")
        if self.vault_session_hours <= 0:
            raise ValueError("EISLEDGER_VAULT_SESSION_HOURS must be positive")
        if self.vault_grant_minutes <= 0:
            raise ValueError("EISLEDGER_VAULT_GRANT_MINUTES must be positive")
        if self.vault_resend_cooldown_seconds < 0:
            raise ValueError(
                "EISLEDGER_VAULT_RESEND_COOLDOWN_SECONDS cannot be negative"
            )
        if self.vault_base_url and not self.vault_base_url.startswith(
            ("https://", "http://127.0.0.1", "http://localhost")
        ):
            raise ValueError(
                "EISLEDGER_VAULT_BASE_URL must use HTTPS outside local tests"
            )
        if self.mail_mode == "mock":
            if self.mail_authentication_mode != "synthetic":
                raise ValueError(
                    "Mock mail mode requires EISLEDGER_MAIL_AUTHENTICATION_MODE=synthetic"
                )
            return
        required = {
            "EISLEDGER_IMAP_HOST": self.imap_host,
            "EISLEDGER_IMAP_PORT": self.imap_port,
            "EISLEDGER_IMAP_TLS_MODE": self.imap_tls_mode,
            "EISLEDGER_SMTP_HOST": self.smtp_host,
            "EISLEDGER_SMTP_PORT": self.smtp_port,
            "EISLEDGER_SMTP_TLS_MODE": self.smtp_tls_mode,
            "EISLEDGER_MAIL_USERNAME": self.mail_username,
            "EISLEDGER_MAIL_PASSWORD": self.mail_password,
            "EISLEDGER_IMAP_MAILBOX": self.imap_mailbox,
            "EISLEDGER_MAIL_SENDER": self.mail_sender,
        }
        missing = [name for name, value in required.items() if value is None or value == ""]
        if missing:
            raise ValueError(
                "Real mail mode requires: " + ", ".join(sorted(missing))
            )
        for name, mode in {
            "EISLEDGER_IMAP_TLS_MODE": self.imap_tls_mode,
            "EISLEDGER_SMTP_TLS_MODE": self.smtp_tls_mode,
        }.items():
            if mode not in {"implicit", "starttls", "plain"}:
                raise ValueError(
                    f"{name} must be 'implicit', 'starttls', or 'plain'"
                )
        if not 1 <= int(self.imap_port) <= 65535:
            raise ValueError("EISLEDGER_IMAP_PORT must be between 1 and 65535")
        if not 1 <= int(self.smtp_port) <= 65535:
            raise ValueError("EISLEDGER_SMTP_PORT must be between 1 and 65535")
        if self.mail_poll_interval_seconds <= 0:
            raise ValueError("EISLEDGER_MAIL_POLL_INTERVAL_SECONDS must be positive")
        if self.mail_authentication_mode != "authentication_results":
            raise ValueError(
                "Real mail mode requires "
                "EISLEDGER_MAIL_AUTHENTICATION_MODE=authentication_results"
            )
        if not self.trusted_authserv_ids:
            raise ValueError(
                "Real mail mode requires EISLEDGER_MAIL_TRUSTED_AUTHSERV_IDS"
            )
        if len(set(self.trusted_authserv_ids)) != len(self.trusted_authserv_ids):
            raise ValueError("EISLEDGER_MAIL_TRUSTED_AUTHSERV_IDS contains duplicates")
        if any(
            value != value.lower()
            or len(value) > 253
            or _AUTHSERV_ID.fullmatch(value) is None
            for value in self.trusted_authserv_ids
        ):
            raise ValueError("EISLEDGER_MAIL_TRUSTED_AUTHSERV_IDS is invalid")
        if not self.auth_results_receiver_guarantee:
            raise ValueError(
                "Real mail mode requires the receiver header-stripping guarantee"
            )
        normalize_email(str(self.mail_sender))

    @classmethod
    def from_env(cls) -> "Settings":
        data_root = Path(os.getenv("EISLEDGER_DATA_ROOT", "./runtime")).resolve()
        host_root = Path(os.getenv("EISLEDGER_HOST_DATA_ROOT", str(data_root))).resolve()
        mail_mode = os.getenv("EISLEDGER_MAIL_MODE", "mock").strip().lower()
        authentication_mode = (
            os.getenv("EISLEDGER_MAIL_AUTHENTICATION_MODE")
            or ("synthetic" if mail_mode == "mock" else "")
        ).strip().lower()
        trusted_authserv_ids = tuple(
            value.strip().lower()
            for value in os.getenv("EISLEDGER_MAIL_TRUSTED_AUTHSERV_IDS", "").split(",")
            if value.strip()
        )
        settings = cls(
            stripe_sandbox=StripeSandboxSettings.from_env(
                simulation_mode=os.getenv("EISLEDGER_SIMULATION_MODE", "0") == "1"
            ),
            free_usage_budget_usd=os.getenv("EISLEDGER_FREE_USAGE_BUDGET_USD", "1.00"),
            subscription_enforcement=os.getenv("EISLEDGER_SUBSCRIPTION_ENFORCEMENT", "0") == "1",
            ecdf_allocator_database=Path(os.environ["EISLEDGER_ECDF_ALLOCATOR_DATABASE"])
            if os.getenv("EISLEDGER_ECDF_ALLOCATOR_DATABASE") else None,
            ecdf_allocator_url=(os.getenv("EISLEDGER_ECDF_ALLOCATOR_URL") or "").rstrip("/") or None,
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
            workspace_uid=_optional_int("EISLEDGER_WORKSPACE_UID"),
            workspace_gid=_optional_int("EISLEDGER_WORKSPACE_GID"),
            vault_reader_gid=_optional_int("EISLEDGER_VAULT_READER_GID"),
            mail_mode=mail_mode,
            simulation_mode=os.getenv("EISLEDGER_SIMULATION_MODE", "0") == "1",
            imap_host=os.getenv("EISLEDGER_IMAP_HOST") or None,
            imap_port=_optional_int("EISLEDGER_IMAP_PORT"),
            imap_tls_mode=(os.getenv("EISLEDGER_IMAP_TLS_MODE") or "").strip().lower()
            or None,
            smtp_host=os.getenv("EISLEDGER_SMTP_HOST") or None,
            smtp_port=_optional_int("EISLEDGER_SMTP_PORT"),
            smtp_tls_mode=(os.getenv("EISLEDGER_SMTP_TLS_MODE") or "").strip().lower()
            or None,
            mail_username=os.getenv("EISLEDGER_MAIL_USERNAME") or None,
            mail_password=os.getenv("EISLEDGER_MAIL_PASSWORD") or None,
            imap_mailbox=os.getenv("EISLEDGER_IMAP_MAILBOX") or None,
            mail_sender=os.getenv("EISLEDGER_MAIL_SENDER") or None,
            mail_poll_interval_seconds=float(
                os.getenv("EISLEDGER_MAIL_POLL_INTERVAL_SECONDS", "30")
            ),
            mail_authentication_mode=authentication_mode,
            trusted_authserv_ids=trusted_authserv_ids,
            auth_results_receiver_guarantee=(
                os.getenv("EISLEDGER_MAIL_AUTH_RESULTS_RECEIVER_GUARANTEE", "")
                == "receiver_strips_forged"
            ),
            verification_expiry_hours=int(
                os.getenv("EISLEDGER_VERIFICATION_EXPIRY_HOURS", "24")
            ),
            verification_resend_cooldown_seconds=int(
                os.getenv(
                    "EISLEDGER_VERIFICATION_RESEND_COOLDOWN_SECONDS", "3600"
                )
            ),
            verification_max_resends=int(
                os.getenv("EISLEDGER_VERIFICATION_MAX_RESENDS", "2")
            ),
            vault_base_url=(os.getenv("EISLEDGER_VAULT_BASE_URL") or "").rstrip("/")
            or None,
            vault_public_root=Path(os.environ["EISLEDGER_VAULT_PUBLIC_ROOT"])
            if os.getenv("EISLEDGER_VAULT_PUBLIC_ROOT")
            else None,
            vault_control_socket=Path(os.environ["EISLEDGER_VAULT_CONTROL_SOCKET"])
            if os.getenv("EISLEDGER_VAULT_CONTROL_SOCKET")
            else None,
            vault_magic_link_minutes=int(
                os.getenv("EISLEDGER_VAULT_MAGIC_LINK_MINUTES", "60")
            ),
            vault_session_hours=int(
                os.getenv("EISLEDGER_VAULT_SESSION_HOURS", "8")
            ),
            vault_grant_minutes=int(
                os.getenv("EISLEDGER_VAULT_GRANT_MINUTES", "5")
            ),
            vault_resend_cooldown_seconds=int(
                os.getenv("EISLEDGER_VAULT_RESEND_COOLDOWN_SECONDS", "60")
            ),
            review_enabled=os.getenv("EISLEDGER_REVIEW_ENABLED", "0") == "1",
            review_control_socket=Path(os.environ["EISLEDGER_REVIEW_CONTROL_SOCKET"])
            if os.getenv("EISLEDGER_REVIEW_CONTROL_SOCKET")
            else None,
        )
        settings.validate_allocator()
        settings.validate_mail()
        return settings
