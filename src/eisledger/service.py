from __future__ import annotations

import json
import hashlib
import secrets
import threading
import time
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .agent_runner import (
    _validate_codex_result,
    has_payroll_references,
    verify_payroll_result_against_odoo,
)
from .config import Settings
from .email_template import render_agent_reply
from .mail_auth import (
    authentication_decision,
    decision_values,
    evidence_from_decision,
    synthetic_authentication_evidence,
)
from .mail import mock_mail_bytes, parse_inbound
from .models import AuthenticationEvidence, InboundMail, MockMail
from .odoo import OdooClient, OdooCredentials, OdooProvisioner
from .runtime import AgentRuntime, build_runtime
from .subscription_usage import SubscriptionUsage, notify_admission_block
from .store import Store
from .util import new_id, normalize_email, utcnow
from .vault import VaultService
from .workspace import WorkspaceManager
from .contributors import fingerprint
from .filing_preparation import preparation_context, previous_preparations, record_preparations


def _reply_subject(inbound_subject: str, fallback: str) -> str:
    subject = inbound_subject.strip()
    if not subject:
        return fallback
    if subject.lower().startswith(("re:", "aw:", "sv:")):
        return subject
    return f"Re: {subject}"


def _reply_references(mail: InboundMail) -> tuple[str, ...]:
    identifiers = list(
        dict.fromkeys((*mail.references, *mail.in_reply_to, mail.message_id))
    )
    if len(identifiers) > 20:
        identifiers = [identifiers[0], *identifiers[-19:]]
    return tuple(identifiers)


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
            settings.vault_reader_gid,
        )
        self.subscription_usage = SubscriptionUsage(
            self.store, self.workspaces, settings.free_usage_budget_usd,
            settings.agent_engine, settings.subscription_enforcement,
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
        # Verified billing changes resume queued work through the normal job path.
        self.vault.subscription_usage = self.subscription_usage
        self.vault.job_scheduler = self._resume_jobs
        from .review_service import ReviewService
        self.review = ReviewService(settings, self.store, self.workspaces, self.odoo,
                                    vault=self.vault, job_scheduler=self._resume_jobs)
        self._locks_guard = threading.Lock()
        self._tenant_locks: dict[str, threading.Lock] = defaultdict(threading.Lock)
        self._ingest_lock = threading.RLock()

    def _resume_jobs(self, job_ids) -> None:
        for job_id in job_ids:
            threading.Thread(target=self.process_job, args=(job_id,),
                             name=f"resumed-job-{job_id}", daemon=True).start()

    def _payroll_odoo_client(self, tenant: dict) -> OdooClient:
        if self.settings.odoo_provisioner != "live":
            raise ValueError(
                "Payroll delivery requires read-only verification against live tenant Odoo"
            )
        credentials = OdooCredentials.from_file(
            self.odoo.secret_path(tenant["id"]),
            expected_tenant_id=tenant["id"],
            expected_database=tenant["odoo_database"],
        )
        return OdooClient(credentials)

    def tenant_lock(self, tenant_id: str) -> threading.Lock:
        with self._locks_guard:
            return self._tenant_locks[tenant_id]

    def approve_sender_authentication_change(
        self, email: str, external_message_id: str, reviewer: str
    ) -> dict:
        """Apply an explicit human-reviewed profile change; never release old mail."""
        normalized = normalize_email(email)
        previous = self.store.sender_authentication_profile(normalized)
        profile = self.store.approve_sender_authentication_change(
            normalized, external_message_id
        )
        self.store.audit(
            "mail.authentication_profile_changed",
            {
                "message_id": external_message_id,
                "reviewer": reviewer[:200],
                "transition": (
                    "review_required_to_active"
                    if previous is not None
                    else "legacy_missing_to_active"
                ),
            },
            profile["tenant_id"],
        )
        return profile

    def _authentication_decision(
        self,
        sender: str,
        authentication: AuthenticationEvidence | None,
        profile: dict | None = None,
        *,
        enrollment: bool = False,
    ) -> tuple[str, str]:
        expected_source = (
            "receiver"
            if self.settings.mail_mode == "imap_smtp"
            else "synthetic"
        )
        if authentication is not None and authentication.source != expected_source:
            return "rejected", "wrong_evidence_source"
        return authentication_decision(
            sender, authentication, profile, enrollment=enrollment
        )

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
            "simulation_mode": int(self.settings.simulation_mode),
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
        except Exception as exc:
            self.store.set_tenant_status(tenant["id"], "provisioning_failed")
            stage = getattr(exc, "stage", "orchestrator")
            diagnostic = getattr(exc, "diagnostic", "")
            details = {
                "error_type": type(exc).__name__,
                "stage": stage,
                "diagnostic": diagnostic[-4000:],
            }
            marker = self.workspaces.workspace(tenant["id"]) / "odoo" / "provisioning.json"
            marker.parent.mkdir(parents=True, exist_ok=True)
            try:
                ledger_created = bool(json.loads(marker.read_text(encoding="utf-8")).get("ledger_created"))
            except (OSError, ValueError, AttributeError):
                ledger_created = False
            marker.write_text(json.dumps({
                "mode": self.settings.odoo_provisioner,
                "database": tenant["odoo_database"],
                "ledger_created": ledger_created,
                "state": "failed",
                **details,
            }, indent=2) + "\n", encoding="utf-8")
            self.store.audit("tenant.provisioning_failed", details, tenant["id"])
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
        if self.settings.mail_mode != "mock":
            raise PermissionError("Mock mail ingestion is disabled in real mail mode")
        sender_address = self.settings.mail_sender or "books@eisledger.invalid"
        raw = mock_mail_bytes(mail, sender_address)
        evidence = synthetic_authentication_evidence(mail.from_email)
        tenant = self.store.tenant_for_routing_email(normalize_email(mail.from_email))
        if tenant and self.store.sender_authentication_profile(mail.from_email) is None:
            values = decision_values(
                mail.message_id,
                mail.from_email,
                evidence,
                "accepted",
                "synthetic_profile",
                tenant_id=tenant["id"],
                created_at=utcnow(),
            )
            self.store.establish_synthetic_sender_profile(
                normalize_email(mail.from_email), tenant["id"], values
            )
        return self.receive_raw_mail(raw, evidence)

    def receive_raw_mail(
        self, raw: bytes, authentication: AuthenticationEvidence | None = None
    ) -> tuple[dict | None, bool]:
        return self._receive_parsed_mail(parse_inbound(raw), authentication)

    def _receive_parsed_mail(
        self, mail: InboundMail, authentication: AuthenticationEvidence | None
    ) -> tuple[dict | None, bool]:
        with self._ingest_lock:
            sender = normalize_email(mail.from_email)
            # Pin content/recipient intent before either delegated routing or
            # sender auto-enrollment. Never resume a staged different message.
            accepted_prior = self.store.message_by_external_id(mail.message_id)
            staged = self.store.get_onboarding_inbound(mail.message_id)
            try:
                if accepted_prior:
                    original = parse_inbound(self.workspaces.read_inbound(accepted_prior["tenant_id"], accepted_prior["raw_path"]))
                    if fingerprint(original) != fingerprint(mail):
                        raise ValueError("Message-ID is already assigned to another routing identity or conflicting content")
                elif staged:
                    original = parse_inbound(self.workspaces.read_control_mail(staged["raw_path"]))
                    if fingerprint(original) != fingerprint(mail):
                        raise ValueError("Message-ID conflicts with preserved content")
                disposition = self.store.bind_mail_fingerprint(mail.message_id, fingerprint(mail))
            except ValueError as exc:
                path = self.workspaces.quarantine_inbound(mail.raw, str(exc))
                self.store.audit("mail.message_id_collision", {"message_id": mail.message_id, "raw_path": path})
                raise
            if disposition == "rejected":
                return None, False
            delegated = self._receive_contribution(mail, authentication)
            if delegated is not None:
                return delegated
            if staged:
                return self._resume_staged_message(staged)
            tenant = self.store.tenant_for_routing_email(sender)
            accepted = self.store.message_by_external_id(mail.message_id)
            if accepted:
                if tenant and accepted["tenant_id"] == tenant["id"]:
                    profile = self.store.sender_authentication_profile(sender)
                    decision, reason = self._authentication_decision(
                        sender, authentication, profile
                    )
                    if decision != "accepted":
                        return self._quarantine_known_mail(
                            mail, tenant, authentication, reason
                        )
                    return self.store.job_for_message(accepted["id"]), False
                reason = "Message-ID is already assigned to another routing identity"
                path = self.workspaces.quarantine_inbound(mail.raw, reason)
                self.store.audit(
                    "mail.quarantined",
                    {
                        "reason": reason,
                        "raw_path": path,
                        "authentication_decision": "rejected",
                        "authentication_reason": "message_id_collision",
                    },
                )
                raise ValueError(reason)
            if tenant:
                profile = self.store.sender_authentication_profile(sender)
                decision, reason = self._authentication_decision(
                    sender, authentication, profile
                )
                if decision != "accepted":
                    return self._quarantine_known_mail(
                        mail, tenant, authentication, reason
                    )
                return self._accept_known_mail(
                    mail,
                    tenant,
                    authentication,
                    authentication_reason=reason,
                )
            challenge = self.store.latest_challenge_for_email(sender)
            thread_ids = self._thread_ids(mail)
            if challenge:
                outbound = self.store.get_verification_outbound(
                    challenge["current_outbound_id"]
                )
                if outbound and outbound["external_message_id"] in thread_ids:
                    return self._handle_thread_reply(
                        mail, sender, challenge, authentication
                    )
            referenced = self.store.challenge_for_outbound_message_ids(thread_ids)
            if referenced and (
                challenge is None or referenced["id"] != challenge["id"]
            ):
                return self._record_unrelated_reply(mail, sender, authentication)
            if self.review.is_staff(sender):
                # Staff replying to a review notification must never onboard a tenant.
                raw_path = self.workspaces.quarantine_inbound(mail.raw, "review_staff_reply")
                self.store.audit("review.staff_mail_ignored", {"message_id": mail.message_id, "raw_path": raw_path})
                return None, False
            return self._handle_unknown_mail(mail, sender, authentication)

    def _accept_known_mail(
        self,
        mail: InboundMail,
        tenant: dict,
        authentication: AuthenticationEvidence | None,
        *,
        released_after_verification: bool = False,
        authentication_reason: str = "authenticated",
        delegation: dict | None = None,
    ) -> tuple[dict, bool]:
        existing_message = self.store.message_by_external_id(mail.message_id)
        if existing_message:
            if existing_message["tenant_id"] != tenant["id"]:
                raise ValueError("Message-ID is already assigned to another tenant")
            existing_job = self.store.job_for_message(existing_message["id"])
            if existing_job:
                return existing_job, False
        if released_after_verification:
            decision, reason = (
                "released_after_authenticated_verification",
                "authenticated_verification_reply",
            )
        else:
            decision, reason = "accepted", authentication_reason
        authentication_values = decision_values(
            mail.message_id,
            mail.from_email,
            authentication,
            decision,
            reason,
            tenant_id=tenant["id"],
            raw_path=None,
            created_at=utcnow(),
        )
        _, job, created = self.store.accept_inbound(
            {
                "tenant_id": tenant["id"],
                "external_message_id": mail.message_id,
                "sender": mail.from_email,
                "subject": mail.subject,
                "body": mail.text,
                "raw_path": None,
                "attachments_json": "[]",
                "created_at": utcnow(),
            },
            {
                "id": new_id("job"),
                "tenant_id": tenant["id"],
                "status": "queued",
                "created_at": utcnow(),
            },
            authentication_values,
            {"to": mail.to_emails, "cc": mail.cc_emails,
             "raw_sha256": hashlib.sha256(mail.raw).hexdigest(), "delegation": delegation},
            evidence_writer=lambda: self.workspaces.store_inbound(tenant["id"], mail),
        )
        if created:
            self.store.audit(
                "mail.received",
                {
                    "message_id": mail.message_id,
                    "job_id": job["id"],
                    "authentication_decision": decision,
                    "authentication_reason": reason,
                },
                tenant["id"],
            )
            # A reply on a reviewer's thread belongs to that review case, not to
            # an autonomous agent run; the reviewer can release it later.
            routed = self.review.mail.route_inbound(
                tenant, (*mail.in_reply_to, *mail.references), mail.message_id, job
            )
            if routed is not None:
                job = routed
        return job, created

    def _receive_contribution(self, mail: InboundMail, authentication: AuthenticationEvidence | None):
        if not self.settings.mail_sender:
            # Legacy mock/operator installations have no configured service
            # address. They cannot authorize delegated intake from headers.
            if self.store.known_contributor(mail.from_email) or any(
                self.store.verified_recipient_tenant(e) for e in mail.to_emails + mail.cc_emails
                if e != mail.from_email
            ):
                return self._reject_contribution(mail, authentication, "contributor_service_address_unconfigured")
            return None
        mailbox = normalize_email(self.settings.mail_sender or "books@eisledger.invalid")
        visible = set(mail.to_emails + mail.cc_emails)
        candidates = visible - {mailbox, mail.from_email}
        own_tenant = self.store.tenant_for_routing_email(mail.from_email)
        if not candidates and not (self.store.known_contributor(mail.from_email) and not own_tenant):
            return None
        targets = {t["id"]: t for email in visible - {mailbox}
                   if (t := self.store.verified_recipient_tenant(email)) is not None}
        # An ordinary CC is not delegated-client intent. With no identified
        # recipient tenant, a known sender writing to our mailbox follows the
        # normal owner path below, including its pinned authentication checks.
        # Do not add the sender to targets: an owner may legitimately contribute
        # to another tenant, which still requires that tenant's active grant.
        if not targets and own_tenant and mailbox in visible:
            return None
        target = next(iter(targets.values())) if len(targets) == 1 else None
        reason = None
        if mailbox not in visible:
            reason = "contributor_service_recipient_missing"
        elif len(targets) > 1:
            reason = "contributor_ambiguous_recipients"
        elif not target:
            reason = "contributor_verified_client_missing"
        if reason:
            return self._reject_contribution(mail, authentication, reason, target)
        if own_tenant and target["id"] == own_tenant["id"]:
            return None
        # Historical grants remain audit evidence, never authority to route a
        # sender into another company's ledger under the single-company contract.
        return self._reject_contribution(mail, authentication, "contributor_intake_disabled", target)

    def _reject_contribution(self, mail, authentication, reason, tenant=None):
        path = self.workspaces.quarantine_inbound(mail.raw, reason)
        self.store.reject_contribution(mail.message_id)
        try:
            self.store.record_authentication_decision(decision_values(mail.message_id, mail.from_email,
                authentication, "rejected", reason, tenant_id=tenant["id"] if tenant else None,
                raw_path=path, created_at=utcnow()))
        except ValueError:
            pass
        self.store.audit("contributor.mail_rejected", {"message_id": mail.message_id, "reason": reason,
                         "raw_path": path}, tenant["id"] if tenant else None)
        return None, False

    def _handle_unknown_mail(
        self,
        mail: InboundMail,
        sender: str,
        authentication: AuthenticationEvidence | None,
    ) -> tuple[dict | None, bool]:
        challenge = self.store.latest_challenge_for_email(sender)
        if challenge is None:
            decision, reason = self._authentication_decision(
                sender, authentication, enrollment=True
            )
            if decision == "enrollment_pass":
                return self._accept_authenticated_first_contact(
                    mail, sender, authentication, reason
                )
            return self._create_challenge(mail, sender, authentication)

        raw_path = self.workspaces.store_onboarding_inbound(mail.message_id, mail.raw)
        authentication_values = decision_values(
            mail.message_id,
            sender,
            authentication,
            "onboarding_pending",
            "unknown_sender",
            raw_path=raw_path,
            created_at=utcnow(),
        )
        _, created = self.store.record_onboarding_inbound(
            {
                "external_message_id": mail.message_id,
                "sender": sender,
                "raw_path": raw_path,
                "kind": "additional",
                "challenge_id": challenge["id"],
                "received_at": utcnow(),
            },
            authentication_values,
        )
        if not created:
            return None, False
        self.store.audit(
            "mail.onboarding_staged",
            {
                "message_id": mail.message_id,
                "authentication_decision": "onboarding_pending",
                "authentication_reason": "unknown_sender",
            },
        )

        now = datetime.now(UTC)
        if challenge["status"] == "pending" and self._is_expired(challenge, now):
            self.store.mark_challenge_expired(challenge["id"])
            challenge = self.store.get_challenge(challenge["id"])
        if challenge["status"] == "expired":
            if self._cooldown_elapsed(challenge, now):
                self._rotate_challenge(challenge, mail.message_id, now)
        elif challenge["status"] == "pending" and self._cooldown_elapsed(
            challenge, now
        ):
            self.store.request_challenge_resend(challenge["id"], utcnow())
        elif challenge["status"] in {"verifying", "verified"}:
            return self._complete_verification(challenge["id"])
        return None, False

    def _accept_authenticated_first_contact(
        self,
        mail: InboundMail,
        sender: str,
        authentication: AuthenticationEvidence,
        reason: str,
    ) -> tuple[dict, bool]:
        tenant, _ = self.create_client(sender)
        self.store.establish_authenticated_sender_profile(
            sender,
            tenant["id"],
            decision_values(
                mail.message_id,
                sender,
                authentication,
                "enrollment_pass",
                reason,
                tenant_id=tenant["id"],
                created_at=utcnow(),
            ),
        )
        job, created = self._accept_known_mail(
            mail,
            tenant,
            authentication,
            authentication_reason=reason,
        )
        if created:
            self.store.audit(
                "verification.authenticated_first_contact",
                {
                    "message_id": mail.message_id,
                    "authentication_decision": "enrollment_pass",
                    "authentication_reason": reason,
                },
                tenant["id"],
            )
        return job, created

    def _create_challenge(
        self,
        mail: InboundMail,
        sender: str,
        authentication: AuthenticationEvidence | None,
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
            decision_values(
                mail.message_id,
                sender,
                authentication,
                "onboarding_pending",
                "unknown_sender",
                raw_path=inbound_path,
                created_at=now.isoformat(),
            ),
        )
        if created:
            self.store.audit(
                "verification.challenge_created",
                {
                    "challenge_id": challenge_id,
                    "message_id": mail.message_id,
                    "authentication_decision": "onboarding_pending",
                    "authentication_reason": "unknown_sender",
                },
            )
        return None, False

    def _handle_thread_reply(
        self,
        mail: InboundMail,
        sender: str,
        challenge: dict,
        authentication: AuthenticationEvidence | None,
    ) -> tuple[dict | None, bool]:
        raw_path = self.workspaces.store_onboarding_inbound(mail.message_id, mail.raw)
        decision, reason = self._authentication_decision(
            sender, authentication, enrollment=True
        )
        _, created = self.store.record_onboarding_inbound(
            {
                "external_message_id": mail.message_id,
                "sender": sender,
                "raw_path": raw_path,
                "kind": "verification",
                "challenge_id": challenge["id"],
                "received_at": utcnow(),
            },
            decision_values(
                mail.message_id,
                sender,
                authentication,
                decision,
                reason,
                raw_path=raw_path,
                created_at=utcnow(),
            ),
        )
        if not created:
            return self._resume_staged_message(
                self.store.get_onboarding_inbound(mail.message_id)
            )
        if decision != "enrollment_pass":
            self.store.mark_onboarding_handled(mail.message_id)
            self.store.audit(
                "verification.authentication_rejected",
                {
                    "message_id": mail.message_id,
                    "authentication_decision": decision,
                    "authentication_reason": reason,
                },
            )
            return None, False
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
            outbound is None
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
        self,
        mail: InboundMail,
        sender: str,
        authentication: AuthenticationEvidence | None,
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
            },
            decision_values(
                mail.message_id,
                sender,
                authentication,
                "onboarding_rejected",
                "cross_address_or_superseded_challenge",
                raw_path=raw_path,
                created_at=utcnow(),
            ),
        )
        if created:
            self.store.mark_onboarding_handled(mail.message_id)
            self.store.audit(
                "mail.onboarding_rejected",
                {
                    "message_id": mail.message_id,
                    "authentication_decision": "onboarding_rejected",
                    "authentication_reason": "cross_address_or_superseded_challenge",
                },
            )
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
            authentication_row = self.store.get_authentication_decision(mail.message_id)
            if (
                authentication_row is None
                or authentication_row["decision"] != "enrollment_pass"
            ):
                self.store.mark_onboarding_handled(mail.message_id)
                return None, False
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
        verification_authentication = self.store.get_authentication_decision(
            challenge["verification_external_message_id"]
        )
        job, created = self._accept_known_mail(
            preserved_mail,
            tenant,
            evidence_from_decision(verification_authentication),
            released_after_verification=True,
        )
        self.store.mark_onboarding_released(challenge["original_external_message_id"])
        self.store.audit(
            "verification.completed",
            {
                "challenge_id": challenge_id,
                "job_id": job["id"],
                "authentication_decision": "enrollment_pass",
                "authentication_reason": "authenticated",
            },
            tenant["id"],
        )
        return job, created

    def _quarantine_known_mail(
        self,
        mail: InboundMail,
        tenant: dict,
        authentication: AuthenticationEvidence | None,
        reason: str,
    ) -> tuple[None, bool]:
        path = self.workspaces.quarantine_inbound(mail.raw, reason)
        values = decision_values(
            mail.message_id,
            mail.from_email,
            authentication,
            "rejected",
            reason,
            tenant_id=tenant["id"],
            raw_path=path,
            created_at=utcnow(),
        )
        try:
            self.store.record_authentication_decision(values)
        except ValueError:
            # A Message-ID collision remains quarantined and cannot overwrite the
            # first logical message's immutable authentication evidence.
            pass
        if reason == "profile_changed":
            self.store.suspend_sender_authentication_profile(mail.from_email, reason)
            self.store.audit(
                "mail.authentication_profile_suspended",
                {
                    "message_id": mail.message_id,
                    "transition": "active_to_review_required",
                    "reason": reason,
                },
                tenant["id"],
            )
        self.store.audit(
            "mail.authentication_rejected",
            {
                "message_id": mail.message_id,
                "authentication_decision": "rejected",
                "authentication_reason": reason,
            },
            tenant["id"],
        )
        return None, False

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

    def _queue_failed_job_reply(self, tenant: dict, job: dict, message: dict) -> None:
        """Keep accounting/runtime failures separate from client communication."""
        outbound_id = f"mail_{job['id'].removeprefix('job_')}"
        if self.store.get_outbound(outbound_id) is not None:
            return
        sender = self.settings.mail_sender or "books@eisledger.invalid"
        domain = sender.rsplit("@", 1)[-1]
        external_message_id = f"<reply-{job['id']}@{domain}>"
        subject = _reply_subject(message.get("subject", ""), "Your accounting update")
        from .client_notices import notice
        body = notice('processing_failed', text=str(message.get('body_text') or message.get('body') or ''),
                      default=tenant.get('reply_language'))
        raw_path = self.workspaces.write_outbound(
            tenant["id"], outbound_id, sender, tenant["email"], subject, body,
            external_message_id, message["external_message_id"],
            (message["external_message_id"],),
        )
        self.store.create_outbound({
            "id": outbound_id, "tenant_id": tenant["id"], "job_id": job["id"],
            "external_message_id": external_message_id, "recipient": tenant["email"],
            "subject": subject, "body": body, "raw_path": raw_path, "created_at": utcnow(),
        })

    def retry_failed_job(self, job_id: str) -> dict:
        """Explicit operator retry; the new job receives the failed job's recovery evidence."""
        job = self.store.retry_failed_job(job_id, new_id("job"))
        self.store.audit("job.retry_queued", {"job_id": job["id"], "retry_of": job_id}, job["tenant_id"])
        return job

    def process_job(self, job_id: str) -> dict:
        job = self.store.get_job(job_id)
        if not job:
            raise KeyError(job_id)
        lock = self.tenant_lock(job["tenant_id"])
        with lock:
            job = self.store.get_job(job_id)
            if job["status"] != "queued":
                return job
            meter = self.subscription_usage
            meter.reconcile(job['tenant_id'])
            while True:
                admission, usage_attempt = meter.claim(job_id)
                if admission == 'running':
                    break
                if admission in {'subscription_required', 'usage_unknown'}:
                    notify_admission_block(self, job, admission)
                    return {**self.store.get_job(job_id), 'admission_reason': admission}
                if admission == 'finished':
                    return self.store.get_job(job_id)
                if admission == 'review_hold':
                    # A reviewer's edit session owns the ledger; closing it resumes this job.
                    return {**self.store.get_job(job_id), 'admission_reason': admission}

                job = self.store.get_job(job_id)
                if job["status"] != "queued":
                    return job
                # An operator recovery process may own this tenant's active
                # job. Keep this queued work waiting rather than dropping its
                # scheduling notification when the cross-process claim loses.
                time.sleep(0.25)
            tenant = self.store.initialize_simulation_mode(job["tenant_id"], self.settings.simulation_mode)
            message = self.store.get_message(job["message_id"])
            self.store.set_tenant_status(tenant["id"], "working")
            try:
                self.workspaces.prepare_for_agent(tenant["id"])
                job_dir = self.workspaces.job_directory(job_id)
                job_path = job_dir / "job.json"
                payload = {
                    "id": job_id,
                    "preparation_context": preparation_context(),
                    "previous_preparations": previous_preparations(self.store, tenant["id"]),
                    "prior_recoveries": self.store.prior_recoveries(tenant["id"]),
                    "workspace": str(self.workspaces.workspace(tenant["id"])),
                    "tenant": {
                        "id": tenant["id"],
                        "email": tenant["email"],
                        "legal_name": tenant["legal_name"],
                        "odoo_database": tenant["odoo_database"],
                        "odoo_provisioner": self.settings.odoo_provisioner,
                        "simulation_mode": bool(tenant["simulation_mode"]),
                        "reply_language": tenant.get("reply_language"),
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
                finally:
                    meter.ingest(usage_attempt)
                result = _validate_codex_result(result)
                if has_payroll_references(result):
                    try:
                        verify_payroll_result_against_odoo(
                            result, self._payroll_odoo_client(tenant)
                        )
                    except Exception as exc:
                        if result["status"] != "needs_client_input":
                            result["status"] = "bookkeeping_in_progress"
                        result["summary"]["risks"].append(
                            f"needs_review: Payroll verification failed: {exc}"
                        )
                        result["reply"]["body"] = (
                            "Payroll review notice: The payroll results could not be "
                            "confirmed against the ledger and need review. Any payroll "
                            "completion or readiness statements below are provisional. "
                            "This does not change the other accounting updates.\n\n"
                            + result["reply"]["body"]
                        )
                        self.store.audit(
                            "payroll.needs_review",
                            {"job_id": job_id, "error": str(exc)},
                            tenant["id"],
                        )
                preparation_failures = record_preparations(self, tenant, job, result, payload["preparation_context"])
                if preparation_failures:
                    failure_notice = (
                        "Some filing package files could not be verified. Preparation remains incomplete. "
                        if any(failure.get("artifact_failure") for failure in preparation_failures)
                        else "Some filing assessments could not be verified and need review. "
                    )
                    result["reply"]["body"] = (
                        "Filing review notice: " + failure_notice + "Any filing readiness statements below remain "
                        "provisional pending review. Other accounting updates follow.\n\n"
                        + result["reply"]["body"]
                    )
                    if result["status"] == "ready_for_expert_review":
                        result["status"] = "bookkeeping_in_progress"
                    result["summary"]["risks"].append("Orchestrator filing-package verification failed; see scoped preparation blockers.")
                extraction_manifest = job_dir / "document-extraction.json"
                if extraction_manifest.is_file():
                    self.workspaces.ensure_source_evidence(
                        tenant["id"],
                        message["external_message_id"],
                        message.get("attachments", []),
                        extraction_manifest,
                    )
                # The agent and the evidence fallback create files as the private
                # workspace owner. Re-apply the read-only vault group boundary
                # before building references that the unprivileged gateway serves.
                self.workspaces.prepare_vault_view(tenant["id"])
                outbound_id = f"mail_{job_id.removeprefix('job_')}"
                reply = result["reply"]
                inbound = parse_inbound(
                    self.workspaces.read_inbound(tenant["id"], message["raw_path"])
                )
                if inbound.message_id != message["external_message_id"]:
                    raise ValueError("Preserved inbound Message-ID does not match the job")
                delivered_subject = _reply_subject(inbound.subject, reply["subject"])
                reply_references = _reply_references(inbound)
                projected_tenant = {**tenant, "status": result["status"]}
                projected_job = {**job, "status": "succeeded", "result": result}
                if self.store.get_outbound(outbound_id) is None:
                    vault_access = None
                    try:
                        vault_access = self.vault.after_job(
                            projected_tenant, outbound_id, projected_job
                        )
                    except Exception as exc:
                        self.store.audit(
                            "vault.refresh_failed",
                            {"job_id": job_id, "error_type": type(exc).__name__},
                            tenant["id"],
                        )
                    sender = self.settings.mail_sender or "books@eisledger.invalid"
                    domain = sender.rsplit("@", 1)[-1]
                    external_message_id = f"<reply-{job_id}@{domain}>"
                    delivered_body = reply["body"]
                    if vault_access:
                        vault_url, _ = vault_access
                        delivered_body = (
                            delivered_body.rstrip()
                            + "\n\n---\n"
                            + "View your read-only Eisledger vault:\n"
                            + vault_url
                            + "\n"
                            + "This link expires in "
                            + str(self.settings.vault_magic_link_minutes)
                            + " minutes."
                        )
                    raw_path = self.workspaces.write_outbound(
                        tenant["id"],
                        outbound_id,
                        sender,
                        tenant["email"],
                        delivered_subject,
                        delivered_body,
                        external_message_id,
                        inbound.message_id,
                        reply_references,
                        html_body=render_agent_reply(
                            subject=delivered_subject,
                            body=reply["body"],
                            company=self.vault.company_name(tenant),
                            recipient=tenant["email"],
                            ledger_url=vault_access[0] if vault_access else None,
                            expiry_minutes=self.settings.vault_magic_link_minutes,
                        ),
                    )
                    self.store.create_outbound(
                        {
                            "id": outbound_id,
                            "tenant_id": tenant["id"],
                            "job_id": job_id,
                            "external_message_id": external_message_id,
                            "recipient": tenant["email"],
                            "subject": delivered_subject,
                            # Keep the raw token only in the preserved .eml. The ordinary
                            # searchable body column contains exactly the delivered body
                            # before the short-lived vault footer.
                            "body": reply["body"],
                            "raw_path": raw_path,
                            "created_at": utcnow(),
                        },
                        vault_access[1] if vault_access else None,
                    )
                    if vault_access:
                        self.store.audit(
                            "vault.link_issued",
                            {
                                "outbound_id": outbound_id,
                                "delivery": "agent_reply_footer",
                            },
                            tenant["id"],
                        )
                else:
                    try:
                        self.vault.after_job(
                            projected_tenant, latest_job=projected_job
                        )
                    except Exception as exc:
                        self.store.audit(
                            "vault.refresh_failed",
                            {"job_id": job_id, "error_type": type(exc).__name__},
                            tenant["id"],
                        )
                self.store.finish_job(job_id, result)
                self.store.set_tenant_status(tenant["id"], result["status"])
                self.store.set_reply_language(tenant["id"], result.get("reply", {}).get("language"))
                # An accepted job received this unresolved recovery evidence (or
                # is an explicit retry), so those failures need no further follow-up.
                self.store.resolve_recoveries(tenant["id"],
                    [row["job_id"] for row in payload["prior_recoveries"]] + [job.get("retry_of")], job_id)
                self.store.audit("job.succeeded", {"job_id": job_id}, tenant["id"])
            except Exception as exc:
                recovery = None
                try:
                    from .job_recovery import load
                    recovery = load(self.workspaces.job_directory(job_id),
                        self.workspaces.workspace(tenant['id']), job_id, tenant['id'])
                except (OSError, ValueError, KeyError, TypeError):
                    self.store.audit('job.recovery_evidence_invalid', {'job_id': job_id}, tenant['id'])
                self.store.fail_job(job_id, str(exc), recovery=recovery)
                self.store.set_tenant_status(tenant["id"], "agent_error")
                self.store.audit(
                    "job.failed", {"job_id": job_id, "error": str(exc)}, tenant["id"]
                )
                try:
                    self._queue_failed_job_reply(tenant, job, message)
                except Exception as reply_exc:
                    self.store.audit(
                        "job.reply_failed",
                        {"job_id": job_id, "error": str(reply_exc)},
                        tenant["id"],
                    )
                    raise
            return self.store.get_job(job_id)
