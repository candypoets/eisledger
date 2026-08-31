from __future__ import annotations

import json
import threading
from collections import defaultdict
from pathlib import Path

from .config import Settings
from .models import MockMail
from .odoo import OdooProvisioner
from .runtime import AgentRuntime, build_runtime
from .store import Store
from .util import new_id, normalize_email, utcnow
from .workspace import WorkspaceManager


class EisledgerService:
    def __init__(
        self,
        settings: Settings,
        store: Store | None = None,
        runtime: AgentRuntime | None = None,
    ):
        self.settings = settings
        self.store = store or Store(settings.database_path)
        self.workspaces = WorkspaceManager(
            settings.data_root,
            settings.host_data_root,
            settings.workspace_uid,
            settings.workspace_gid,
        )
        self.odoo = OdooProvisioner(settings)
        self.runtime = runtime or build_runtime(
            settings.agent_runtime,
            settings.agent_image,
            settings.agent_engine,
            settings.agent_network,
            settings.agent_egress_network,
            settings.agent_timeout_seconds,
            settings.codex_home,
            settings.host_codex_home,
        )
        self._locks_guard = threading.Lock()
        self._tenant_locks: dict[str, threading.Lock] = defaultdict(threading.Lock)

    def tenant_lock(self, tenant_id: str) -> threading.Lock:
        with self._locks_guard:
            return self._tenant_locks[tenant_id]

    def create_client(self, email: str, legal_name: str | None = None) -> tuple[dict, bool]:
        email = normalize_email(email)
        existing = self.store.tenant_by_email(email)
        if existing:
            missing_live_ledger = (
                self.settings.odoo_provisioner == "live"
                and not self.odoo.secret_path(existing["id"]).exists()
            )
            if existing["status"] == "provisioning_failed" or missing_live_ledger:
                self.store.set_tenant_status(existing["id"], "provisioning")
                return self._provision_client(existing), False
            return existing, False
        tenant_id = new_id("tnt")
        now = utcnow()
        provisional = {
            "id": tenant_id,
            "email": email,
            "legal_name": legal_name,
            "odoo_database": f"acct_{tenant_id}",
            "workspace": str(self.workspaces.relative_workspace(tenant_id)),
            "status": "provisioning",
            "created_at": now,
        }
        tenant = self.store.create_tenant(provisional)
        workspace = self.workspaces.create(tenant)
        self.store.audit("tenant.created", {"email": email}, tenant_id)
        try:
            return self._provision_client(tenant, workspace), True
        except Exception:
            self.store.set_tenant_status(tenant_id, "provisioning_failed")
            self.store.audit("tenant.provisioning_failed", {}, tenant_id)
            raise

    def _provision_client(self, tenant: dict, workspace: Path | None = None) -> dict:
        workspace = workspace or self.workspaces.workspace(tenant["id"])
        database = self.odoo.provision(tenant, workspace)
        if database != tenant["odoo_database"]:
            raise ValueError("Odoo provisioner returned an unexpected database")
        self.store.set_tenant_status(tenant["id"], "ready")
        self.store.audit(
            "tenant.provisioned",
            {"odoo_database": database, "mode": self.settings.odoo_provisioner},
            tenant["id"],
        )
        return self.store.get_tenant(tenant["id"])

    def receive_mail(self, mail: MockMail) -> tuple[dict, bool]:
        sender = normalize_email(mail.from_email)
        tenant = self.store.tenant_by_email(sender)
        if not tenant:
            if not self.settings.auto_bootstrap_unknown_senders:
                raise PermissionError("Sender is not attached to an Eisledger tenant")
            tenant, _ = self.create_client(sender)
        existing_message = self.store.message_by_external_id(mail.message_id)
        if existing_message:
            if existing_message["tenant_id"] != tenant["id"]:
                raise ValueError("Message-ID is already assigned to another tenant")
            return self.store.job_for_message(existing_message["id"]), False
        raw_path, attachments = self.workspaces.store_inbound(tenant["id"], mail)
        message, created = self.store.create_message(
            {
                "tenant_id": tenant["id"],
                "external_message_id": mail.message_id,
                "sender": sender,
                "subject": mail.subject,
                "body": mail.text,
                "raw_path": raw_path,
                "attachments_json": json.dumps(attachments, sort_keys=True),
                "created_at": utcnow(),
            }
        )
        if not created:
            return self.store.job_for_message(message["id"]), False
        job = self.store.create_job(
            {
                "id": new_id("job"),
                "tenant_id": tenant["id"],
                "message_id": message["id"],
                "status": "queued",
                "created_at": utcnow(),
            }
        )
        self.store.audit(
            "mail.received",
            {"message_id": mail.message_id, "job_id": job["id"]},
            tenant["id"],
        )
        return job, True

    def process_job(self, job_id: str) -> dict:
        job = self.store.get_job(job_id)
        if not job:
            raise KeyError(job_id)
        lock = self.tenant_lock(job["tenant_id"])
        with lock:
            job = self.store.get_job(job_id)
            if job["status"] != "queued":
                return job
            if not self.store.start_job(job_id):
                return self.store.get_job(job_id)
            tenant = self.store.get_tenant(job["tenant_id"])
            message = self.store.get_message(job["message_id"])
            self.store.set_tenant_status(tenant["id"], "working")
            self.workspaces.prepare_for_agent(tenant["id"])
            job_dir = self.workspaces.job_directory(job_id)
            job_path = job_dir / "job.json"
            payload = {
                "id": job_id,
                "workspace": str(self.workspaces.workspace(tenant["id"])),
                "tenant": {
                    "id": tenant["id"],
                    "email": tenant["email"],
                    "legal_name": tenant["legal_name"],
                    "odoo_database": tenant["odoo_database"],
                    "odoo_provisioner": self.settings.odoo_provisioner,
                },
                "message": message,
            }
            job_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
            self.workspaces._ownership(job_path)
            try:
                result = self.runtime.run(
                    job_path,
                    self.workspaces.host_job_directory(job_id),
                    self.workspaces.host_workspace(tenant["id"]),
                    self.odoo.secret_path(tenant["id"], host=True)
                    if self.settings.odoo_provisioner == "live"
                    else None,
                )
                outbound_id = new_id("mail")
                reply = result["reply"]
                raw_path = self.workspaces.write_outbound(
                    tenant["id"], outbound_id, tenant["email"], reply["subject"], reply["body"]
                )
                self.store.create_outbound(
                    {
                        "id": outbound_id,
                        "tenant_id": tenant["id"],
                        "job_id": job_id,
                        "recipient": tenant["email"],
                        "subject": reply["subject"],
                        "body": reply["body"],
                        "raw_path": raw_path,
                        "created_at": utcnow(),
                    }
                )
                self.store.finish_job(job_id, result)
                self.store.set_tenant_status(tenant["id"], result["status"])
                self.store.audit("job.succeeded", {"job_id": job_id}, tenant["id"])
            except Exception as exc:
                self.store.fail_job(job_id, str(exc))
                self.store.set_tenant_status(tenant["id"], "agent_error")
                self.store.audit(
                    "job.failed", {"job_id": job_id, "error": str(exc)}, tenant["id"]
                )
            return self.store.get_job(job_id)
