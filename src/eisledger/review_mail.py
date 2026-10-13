"""Reviewer email from the official Eisledger mailbox, and replies back to the case.

A reviewer drafts, reads the exact rendered message and confirms it by digest.
Only then is it queued for the mail worker. Client replies on that thread are
routed to the review case instead of starting an autonomous agent job.
"""
from __future__ import annotations

import hashlib
import json
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import format_datetime
from datetime import UTC, datetime

from .review_auth import ReviewError
from .util import new_id, utcnow

MAX_SUBJECT, MAX_BODY = 300, 50_000


def render(reviewer: dict, sender: str, recipient: str, subject: str, body: str,
           message_id: str, in_reply_to: str | None, references: tuple[str, ...]) -> bytes:
    message = EmailMessage()
    message["From"] = Address(display_name=f"{reviewer['display_name']} (Eisledger)", addr_spec=sender)
    message["Reply-To"] = sender
    message["To"] = recipient
    message["Subject"] = subject
    message["Date"] = format_datetime(datetime.now(UTC))
    message["Message-ID"] = message_id
    if in_reply_to:
        message["In-Reply-To"] = in_reply_to
        message["References"] = " ".join(dict.fromkeys((*references, in_reply_to)))
    signature = f"\n\n-- \n{reviewer['display_name']}\n{reviewer['title']}, Eisledger\n{sender}\n"
    message.set_content(body.rstrip() + signature)
    return message.as_bytes()


class ReviewMail:
    def __init__(self, settings, store, workspaces):
        self.settings = settings
        self.store = store
        self.workspaces = workspaces

    @property
    def sender(self) -> str:
        return self.settings.mail_sender or "books@eisledger.invalid"

    def draft(self, db, case: dict, tenant: dict, reviewer: dict, subject, body, in_reply_to=None) -> dict:
        if not isinstance(subject, str) or not subject.strip() or len(subject) > MAX_SUBJECT or "\n" in subject:
            raise ReviewError("invalid_subject")
        if not isinstance(body, str) or not body.strip() or len(body) > MAX_BODY:
            raise ReviewError("invalid_body")
        references: tuple[str, ...] = ()
        if in_reply_to:
            row = db.execute("SELECT external_message_id FROM messages WHERE tenant_id=? AND external_message_id=?",
                             (tenant["id"], in_reply_to)).fetchone()
            sent = db.execute("SELECT external_message_id FROM outbound_deliveries WHERE tenant_id=? AND external_message_id=?",
                              (tenant["id"], in_reply_to)).fetchone() or db.execute(
                "SELECT external_message_id FROM review_emails WHERE tenant_id=? AND external_message_id=?",
                (tenant["id"], in_reply_to)).fetchone()
            if not row and not sent:
                raise ReviewError("in_reply_to_not_in_tenant_correspondence")
            references = (in_reply_to,)
        email_id = new_id("rmail")
        domain = self.sender.rsplit("@", 1)[-1]
        message_id = f"<review-{email_id}@{domain}>"
        raw = render(reviewer, self.sender, tenant["email"], subject.strip(), body, message_id,
                     in_reply_to, references)
        root = self.workspaces.workspace(tenant["id"])
        path = root / "outbox" / f"{email_id}.eml"
        path.parent.mkdir(parents=True, exist_ok=True)
        self.workspaces._write_bytes(path, raw)
        self.workspaces._ownership(path)
        digest = hashlib.sha256(raw).hexdigest()
        db.execute("""INSERT INTO review_emails (id,case_id,tenant_id,reviewer_id,state,recipient,subject,body,
            in_reply_to,references_json,external_message_id,raw_path,draft_sha256,created_at)
            VALUES (?,?,?,?,'draft',?,?,?,?,?,?,?,?,?)""",
                   (email_id, case["id"], tenant["id"], reviewer["id"], tenant["email"], subject.strip(), body,
                    in_reply_to, json.dumps(list(references)), message_id, str(path.relative_to(root)),
                    digest, utcnow()))
        return {"draft_id": email_id, "draft_sha256": digest, "from": f"{reviewer['display_name']} (Eisledger) <{self.sender}>",
                "to": tenant["email"], "subject": subject.strip(), "message_id": message_id,
                "rendered_text": raw.decode("utf-8", "replace")}

    def confirm(self, db, case: dict, reviewer: dict, draft_id, draft_sha256) -> dict:
        row = db.execute("SELECT * FROM review_emails WHERE id=? AND case_id=? AND reviewer_id=?",
                         (draft_id, case["id"], reviewer["id"])).fetchone()
        if not row:
            raise ReviewError("draft_not_found")
        if row["state"] != "draft":
            return {"draft_id": draft_id, "state": row["state"], "message_id": row["external_message_id"]}
        if not isinstance(draft_sha256, str) or draft_sha256 != row["draft_sha256"]:
            raise ReviewError("draft_digest_mismatch")
        raw = self.workspaces.read_outbound(row["tenant_id"], row["raw_path"])
        if hashlib.sha256(raw).hexdigest() != row["draft_sha256"]:
            raise ReviewError("draft_changed_on_disk")
        db.execute("UPDATE review_emails SET state='pending',queued_at=? WHERE id=? AND state='draft'",
                   (utcnow(), draft_id))
        return {"draft_id": draft_id, "state": "pending", "message_id": row["external_message_id"]}

    def discard(self, db, case: dict, reviewer: dict, draft_id) -> dict:
        updated = db.execute("UPDATE review_emails SET state='discarded' WHERE id=? AND case_id=? AND reviewer_id=? AND state='draft'",
                             (draft_id, case["id"], reviewer["id"])).rowcount
        if not updated:
            raise ReviewError("draft_not_found")
        return {"draft_id": draft_id, "state": "discarded"}

    # -- delivery (mail worker thread) ------------------------------------
    def deliver_pending(self, adapter, stop=None) -> int:
        delivered = 0
        while stop is None or not stop.is_set():
            with self.store.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute("SELECT * FROM review_emails WHERE state='pending' ORDER BY queued_at,id LIMIT 1").fetchone()
                if row is None:
                    return delivered
                db.execute("UPDATE review_emails SET state='sending',delivery_attempts=delivery_attempts+1,last_delivery_error=NULL WHERE id=?",
                           (row["id"],))
            try:
                raw = self.workspaces.read_outbound(row["tenant_id"], row["raw_path"])
                if hashlib.sha256(raw).hexdigest() != row["draft_sha256"]:
                    raise ValueError("confirmed message changed on disk")
                adapter.deliver(row["recipient"], raw)
            except Exception as exc:
                with self.store.connect() as db:
                    db.execute("UPDATE review_emails SET state='pending',last_delivery_error=? WHERE id=? AND state='sending'",
                               (f"{type(exc).__name__}: delivery failed", row["id"]))
                raise
            with self.store.connect() as db:
                db.execute("UPDATE review_emails SET state='sent',delivered_at=? WHERE id=? AND state='sending'",
                           (utcnow(), row["id"]))
                db.execute("""INSERT INTO review_events (case_id,tenant_id,reviewer_id,event_type,visibility,details_json,created_at)
                    VALUES (?,?,?,?,?,?,?)""", (row["case_id"], row["tenant_id"], row["reviewer_id"], "email.sent",
                                                "client_visible", json.dumps({"email_id": row["id"],
                                                "message_id": row["external_message_id"], "subject": row["subject"]}), utcnow()))
            self.store.audit("review.mail_delivered", {"email_id": row["id"], "message_id": row["external_message_id"]},
                             row["tenant_id"])
            delivered += 1
        return delivered

    def recover(self) -> None:
        with self.store.connect() as db:
            db.execute("UPDATE review_emails SET state='pending' WHERE state='sending'")
            db.execute("UPDATE review_staff_mail SET state='pending' WHERE state='sending'")

    # -- staff notifications ----------------------------------------------
    def queue_staff(self, db, case: dict, reviewer: dict, kind: str, bucket: str, subject: str, body: str) -> bool:
        """Queue one idempotent notification to a reviewer's registered staff address."""
        if db.execute("SELECT 1 FROM review_staff_mail WHERE case_id=? AND reviewer_id=? AND kind=? AND bucket=?",
                      (case["id"], reviewer["id"], kind, bucket)).fetchone():
            return False
        mail_id = new_id("rstaff")
        message_id = f"<{mail_id}@{self.sender.rsplit('@', 1)[-1]}>"
        message = EmailMessage()
        message["From"] = Address(display_name="Eisledger Review", addr_spec=self.sender)
        message["To"] = reviewer["email"]
        message["Subject"] = subject
        message["Date"] = format_datetime(datetime.now(UTC))
        message["Message-ID"] = message_id
        message["Auto-Submitted"] = "auto-generated"
        message["X-Auto-Response-Suppress"] = "All"
        message.set_content(body.rstrip() + "\n\nThis is an automatic staff notification. Do not reply; "
                            "replies to this mailbox are not read.\n")
        directory = self.settings.data_root / "control" / "review-mail"
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{mail_id}.eml"
        self.workspaces._write_bytes(path, message.as_bytes())
        db.execute("""INSERT INTO review_staff_mail (id,case_id,reviewer_id,kind,bucket,recipient,subject,external_message_id,
            raw_path,state,created_at) VALUES (?,?,?,?,?,?,?,?,?,'pending',?)""",
                   (mail_id, case["id"], reviewer["id"], kind, bucket, reviewer["email"], subject, message_id,
                    str(path.relative_to(self.settings.data_root)), utcnow()))
        return True

    def deliver_staff(self, adapter, stop=None) -> int:
        delivered = 0
        while stop is None or not stop.is_set():
            with self.store.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute("SELECT * FROM review_staff_mail WHERE state='pending' ORDER BY created_at,id LIMIT 1").fetchone()
                if row is None:
                    return delivered
                db.execute("UPDATE review_staff_mail SET state='sending',delivery_attempts=delivery_attempts+1 WHERE id=?",
                           (row["id"],))
            try:
                adapter.deliver(row["recipient"], self.workspaces.read_control_mail(row["raw_path"]))
            except Exception as exc:
                with self.store.connect() as db:
                    db.execute("UPDATE review_staff_mail SET state='pending',last_delivery_error=? WHERE id=?",
                               (f"{type(exc).__name__}: delivery failed", row["id"]))
                raise
            with self.store.connect() as db:
                db.execute("UPDATE review_staff_mail SET state='sent',delivered_at=? WHERE id=?", (utcnow(), row["id"]))
            delivered += 1
        return delivered

    # -- inbound routing --------------------------------------------------
    def route_inbound(self, tenant: dict, thread_ids: tuple[str, ...], message_id: str, job: dict) -> dict | None:
        """Route a client reply on a reviewer thread to its open case; keep the job unstarted."""
        ids = [value for value in dict.fromkeys(thread_ids) if value][:50]
        if not ids or job.get("status") != "queued":
            return None
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            marks = ",".join("?" for _ in ids)
            row = db.execute(f"""SELECT e.case_id FROM review_emails e JOIN review_cases c ON c.id=e.case_id
                WHERE e.tenant_id=? AND e.external_message_id IN ({marks}) AND c.state!='closed'
                ORDER BY e.created_at DESC LIMIT 1""", (tenant["id"], *ids)).fetchone()
            if not row:
                return None
            if not db.execute("UPDATE jobs SET status='review_routed' WHERE id=? AND status='queued'",
                              (job["id"],)).rowcount:
                return None
            db.execute("INSERT OR IGNORE INTO review_inbound VALUES (?,?,?,?,?,NULL)",
                       (message_id, row["case_id"], tenant["id"], job["id"], utcnow()))
            db.execute("""INSERT INTO review_events (case_id,tenant_id,event_type,visibility,details_json,created_at)
                VALUES (?,?,?,?,?,?)""", (row["case_id"], tenant["id"], "client.replied", "professional_internal",
                                          json.dumps({"message_id": message_id, "job_id": job["id"]}), utcnow()))
            updated = dict(db.execute("SELECT * FROM jobs WHERE id=?", (job["id"],)).fetchone())
        self.store.audit("review.inbound_routed", {"message_id": message_id, "case_id": row["case_id"],
                                                   "job_id": job["id"]}, tenant["id"])
        return updated
