"""Tenant-local inbound grants. These never create routing or Vault identities."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from email import policy
from email.parser import BytesParser
from typing import Any
from urllib.parse import urlsplit

from .util import new_id, normalize_email, utcnow

SCHEMA = """
CREATE TABLE IF NOT EXISTS email_contributors (
 id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id),
 email TEXT NOT NULL, label TEXT, state TEXT NOT NULL,
 version INTEGER NOT NULL DEFAULT 1, profile_json TEXT,
 added_at TEXT NOT NULL, revoked_at TEXT, last_accepted_mail_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS contributor_current_grant ON email_contributors(tenant_id,email) WHERE state!='revoked';
CREATE INDEX IF NOT EXISTS contributor_sender ON email_contributors(email,state);
CREATE TABLE IF NOT EXISTS mail_intake_fingerprints (
 external_message_id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL,
 disposition TEXT NOT NULL DEFAULT 'seen'
);
CREATE TABLE IF NOT EXISTS inbound_mail_provenance (
 external_message_id TEXT PRIMARY KEY REFERENCES messages(external_message_id),
 to_json TEXT NOT NULL, cc_json TEXT NOT NULL, raw_sha256 TEXT NOT NULL,
 delegation_json TEXT
);
"""


def fingerprint(mail: Any) -> str:
    # MIME boundaries and receiver transit headers can differ on a redelivery.
    # The routing/content/thread/attachment identity must not change.
    mime = BytesParser(policy=policy.default).parsebytes(mail.raw)
    body_parts = [
        (
            p.get_content_type(),
            p.get_content_disposition(),
            p.get_filename(),
            hashlib.sha256(p.get_payload(decode=True) or b"").hexdigest(),
        )
        for p in mime.walk()
        if not p.is_multipart()
    ]
    value = [
        mail.from_email,
        mail.to_emails,
        mail.cc_emails,
        mail.subject,
        mail.text,
        body_parts,
        mail.in_reply_to,
        mail.references,
        [
            (a.filename, a.content_type, hashlib.sha256(a.content).hexdigest())
            for a in mail.attachments
        ],
    ]
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def csrf_token(session: str) -> str:
    return hmac.new(
        session.encode(), b"vault-email-contributors-v1", hashlib.sha256
    ).hexdigest()


def owner_session(connection: Any, session_hash: str) -> dict | None:
    row = connection.execute(
        """SELECT s.* FROM vault_sessions s
        JOIN vault_subjects v ON v.id=s.subject_id AND v.tenant_id=s.tenant_id
        JOIN tenants t ON t.id=s.tenant_id AND t.email=s.routing_email
        JOIN routing_identities r ON r.email=s.routing_email AND r.tenant_id=s.tenant_id
        WHERE s.session_hash=? AND s.status='active' AND s.expires_at>?
        AND v.status='active'""",
        (session_hash, utcnow()),
    ).fetchone()
    return dict(row) if row else None


class ContributorStoreMixin:
    def contributor(self, tenant_id: str, email: str) -> dict | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM email_contributors WHERE tenant_id=? AND email=? ORDER BY added_at DESC,rowid DESC LIMIT 1",
                (tenant_id, email),
            ).fetchone()
        return dict(row) if row else None

    def known_contributor(self, email: str) -> bool:
        with self.connect() as db:
            return (
                db.execute(
                    "SELECT 1 FROM email_contributors WHERE email=?", (email,)
                ).fetchone()
                is not None
            )

    def verified_recipient_tenant(self, email: str) -> dict | None:
        with self.connect() as db:
            row = db.execute(
                """SELECT t.* FROM tenants t JOIN routing_identities r
                                ON r.tenant_id=t.id WHERE r.email=?""",
                (email,),
            ).fetchone()
        return dict(row) if row else None

    def bind_mail_fingerprint(self, message_id: str, digest: str) -> str:
        with self.connect() as db:
            db.execute(
                "INSERT OR IGNORE INTO mail_intake_fingerprints(external_message_id,fingerprint) VALUES (?,?)",
                (message_id, digest),
            )
            row = db.execute(
                "SELECT * FROM mail_intake_fingerprints WHERE external_message_id=?",
                (message_id,),
            ).fetchone()
            if row["fingerprint"] != digest:
                raise ValueError(
                    "Message-ID conflicts with preserved sender, recipients or content"
                )
        return row["disposition"]

    def reject_contribution(self, message_id: str) -> None:
        with self.connect() as db:
            db.execute(
                "UPDATE mail_intake_fingerprints SET disposition='rejected' WHERE external_message_id=? AND disposition='seen'",
                (message_id,),
            )

    def suspend_contributor(self, grant: dict) -> None:
        with self.connect() as db:
            db.execute(
                "UPDATE email_contributors SET state='suspended' WHERE id=? AND version=? AND state='active'",
                (grant["id"], grant["version"]),
            )


class ContributorManager:
    def __init__(self, vault: Any):
        self.vault = vault

    def request(self, session: str, action: str = "list", **values: str) -> dict:
        if not session or len(session) > 512:
            return {"ok": False, "error": "unauthorized"}
        store = self.vault.store
        session_hash = hashlib.sha256(session.encode()).hexdigest()
        with store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            owner = owner_session(db, session_hash)
            if not owner:
                return {"ok": False, "error": "owner_required"}
            tenant_id = owner["tenant_id"]
            if action != "list":
                if not hmac.compare_digest(
                    str(values.get("csrf_token", "")).encode(),
                    csrf_token(session).encode(),
                ):
                    return {"ok": False, "error": "invalid_csrf"}
                grant = None
                if action == "add":
                    email = values.get("email", "")
                    label = values.get("label", "")
                    try:
                        normalized = normalize_email(email)
                    except (ValueError, TypeError):
                        return {"ok": False, "error": "invalid_input"}
                    if (
                        not isinstance(email, str)
                        or normalized != email.strip().lower()
                        or len(email) > 254
                        or not isinstance(label, str)
                        or len(label) > 100
                        or any(ord(c) < 32 for c in email + label)
                        or "*" in normalized
                        or not re.fullmatch(
                            r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?",
                            normalized.rsplit("@", 1)[1],
                        )
                        or normalized
                        in {owner["routing_email"], self.vault.settings.mail_sender}
                    ):
                        return {"ok": False, "error": "invalid_input"}
                    grant = db.execute(
                        "SELECT * FROM email_contributors WHERE tenant_id=? AND email=? AND state!='revoked'",
                        (tenant_id, normalized),
                    ).fetchone()
                    if grant and grant["state"] != "revoked":
                        return {"ok": True, "changed": False}
                    if (
                        db.execute(
                            "SELECT COUNT(*) FROM email_contributors WHERE tenant_id=? AND state!='revoked'",
                            (tenant_id,),
                        ).fetchone()[0]
                        >= 20
                    ):
                        return {"ok": False, "error": "contributor_limit"}
                    grant_id = new_id("ectr")
                    now = utcnow()
                    db.execute(
                        """INSERT INTO email_contributors(id,tenant_id,email,label,state,added_at)
                        VALUES (?,?,?,?,'active',?)""",
                        (grant_id, tenant_id, normalized, label.strip() or None, now),
                    )
                elif action == "remove":
                    grant = db.execute(
                        "SELECT * FROM email_contributors WHERE id=? AND tenant_id=?",
                        (values.get("id", ""), tenant_id),
                    ).fetchone()
                    if not grant:
                        return {"ok": False, "error": "not_found"}
                    if grant["state"] == "revoked":
                        return {"ok": True, "changed": False}
                    grant_id, normalized, now = grant["id"], grant["email"], utcnow()
                    db.execute(
                        "UPDATE email_contributors SET state='revoked',version=version+1,revoked_at=? WHERE id=?",
                        (now, grant_id),
                    )
                else:
                    return {"ok": False, "error": "invalid_action"}
                outbound_id = new_id("vmail")
                sender = self.vault.settings.mail_sender or "books@eisledger.invalid"
                message_id = f"<{outbound_id}@{sender.rsplit('@', 1)[1]}>"
                path = self.vault.workspaces.write_vault_outbound(
                    outbound_id,
                    sender,
                    owner["routing_email"],
                    "Email contributors updated",
                    f"Email contributor {normalized} was {'added' if action == 'add' else 'removed'} in your Vault.\n"
                    "This change is already effective; no confirmation is needed.\n"
                    "Contributors cannot access your Vault or receive accounting replies.\n"
                    "Removal blocks future intake; already accepted jobs continue.\n",
                    message_id,
                )
                db.execute(
                    """INSERT INTO vault_outbound_messages
                    (id,link_id,tenant_id,recipient,external_message_id,raw_path,created_at)
                    VALUES (?,?,?,?,?,?,?)""",
                    (
                        outbound_id,
                        owner["link_id"],
                        tenant_id,
                        owner["routing_email"],
                        message_id,
                        path,
                        now,
                    ),
                )
                db.execute(
                    "INSERT INTO audit_events(tenant_id,event_type,details_json,created_at) VALUES (?,?,?,?)",
                    (
                        tenant_id,
                        f"contributor.{action}",
                        json.dumps(
                            {
                                "id": grant_id,
                                "email": normalized,
                                "actor_session_id": owner["id"],
                                "notification_outbound_id": outbound_id,
                            }
                        ),
                        now,
                    ),
                )
            rows = db.execute(
                """SELECT id,email,label,state,added_at,last_accepted_mail_at
                FROM email_contributors WHERE tenant_id=? AND state!='revoked' ORDER BY added_at,id""",
                (tenant_id,),
            ).fetchall()
        if action != "list" and self.vault.delivery_notifier is not None:
            self.vault.delivery_notifier()
        public_url = urlsplit(self.vault.settings.vault_base_url or "")
        origin = (
            f"{public_url.scheme}://{public_url.netloc}"
            if public_url.scheme in {"http", "https"} and public_url.netloc
            else None
        )
        return {
            "ok": True,
            "schema_version": 1,
            "contributors": [dict(r) for r in rows],
            "csrf_token": csrf_token(session),
            "owner_email": owner["routing_email"],
            "origin": origin,
            "changed": action != "list",
        }

    def suspend(self, grant: dict, message_id: str) -> None:
        """Authenticated binding changes suspend this grant, never the sender's other identities."""
        with self.vault.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            updated = db.execute(
                "UPDATE email_contributors SET state='suspended' WHERE id=? AND version=? AND state='active'",
                (grant["id"], grant["version"]),
            )
            if not updated.rowcount:
                return
            now = utcnow()
            owner = db.execute(
                """SELECT t.email,l.id AS link_id FROM tenants t
                JOIN routing_identities r ON r.email=t.email AND r.tenant_id=t.id
                JOIN vault_magic_links l ON l.tenant_id=t.id AND l.routing_email=t.email
                WHERE t.id=? ORDER BY l.issued_at DESC LIMIT 1""",
                (grant["tenant_id"],),
            ).fetchone()
            outbound_id = None
            if owner:
                outbound_id = new_id("vmail")
                sender = self.vault.settings.mail_sender or "books@eisledger.invalid"
                external_id = f"<{outbound_id}@{sender.rsplit('@', 1)[1]}>"
                path = self.vault.workspaces.write_vault_outbound(
                    outbound_id,
                    sender,
                    owner["email"],
                    "Email contributor suspended",
                    f"Email contributor {grant['email']} was suspended because its authenticated sender binding changed.\n"
                    "The new message was not accepted. If the change is expected, remove and re-add this contributor in your Vault.\n"
                    "Already accepted work continues. No confirmation link or invitation is involved.\n",
                    external_id,
                )
                db.execute(
                    """INSERT INTO vault_outbound_messages
                    (id,link_id,tenant_id,recipient,external_message_id,raw_path,created_at) VALUES (?,?,?,?,?,?,?)""",
                    (
                        outbound_id,
                        owner["link_id"],
                        grant["tenant_id"],
                        owner["email"],
                        external_id,
                        path,
                        now,
                    ),
                )
            db.execute(
                "INSERT INTO audit_events(tenant_id,event_type,details_json,created_at) VALUES (?,?,?,?)",
                (
                    grant["tenant_id"],
                    "contributor.suspended",
                    json.dumps(
                        {
                            "id": grant["id"],
                            "message_id": message_id,
                            "reason": "authentication_profile_changed",
                            "notification_outbound_id": outbound_id,
                        }
                    ),
                    now,
                ),
            )
