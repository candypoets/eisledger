"""Operator-only exact-message recovery; intentionally not an HTTP/mail capability."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from .contributors import fingerprint
from .mail import parse_inbound
from .mail_auth import authentication_results_evidence, decision_values
from .util import new_id, normalize_email, utcnow


def recover_owner_cc(service, *, message_id: str, tenant_id: str, raw_sha256: str,
                     profile_sha256: str, operator: str, authorization: str):
    """Accept one preserved rejection, never caller-supplied MIME/auth headers.

    Caller is a trusted operator inside the orchestrator. All matching and mutable
    routing/profile checks run under the same SQLite write transaction as intake.
    No job execution or outbound send is performed here.
    """
    if not operator.strip() or not authorization.strip():
        raise ValueError("Named operator and explicit authorization required")
    settings = service.settings
    if (settings.mail_mode != "imap_smtp"
            or settings.mail_authentication_mode != "authentication_results"
            or not settings.auth_results_receiver_guarantee
            or not settings.trusted_authserv_ids):
        raise ValueError("Trusted receiver boundary required for recovery")
    prior = service.store.get_authentication_decision(message_id)
    if (not prior or prior["decision"] != "rejected"
            or prior["reason"] != "contributor_verified_client_missing"
            or prior["evidence_source"] != "receiver"):
        raise ValueError("Not an eligible receiver-preserved owner-CC rejection")
    relative = Path(prior["raw_path"] or "")
    if relative.is_absolute() or relative.parts[:2] != ("control", "mail-quarantine"):
        raise ValueError("Original evidence is not in mail quarantine")
    raw = service.workspaces.read_control_mail(str(relative))
    if hashlib.sha256(raw).hexdigest() != raw_sha256:
        raise ValueError("Original MIME digest mismatch")
    mail = parse_inbound(raw)
    if mail.message_id != message_id or mail.from_email != prior["normalized_from"]:
        raise ValueError("Original message identity mismatch")
    evidence = authentication_results_evidence(raw, settings.trusted_authserv_ids)
    acceptance = decision_values(message_id, mail.from_email, evidence, "accepted",
                                 "operator_owner_cc_recovery", tenant_id=tenant_id,
                                 created_at=utcnow())
    evidence_keys = ("evidence_source", "trusted_authserv_id", "dmarc_result",
                     "dmarc_from_domain", "dkim_result", "dkim_signing_domain",
                     "dkim_identity", "spf_result", "spf_domain", "spf_identity")
    if any(acceptance[key] != prior[key] for key in evidence_keys):
        raise ValueError("Reparsed receiver evidence differs from original decision")
    digest = fingerprint(mail)
    context_path = service.workspaces.workspace(tenant_id) / "company" / "profile.json"

    def validate(db):
        original = db.execute("SELECT * FROM inbound_authentication_decisions WHERE external_message_id=?",
                              (message_id,)).fetchone()
        if not original or dict(original) != prior:
            raise ValueError("Original rejection changed")
        pin = db.execute("SELECT * FROM mail_intake_fingerprints WHERE external_message_id=?",
                         (message_id,)).fetchone()
        if not pin or pin["fingerprint"] != digest:
            raise ValueError("Message-ID fingerprint mismatch")
        previous = db.execute("SELECT * FROM inbound_mail_recoveries WHERE external_message_id=?",
                              (message_id,)).fetchone()
        if previous:
            if (previous["tenant_id"] != tenant_id or previous["raw_sha256"] != raw_sha256
                    or json.loads(previous["authorization_json"])["profile_sha256"] != profile_sha256):
                raise ValueError("Recovery retry conflicts with original binding")
            return None  # Store returns the existing job without rewriting evidence.
        if pin["disposition"] != "rejected":
            raise ValueError("Message is not rejected")
        for table in ("messages", "onboarding_inbound_messages"):
            if db.execute(f"SELECT 1 FROM {table} WHERE external_message_id=?", (message_id,)).fetchone():
                raise ValueError("Message already accepted or staged")
        tenant = db.execute("SELECT * FROM tenants WHERE id=?", (tenant_id,)).fetchone()
        identity = db.execute("SELECT * FROM routing_identities WHERE email=?", (mail.from_email,)).fetchone()
        if (not tenant or tenant["email"] != mail.from_email or not identity
                or identity["tenant_id"] != tenant_id or not identity["verified_at"]):
            raise ValueError("Current verified owner routing mismatch")
        profile = db.execute("SELECT * FROM sender_authentication_profiles WHERE routing_email=?",
                             (mail.from_email,)).fetchone()
        if not profile or profile["tenant_id"] != tenant_id:
            raise ValueError("Current authentication profile missing")
        decision, reason = service._authentication_decision(mail.from_email, evidence, dict(profile))
        if decision != "accepted":
            raise ValueError(f"Current owner authentication failed: {reason}")
        visible = set(mail.to_emails + mail.cc_emails)
        mailbox = normalize_email(settings.mail_sender or "")
        if mailbox not in visible:
            raise ValueError("Service recipient missing")
        for recipient in visible - {mailbox}:
            if db.execute("SELECT 1 FROM routing_identities WHERE email=? AND verified_at IS NOT NULL",
                          (recipient,)).fetchone():
                raise ValueError("Explicit client recipient is not ordinary-CC recovery")
        context_bytes = context_path.read_bytes()
        if hashlib.sha256(context_bytes).hexdigest() != profile_sha256:
            raise ValueError("Authorized company context changed")
        context = json.loads(context_bytes)
        return {"fingerprint": digest, "original_decision": prior,
                "authorization": {"operator": operator, "reason": authorization,
                                  "profile_sha256": profile_sha256,
                                  "company_profile_snapshot": context,
                                  "context_policy": "Use the explicitly authorized current company context; do not invent inputs or claim simulation as real-world accounting.",
                                  "quarantine_path": str(relative), "authorized_at": utcnow()}}

    with service._ingest_lock:
        _, job, created = service.store.accept_inbound(
            {"tenant_id": tenant_id, "external_message_id": message_id,
             "sender": mail.from_email, "subject": mail.subject, "body": mail.text,
             "raw_path": None, "attachments_json": "[]", "created_at": utcnow()},
            {"id": new_id("job"), "tenant_id": tenant_id, "status": "queued", "created_at": utcnow()},
            acceptance,
            {"to": mail.to_emails, "cc": mail.cc_emails, "raw_sha256": raw_sha256, "delegation": None},
            evidence_writer=lambda: service.workspaces.store_inbound(tenant_id, mail),
            recovery_validator=validate,
        )
    return job, created


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("message-id", "tenant-id", "raw-sha256", "profile-sha256", "operator", "authorization"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--process", action="store_true", help="Run the recovered job; normal outbox worker delivers its reply")
    args = parser.parse_args()
    from .config import Settings
    from .service import EisledgerService

    service = EisledgerService(Settings.from_env())
    values = vars(args).copy()
    process = values.pop("process")
    job, created = recover_owner_cc(service, **values)
    print(json.dumps({"job_id": job["id"], "status": job["status"], "created": created}), flush=True)
    if process:
        job = service.process_job(job["id"])
        print(json.dumps({"job_id": job["id"], "status": job["status"]}), flush=True)


if __name__ == "__main__":
    main()
