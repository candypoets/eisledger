from __future__ import annotations

import json
import secrets
import threading
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .config import Settings
from .mail import mock_mail_bytes, parse_inbound
from .models import InboundMail, MockMail
from .odoo import OdooProvisioner
from .runtime import AgentRuntime, build_runtime
from .store import Store
from .util import new_id, normalize_email, utcnow
from .vault import VaultService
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
        self.vault = VaultService(settings, self.store, self.workspaces)
        self._locks_guard = threading.Lock()
        self._tenant_locks: dict[str, threading.Lock] = defaultdict(threading.Lock)
        self._ingest_lock = threading.RLock()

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
            if (
                existing["status"] in {"provisioning", "provisioning_failed"}
                or missing_live_ledger
            ):
                self.store.set_tenant_status(existing["id"], "provisioning")
                return self._guarded_provision(existing), False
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
        self.store.audit("tenant.created", {"email": email}, tenant_id)
        return self._guarded_provision(tenant), True

    def _guarded_provision(self, tenant: dict) -> dict:
        try:
            workspace = self.workspaces.create(tenant)
            return self._provision_client(tenant, workspace)
        except Exception:
            self.store.set_tenant_status(tenant["id"], "provisioning_failed")
            self.store.audit("tenant.provisioning_failed", {}, tenant["id"])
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

    def receive_mail(self, mail: MockMail) -> tuple[dict | None, bool]:
        sender_address = self.settings.mail_sender or "books@eisledger.invalid"
        return self.receive_raw_mail(mock_mail_bytes(mail, sender_address))

    def receive_raw_mail(self, raw: bytes) -> tuple[dict | None, bool]:
        return self._receive_parsed_mail(parse_inbound(raw))

    def _receive_parsed_mail(self, mail: InboundMail) -> tuple[dict | None, bool]:
        with self._ingest_lock:
            sender = normalize_email(mail.from_email)
            staged = self.store.get_onboarding_inbound(mail.message_id)
            if staged:
                return self._resume_staged_message(staged)
            tenant = self.store.tenant_for_routing_email(sender)
            accepted = self.store.message_by_external_id(mail.message_id)
            if accepted:
                if tenant and accepted["tenant_id"] == tenant["id"]:
                    return self.store.job_for_message(accepted["id"]), False
                reason = "Message-ID is already assigned to another routing identity"
                path = self.workspaces.quarantine_inbound(mail.raw, reason)
                self.store.audit(
                    "mail.quarantined", {"reason": reason, "raw_path": path}
                )
                raise ValueError(reason)
            if tenant:
                return self._accept_known_mail(mail, tenant)
            challenge = self.store.latest_challenge_for_email(sender)
            thread_ids = self._thread_ids(mail)
            if challenge and challenge["challenge_kind"] == "reply_thread":
                outbound = self.store.get_verification_outbound(
                    challenge["current_outbound_id"]
                )
                if outbound and outbound["external_message_id"] in thread_ids:
                    return self._handle_thread_reply(mail, sender, challenge)
            referenced = self.store.challenge_for_outbound_message_ids(thread_ids)
            if referenced and (
                challenge is None or referenced["id"] != challenge["id"]
            ):
                return self._record_unrelated_reply(mail, sender)
            return self._handle_unknown_mail(mail, sender)

    def _accept_known_mail(
        self, mail: InboundMail, tenant: dict
    ) -> tuple[dict, bool]:
        existing_message = self.store.message_by_external_id(mail.message_id)
        if existing_message:
            if existing_message["tenant_id"] != tenant["id"]:
                raise ValueError("Message-ID is already assigned to another tenant")
            existing_job = self.store.job_for_message(existing_message["id"])
            if existing_job:
                return existing_job, False
        raw_path, attachments = self.workspaces.store_inbound(tenant["id"], mail)
        _, job, created = self.store.accept_inbound(
            {
                "tenant_id": tenant["id"],
                "external_message_id": mail.message_id,
                "sender": mail.from_email,
                "subject": mail.subject,
                "body": mail.text,
                "raw_path": raw_path,
                "attachments_json": json.dumps(attachments, sort_keys=True),
                "created_at": utcnow(),
            },
            {
                "id": new_id("job"),
                "tenant_id": tenant["id"],
                "status": "queued",
                "created_at": utcnow(),
            },
        )
        if created:
            self.store.audit(
                "mail.received",
                {
                    "message_id": mail.message_id,
                    "job_id": job["id"],
                },
                tenant["id"],
            )
        return job, created

    def _handle_unknown_mail(
        self, mail: InboundMail, sender: str
    ) -> tuple[dict | None, bool]:
        challenge = self.store.latest_challenge_for_email(sender)
        if challenge is None:
            return self._create_challenge(mail, sender)

        raw_path = self.workspaces.store_onboarding_inbound(mail.message_id, mail.raw)
        _, created = self.store.record_onboarding_inbound(
            {
                "external_message_id": mail.message_id,
                "sender": sender,
                "raw_path": raw_path,
                "kind": "additional",
                "challenge_id": challenge["id"],
                "received_at": utcnow(),
            }
        )
        if not created:
            return None, False

        now = datetime.now(UTC)
        if challenge["challenge_kind"] == "legacy_code":
            if self._cooldown_elapsed(challenge, now):
                self._rotate_challenge(challenge, mail.message_id, now)
            return None, False
        if challenge["status"] == "pending" and self._is_expired(challenge, now):
            self.store.mark_challenge_expired(challenge["id"])
            challenge = self.store.get_challenge(challenge["id"])
        if challenge["status"] in {"expired", "locked"}:
            if self._cooldown_elapsed(challenge, now):
                self._rotate_challenge(challenge, mail.message_id, now)
        elif challenge["status"] == "pending" and self._cooldown_elapsed(
            challenge, now
        ):
            self.store.request_challenge_resend(challenge["id"], utcnow())
        elif challenge["status"] in {"verifying", "verified"}:
            return self._complete_verification(challenge["id"])
        return None, False

    def _create_challenge(
        self, mail: InboundMail, sender: str
    ) -> tuple[None, bool]:
        now = datetime.now(UTC)
        challenge_id = new_id("vrf")
        outbound_id = new_id("vmail")
        sender_address = self.settings.mail_sender or "books@eisledger.invalid"
        domain = sender_address.rsplit("@", 1)[-1]
        outbound_message_id = f"<confirm-{secrets.token_hex(24)}@{domain}>"
        inbound_path = self.workspaces.store_onboarding_inbound(
            mail.message_id, mail.raw
        )
        outbound_path = self.workspaces.write_verification_outbound(
            outbound_id,
            sender_address,
            sender,
            "Confirm your email for Eisledger",
            (
                "Reply to this email to confirm your address and start your "
                "Eisledger workspace.\n\n"
                "You can write anything in your reply. Please reply within "
                f"{self.settings.verification_expiry_hours} hours."
            ),
            outbound_message_id,
            mail.message_id,
        )
        _, created = self.store.create_verification_bundle(
            {
                "external_message_id": mail.message_id,
                "sender": sender,
                "raw_path": inbound_path,
                "kind": "original",
                "challenge_id": challenge_id,
                "received_at": now.isoformat(),
            },
            {
                "id": challenge_id,
                "email": sender,
                "original_external_message_id": mail.message_id,
                "max_resends": self.settings.verification_max_resends,
                "current_outbound_id": outbound_id,
                "created_at": now.isoformat(),
                "expires_at": (
                    now + timedelta(hours=self.settings.verification_expiry_hours)
                ).isoformat(),
                "last_sent_at": now.isoformat(),
            },
            {
                "id": outbound_id,
                "challenge_id": challenge_id,
                "recipient": sender,
                "external_message_id": outbound_message_id,
                "raw_path": outbound_path,
                "created_at": now.isoformat(),
            },
        )
        if created:
            self.store.audit(
                "verification.challenge_created",
                {"challenge_id": challenge_id, "message_id": mail.message_id},
            )
        return None, False

    def _handle_thread_reply(
        self, mail: InboundMail, sender: str, challenge: dict
    ) -> tuple[dict | None, bool]:
        raw_path = self.workspaces.store_onboarding_inbound(mail.message_id, mail.raw)
        _, created = self.store.record_onboarding_inbound(
            {
                "external_message_id": mail.message_id,
                "sender": sender,
                "raw_path": raw_path,
                "kind": "verification",
                "challenge_id": challenge["id"],
                "received_at": utcnow(),
            }
        )
        if not created:
            return self._resume_staged_message(
                self.store.get_onboarding_inbound(mail.message_id)
            )
        return self._evaluate_thread_reply(mail, sender, challenge)

    def _evaluate_thread_reply(
        self, mail: InboundMail, sender: str, challenge: dict | None
    ) -> tuple[dict | None, bool]:
        if challenge is None or challenge["email"] != sender:
            self.store.mark_onboarding_handled(mail.message_id)
            return None, False
        outbound = self.store.get_verification_outbound(
            challenge["current_outbound_id"]
        )
        if (
            challenge["challenge_kind"] != "reply_thread"
            or outbound is None
            or outbound["external_message_id"] not in self._thread_ids(mail)
        ):
            self.store.mark_onboarding_handled(mail.message_id)
            return None, False
        now = datetime.now(UTC)
        if (
            challenge
            and challenge["status"] == "pending"
            and self._is_expired(challenge, now)
        ):
            self.store.mark_challenge_expired(challenge["id"], mail.message_id)
            expired = self.store.get_challenge(challenge["id"])
            if self._cooldown_elapsed(expired, now):
                self._rotate_challenge(expired, mail.message_id, now)
            return None, False
        if challenge["status"] != "pending":
            self.store.mark_onboarding_handled(mail.message_id)
            return None, False
        if not self.store.begin_verification(challenge["id"], mail.message_id):
            current = self.store.get_challenge(challenge["id"])
            if current and current["status"] in {"verifying", "verified"}:
                return self._complete_verification(challenge["id"])
            self.store.mark_onboarding_handled(mail.message_id)
            return None, False
        return self._complete_verification(challenge["id"])

    def _record_unrelated_reply(
        self, mail: InboundMail, sender: str
    ) -> tuple[None, bool]:
        raw_path = self.workspaces.store_onboarding_inbound(mail.message_id, mail.raw)
        _, created = self.store.record_onboarding_inbound(
            {
                "external_message_id": mail.message_id,
                "sender": sender,
                "raw_path": raw_path,
                "kind": "additional",
                "challenge_id": None,
                "received_at": utcnow(),
            }
        )
        if created:
            self.store.mark_onboarding_handled(mail.message_id)
        return None, False

    def _resume_staged_message(
        self, staged: dict
    ) -> tuple[dict | None, bool]:
        challenge = (
            self.store.get_challenge(staged["challenge_id"])
            if staged.get("challenge_id")
            else None
        )
        if challenge and challenge["status"] in {"verifying", "verified"}:
            return self._complete_verification(challenge["id"])
        if staged["kind"] == "verification" and staged["handled_at"] is None:
            raw = self.workspaces.read_control_mail(staged["raw_path"])
            mail = parse_inbound(raw)
            return self._evaluate_thread_reply(
                mail, normalize_email(mail.from_email), challenge
            )
        return None, False

    def _complete_verification(self, challenge_id: str) -> tuple[dict | None, bool]:
        challenge = self.store.get_challenge(challenge_id)
        if challenge is None or challenge["status"] not in {"verifying", "verified"}:
            return None, False
        tenant, _ = self.create_client(challenge["email"])
        self.store.complete_verification(
            challenge_id, challenge["email"], tenant["id"]
        )
        original = self.store.get_onboarding_inbound(
            challenge["original_external_message_id"]
        )
        if original["released_at"]:
            message = self.store.message_by_external_id(
                challenge["original_external_message_id"]
            )
            return (
                self.store.job_for_message(message["id"]) if message else None,
                False,
            )
        raw = self.workspaces.read_control_mail(original["raw_path"])
        preserved_mail = parse_inbound(raw)
        job, created = self._accept_known_mail(preserved_mail, tenant)
        self.store.mark_onboarding_released(challenge["original_external_message_id"])
        self.store.audit(
            "verification.completed",
            {"challenge_id": challenge_id, "job_id": job["id"]},
            tenant["id"],
        )
        return job, created

    def recover_onboarding(self) -> list[dict]:
        recovered: list[dict] = []
        with self._ingest_lock:
            for challenge_id in self.store.recoverable_verifications():
                job, _ = self._complete_verification(challenge_id)
                if job:
                    recovered.append(job)
        return recovered

    def _rotate_challenge(
        self, challenge: dict, in_reply_to: str, now: datetime
    ) -> None:
        if challenge["resend_count"] >= challenge["max_resends"]:
            return
        outbound_id = new_id("vmail")
        sender_address = self.settings.mail_sender or "books@eisledger.invalid"
        domain = sender_address.rsplit("@", 1)[-1]
        outbound_message_id = f"<confirm-{secrets.token_hex(24)}@{domain}>"
        raw_path = self.workspaces.write_verification_outbound(
            outbound_id,
            sender_address,
            challenge["email"],
            "Confirm your email for Eisledger",
            (
                "Reply to this email to confirm your address and start your "
                "Eisledger workspace.\n\n"
                "You can write anything in your reply. Please reply within "
                f"{self.settings.verification_expiry_hours} hours."
            ),
            outbound_message_id,
            in_reply_to,
        )
        self.store.rotate_challenge(
            challenge["id"],
            {
                "current_outbound_id": outbound_id,
                "expires_at": (
                    now + timedelta(hours=self.settings.verification_expiry_hours)
                ).isoformat(),
                "last_sent_at": now.isoformat(),
            },
            {
                "id": outbound_id,
                "challenge_id": challenge["id"],
                "recipient": challenge["email"],
                "external_message_id": outbound_message_id,
                "raw_path": raw_path,
                "created_at": now.isoformat(),
            },
        )

    def _cooldown_elapsed(self, challenge: dict, now: datetime) -> bool:
        last_sent = datetime.fromisoformat(challenge["last_sent_at"])
        return now >= last_sent + timedelta(
            seconds=self.settings.verification_resend_cooldown_seconds
        )

    @staticmethod
    def _is_expired(challenge: dict, now: datetime) -> bool:
        return now >= datetime.fromisoformat(challenge["expires_at"])

    @staticmethod
    def _thread_ids(mail: InboundMail) -> tuple[str, ...]:
        return tuple(dict.fromkeys((*mail.in_reply_to, *mail.references)))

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
                outbound_id = f"mail_{job_id.removeprefix('job_')}"
                reply = result["reply"]
                if self.store.get_outbound(outbound_id) is None:
                    sender = self.settings.mail_sender or "books@eisledger.invalid"
                    domain = sender.rsplit("@", 1)[-1]
                    external_message_id = f"<reply-{job_id}@{domain}>"
                    raw_path = self.workspaces.write_outbound(
                        tenant["id"],
                        outbound_id,
                        sender,
                        tenant["email"],
                        reply["subject"],
                        reply["body"],
                        external_message_id,
                        message["external_message_id"],
                    )
                    self.store.create_outbound(
                        {
                            "id": outbound_id,
                            "tenant_id": tenant["id"],
                            "job_id": job_id,
                            "external_message_id": external_message_id,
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
            completed = self.store.get_job(job_id)
            if completed["status"] == "succeeded":
                try:
                    self.vault.after_job(self.store.get_tenant(tenant["id"]))
                except Exception as exc:
                    self.store.audit(
                        "vault.refresh_failed",
                        {"job_id": job_id, "error_type": type(exc).__name__},
                        tenant["id"],
                    )
            return completed
