from __future__ import annotations

import json
import os
import re
import secrets
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import Settings

DATABASE_RE = re.compile(r"^acct_tnt_[a-f0-9]{20}$")
BOOTSTRAP_STAGE_RE = re.compile(r"^EISLEDGER_BOOTSTRAP_STAGE=([a-z_]+)$", re.MULTILINE)


class OdooProvisioningError(RuntimeError):
    def __init__(self, message: str, *, stage: str = "unknown", diagnostic: str = ""):
        super().__init__(message)
        self.stage = stage
        self.diagnostic = diagnostic


def sanitized_bootstrap_diagnostic(output: bytes) -> tuple[str, str]:
    """Return bounded operational stderr without retaining credential-like values."""
    text = output.decode("utf-8", errors="replace")[-4000:]
    stages = BOOTSTRAP_STAGE_RE.findall(text)
    stage = stages[-1] if stages else "unknown"
    text = re.sub(r"(?i)(password|token|secret)(\s*[=:]\s*)\S+", r"\1\2<redacted>", text)
    text = re.sub(r"(?i)(authorization:\s*bearer\s+)\S+", r"\1<redacted>", text)
    return stage, text[-4000:]


class OdooAuthenticationError(RuntimeError):
    pass


@dataclass(frozen=True)
class OdooCredentials:
    tenant_id: str
    url: str
    database: str
    username: str
    password: str

    @classmethod
    def from_file(
        cls,
        path: Path,
        *,
        expected_tenant_id: str | None = None,
        expected_database: str | None = None,
    ) -> "OdooCredentials":
        values = json.loads(path.read_text(encoding="utf-8"))
        required = {"tenant_id", "url", "database", "username", "password"}
        missing = sorted(required - values.keys())
        if missing:
            raise ValueError(f"Odoo secret is missing fields: {', '.join(missing)}")
        credentials = cls(**{key: values[key] for key in required})
        if expected_tenant_id and credentials.tenant_id != expected_tenant_id:
            raise ValueError("Odoo secret does not belong to this tenant")
        if expected_database and credentials.database != expected_database:
            raise ValueError("Odoo secret does not match the assigned database")
        if not DATABASE_RE.fullmatch(credentials.database):
            raise ValueError("Odoo database name is outside the tenant namespace")
        return credentials


class OdooClient:
    """Small JSON-RPC client bound to exactly one database."""

    def __init__(self, credentials: OdooCredentials, timeout: float = 15):
        self.credentials = credentials
        self.timeout = timeout
        self._uid: int | None = None
        self._request_id = 0

    def _call(self, service: str, method: str, args: list[Any]) -> Any:
        self._request_id += 1
        payload = json.dumps(
            {
                "jsonrpc": "2.0",
                "method": "call",
                "params": {"service": service, "method": method, "args": args},
                "id": self._request_id,
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            self.credentials.url.rstrip("/") + "/jsonrpc",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                result = json.loads(response.read())
        except (urllib.error.URLError, TimeoutError) as exc:
            raise OdooProvisioningError(f"Odoo HTTP connection failed: {exc}") from exc
        if result.get("error"):
            message = result["error"].get("data", {}).get("message") or result["error"].get(
                "message", "Odoo JSON-RPC error"
            )
            raise OdooProvisioningError(message)
        return result.get("result")

    def authenticate(self) -> int:
        uid = self._call(
            "common",
            "authenticate",
            [
                self.credentials.database,
                self.credentials.username,
                self.credentials.password,
                {},
            ],
        )
        if not uid:
            raise OdooAuthenticationError("Odoo rejected the tenant credentials")
        self._uid = int(uid)
        return self._uid

    def execute_kw(
        self, model: str, method: str, args: list[Any], kwargs: dict[str, Any] | None = None
    ) -> Any:
        uid = self._uid or self.authenticate()
        return self._call(
            "object",
            "execute_kw",
            [
                self.credentials.database,
                uid,
                self.credentials.password,
                model,
                method,
                args,
                kwargs or {},
            ],
        )

    def company_context(self) -> dict[str, Any]:
        uid = self._uid or self.authenticate()
        users = self.execute_kw(
            "res.users",
            "read",
            [[uid], ["name", "login", "company_id", "company_ids"]],
        )
        companies = self.execute_kw(
            "res.company",
            "search_read",
            [[]],
            {
                "fields": ["name", "country_id", "currency_id", "vat"],
                "limit": 2,
            },
        )
        if len(companies) != 1:
            raise OdooProvisioningError(
                f"Tenant user must see exactly one company; saw {len(companies)}"
            )
        user = users[0]
        return {
            "uid": uid,
            "database": self.credentials.database,
            "user": user["name"],
            "company": companies[0]["name"],
            "country": (companies[0].get("country_id") or [None, None])[1],
            "currency": (companies[0].get("currency_id") or [None, None])[1],
            "vat": companies[0].get("vat") or None,
            "visible_company_count": len(companies),
        }


class OdooProvisioner:
    def __init__(self, settings: Settings):
        self.settings = settings

    def database_name(self, tenant_id: str) -> str:
        database = f"acct_{tenant_id}"
        if not DATABASE_RE.fullmatch(database):
            raise ValueError("Tenant ID cannot be mapped to a safe Odoo database name")
        return database

    def secret_path(self, tenant_id: str, *, host: bool = False) -> Path:
        root = self.settings.host_data_root if host else self.settings.data_root
        return root / "secrets" / "tenants" / tenant_id / "odoo.json"

    def bootstrap_secret_path(self, tenant_id: str, *, host: bool = False) -> Path:
        root = self.settings.host_data_root if host else self.settings.data_root
        return root / "secrets" / "tenants" / tenant_id / "bootstrap.json"

    def provision(self, tenant: dict[str, Any], workspace: Path) -> str:
        database = self.database_name(tenant["id"])
        if self.settings.odoo_provisioner == "mock":
            marker = workspace / "odoo" / "provisioning.json"
            marker.write_text(
                json.dumps(
                    {
                        "mode": "mock",
                        "database": database,
                        "ledger_created": False,
                        "note": "Live Odoo provisioning is intentionally disabled.",
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
            return database
        if self.settings.odoo_provisioner != "live":
            raise ValueError(f"Unknown Odoo provisioner: {self.settings.odoo_provisioner}")
        return self._provision_live(tenant, workspace, database)

    def upgrade(self, tenant: dict[str, Any], workspace: Path) -> str:
        """Apply the current image's managed modules to an existing tenant database.

        Unlike a provisioning retry, a failure never resets the tenant's secrets.
        """
        if self.settings.odoo_provisioner != "live":
            raise ValueError("Odoo module upgrades require live provisioning")
        return self._provision_live(tenant, workspace, self.database_name(tenant["id"]), upgrade=True)

    def _provision_live(
        self, tenant: dict[str, Any], workspace: Path, database: str, *, upgrade: bool = False
    ) -> str:
        import docker

        secret_path = self.secret_path(tenant["id"])
        bootstrap_path = self.bootstrap_secret_path(tenant["id"])
        secret_path.parent.mkdir(parents=True, exist_ok=True)
        resumed = secret_path.exists() or bootstrap_path.exists()
        if upgrade and not resumed:
            raise OdooProvisioningError("Tenant has no provisioned Odoo database to upgrade")
        if resumed:
            if not secret_path.exists() or not bootstrap_path.exists():
                raise OdooProvisioningError("Tenant Odoo secret set is incomplete")
            values = json.loads(bootstrap_path.read_text(encoding="utf-8"))
            if values.get("tenant_id") != tenant["id"] or values.get("database") != database:
                raise OdooProvisioningError("Existing Odoo secret has the wrong tenant binding")
        else:
            values = {
                "version": 1,
                "tenant_id": tenant["id"],
                "url": self.settings.odoo_url,
                "database": database,
                "username": f"agent+{tenant['id']}@eisledger.internal",
                "password": secrets.token_urlsafe(36),
                "admin_username": f"admin+{tenant['id']}@eisledger.internal",
                "admin_password": secrets.token_urlsafe(42),
                "company": {
                    "name": tenant.get("legal_name") or f"Eisledger tenant {tenant['id']}",
                    "email": tenant["email"],
                },
            }
            service_values = {
                key: values[key]
                for key in ("version", "tenant_id", "url", "database", "username", "password")
            }
            secret_path.write_text(
                json.dumps(service_values, indent=2) + "\n", encoding="utf-8"
            )
            bootstrap_path.write_text(
                json.dumps(values, indent=2) + "\n", encoding="utf-8"
            )
            os.chmod(secret_path.parent, 0o711)
            os.chmod(secret_path, 0o400)
            os.chmod(bootstrap_path, 0o400)
            if self.settings.workspace_uid is not None or self.settings.workspace_gid is not None:
                os.chown(
                    secret_path,
                    self.settings.workspace_uid
                    if self.settings.workspace_uid is not None
                    else -1,
                    self.settings.workspace_gid
                    if self.settings.workspace_gid is not None
                    else -1,
                )
            # The pinned Odoo image runs as uid 101 and alone receives this file.
            os.chown(bootstrap_path, 101, 101)

        from .ecdf_allocator_provisioning import ensure_allocator_credential
        ensure_allocator_credential(self.settings, bootstrap_path, tenant["id"], database)

        marker = workspace / "odoo" / "provisioning.json"
        if not upgrade:
            marker.write_text(
                json.dumps(
                    {
                        "mode": "live",
                        "database": database,
                        "ledger_created": False,
                        "state": "bootstrapping",
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )

        client = docker.from_env()
        volumes = {
            str(self.settings.odoo_host_env_file): {
                "bind": "/run/secrets/odoo.env",
                "mode": "ro",
            },
            str(self.settings.odoo_host_data): {
                "bind": "/var/lib/odoo",
                "mode": "rw",
            },
            str(self.bootstrap_secret_path(tenant["id"], host=True)): {
                "bind": "/run/secrets/tenant.json",
                "mode": "ro",
            },
        }
        try:
            output = client.containers.run(
                image=self.settings.odoo_bootstrap_image,
                command=["ensure" if resumed else "create", database],
                network=self.settings.odoo_bootstrap_network,
                volumes=volumes,
                remove=True,
                detach=False,
                stdout=True,
                stderr=True,
                environment={"EISLEDGER_TENANT_CONFIG": "/run/secrets/tenant.json"},
                labels={
                    "com.eisledger.role": "odoo-bootstrap",
                    "com.eisledger.tenant": tenant["id"],
                },
            )
        except docker.errors.ContainerError as exc:
            details = exc.stderr or exc.stdout or b""
            stage, tail = sanitized_bootstrap_diagnostic(details)
            # Exit 65 means the create-only guard found a pre-existing database.
            # Never let the presence of our newly written secret turn the next
            # attempt into an `ensure` operation against that database.
            # An upgrade of an existing tenant never resets its secrets.
            if not upgrade and not resumed and exc.exit_status == 65:
                secret_path.unlink(missing_ok=True)
                bootstrap_path.unlink(missing_ok=True)
            # Exit 66 means a previous attempt did not create anything. Reset to
            # create-only semantics for a later retry.
            if not upgrade and resumed and exc.exit_status == 66:
                secret_path.unlink(missing_ok=True)
                bootstrap_path.unlink(missing_ok=True)
            raise OdooProvisioningError(
                "Odoo bootstrap failed", stage=stage, diagnostic=tail
            ) from exc
        finally:
            client.close()

        marker.write_text(
            json.dumps(
                {
                    "mode": "live",
                    "database": database,
                    "ledger_created": True,
                    "state": "ready",
                    "bootstrap_log_tail": output.decode("utf-8", errors="replace")[-1000:],
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        return database


def wait_for_company_context(
    credentials: OdooCredentials, attempts: int = 12, delay: float = 1.0
) -> dict[str, Any]:
    last_error: Exception | None = None
    for _ in range(attempts):
        try:
            return OdooClient(credentials).company_context()
        except (OdooProvisioningError, OdooAuthenticationError) as exc:
            last_error = exc
            time.sleep(delay)
    raise OdooProvisioningError(f"Odoo tenant context did not become ready: {last_error}")
