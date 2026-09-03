from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from .util import utcnow


SCHEMA = """
CREATE TABLE IF NOT EXISTS tenants (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    legal_name TEXT,
    odoo_database TEXT NOT NULL UNIQUE,
    workspace TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    external_message_id TEXT NOT NULL UNIQUE,
    sender TEXT NOT NULL,
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    raw_path TEXT NOT NULL,
    attachments_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    message_id INTEGER NOT NULL REFERENCES messages(id),
    status TEXT NOT NULL,
    result_json TEXT,
    error TEXT,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT
);
CREATE TABLE IF NOT EXISTS outbound_messages (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    job_id TEXT NOT NULL REFERENCES jobs(id),
    external_message_id TEXT NOT NULL UNIQUE,
    recipient TEXT NOT NULL,
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    raw_path TEXT NOT NULL,
    delivery_status TEXT NOT NULL DEFAULT 'pending',
    delivery_attempts INTEGER NOT NULL DEFAULT 0,
    last_delivery_error TEXT,
    delivered_at TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS onboarding_inbound_messages (
    external_message_id TEXT PRIMARY KEY,
    sender TEXT NOT NULL,
    raw_path TEXT NOT NULL,
    kind TEXT NOT NULL,
    challenge_id TEXT,
    received_at TEXT NOT NULL,
    handled_at TEXT,
    released_at TEXT
);
CREATE TABLE IF NOT EXISTS verification_challenges (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    original_external_message_id TEXT NOT NULL UNIQUE
        REFERENCES onboarding_inbound_messages(external_message_id),
    code_hash TEXT NOT NULL,
    challenge_kind TEXT NOT NULL DEFAULT 'reply_thread',
    status TEXT NOT NULL,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL,
    resend_count INTEGER NOT NULL DEFAULT 0,
    max_resends INTEGER NOT NULL,
    current_outbound_id TEXT NOT NULL,
    verification_external_message_id TEXT,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    last_sent_at TEXT NOT NULL,
    verified_at TEXT
);
CREATE TABLE IF NOT EXISTS verification_outbound_messages (
    id TEXT PRIMARY KEY,
    challenge_id TEXT NOT NULL REFERENCES verification_challenges(id),
    recipient TEXT NOT NULL,
    external_message_id TEXT NOT NULL UNIQUE,
    raw_path TEXT NOT NULL,
    delivery_status TEXT NOT NULL DEFAULT 'pending',
    delivery_attempts INTEGER NOT NULL DEFAULT 0,
    last_delivery_error TEXT,
    delivered_at TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS routing_identities (
    email TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    verified_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sender_authentication_profiles (
    routing_email TEXT PRIMARY KEY REFERENCES routing_identities(email),
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    normalized_from TEXT NOT NULL,
    trusted_authserv_id TEXT NOT NULL,
    dmarc_result TEXT NOT NULL,
    dkim_signing_domain TEXT NOT NULL,
    dkim_identity TEXT,
    spf_domain TEXT,
    spf_identity TEXT,
    enrolled_from_message_id TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    review_reason TEXT
);
CREATE TABLE IF NOT EXISTS inbound_authentication_decisions (
    external_message_id TEXT PRIMARY KEY,
    normalized_from TEXT NOT NULL,
    tenant_id TEXT REFERENCES tenants(id),
    decision TEXT NOT NULL,
    reason TEXT NOT NULL,
    evidence_source TEXT,
    trusted_authserv_id TEXT,
    dmarc_result TEXT,
    dmarc_from_domain TEXT,
    dkim_result TEXT,
    dkim_signing_domain TEXT,
    dkim_identity TEXT,
    spf_result TEXT,
    spf_domain TEXT,
    spf_identity TEXT,
    raw_path TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS vault_subjects (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL UNIQUE REFERENCES tenants(id),
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    revoked_at TEXT
);
CREATE TABLE IF NOT EXISTS vault_magic_links (
    id TEXT PRIMARY KEY,
    subject_id TEXT NOT NULL REFERENCES vault_subjects(id),
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    routing_email TEXT NOT NULL REFERENCES routing_identities(email),
    token_hash TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL,
    outbound_id TEXT NOT NULL UNIQUE,
    issued_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used_at TEXT,
    revoked_at TEXT
);
CREATE TABLE IF NOT EXISTS vault_access_grants (
    id TEXT PRIMARY KEY,
    link_id TEXT REFERENCES vault_magic_links(id),
    grant_hash TEXT NOT NULL UNIQUE,
    purpose TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used_at TEXT
);
CREATE TABLE IF NOT EXISTS vault_sessions (
    id TEXT PRIMARY KEY,
    subject_id TEXT NOT NULL REFERENCES vault_subjects(id),
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    routing_email TEXT NOT NULL REFERENCES routing_identities(email),
    link_id TEXT NOT NULL REFERENCES vault_magic_links(id),
    session_hash TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    revoked_at TEXT
);
CREATE TABLE IF NOT EXISTS vault_outbound_messages (
    id TEXT PRIMARY KEY,
    link_id TEXT NOT NULL REFERENCES vault_magic_links(id),
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    recipient TEXT NOT NULL,
    external_message_id TEXT NOT NULL UNIQUE,
    raw_path TEXT NOT NULL,
    delivery_status TEXT NOT NULL DEFAULT 'pending',
    delivery_attempts INTEGER NOT NULL DEFAULT 0,
    last_delivery_error TEXT,
    delivered_at TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id TEXT,
    event_type TEXT NOT NULL,
    details_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS jobs_tenant_status ON jobs(tenant_id, status);
CREATE UNIQUE INDEX IF NOT EXISTS verification_one_challenge_per_email
    ON verification_challenges(email);
CREATE INDEX IF NOT EXISTS verification_outbound_delivery
    ON verification_outbound_messages(delivery_status, created_at);
CREATE INDEX IF NOT EXISTS inbound_authentication_tenant
    ON inbound_authentication_decisions(tenant_id, created_at);
CREATE INDEX IF NOT EXISTS sender_authentication_status
    ON sender_authentication_profiles(status, updated_at);
CREATE INDEX IF NOT EXISTS vault_magic_link_route
    ON vault_magic_links(routing_email, issued_at);
CREATE INDEX IF NOT EXISTS vault_session_lookup
    ON vault_sessions(session_hash, status);
CREATE INDEX IF NOT EXISTS vault_outbound_delivery
    ON vault_outbound_messages(delivery_status, created_at);
"""


class Store:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.executescript(SCHEMA)
            self._migrate(connection)

    @staticmethod
    def _migrate(connection: sqlite3.Connection) -> None:
        """Apply additive SQLite changes for control databases from older releases."""
        columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(outbound_messages)")
        }
        additions = {
            "external_message_id": "TEXT",
            "delivery_status": "TEXT NOT NULL DEFAULT 'pending'",
            "delivery_attempts": "INTEGER NOT NULL DEFAULT 0",
            "last_delivery_error": "TEXT",
            "delivered_at": "TEXT",
        }
        for name, declaration in additions.items():
            if name not in columns:
                connection.execute(
                    f"ALTER TABLE outbound_messages ADD COLUMN {name} {declaration}"
                )
        connection.execute(
            """UPDATE outbound_messages
               SET external_message_id = '<legacy-' || id || '@eisledger.invalid>'
               WHERE external_message_id IS NULL OR external_message_id = ''"""
        )
        connection.execute(
            """UPDATE outbound_messages SET delivery_status = 'pending'
               WHERE delivery_status IS NULL OR delivery_status = ''"""
        )
        # Rows with this exact Message-ID were created by the legacy backfill above,
        # never by the real outbound path. Keep them as historical evidence without
        # making pre-feature replies eligible for first-time SMTP delivery. Re-running
        # this also repairs databases touched by the earlier pending backfill.
        connection.execute(
            """UPDATE outbound_messages
               SET delivery_status = 'sent',
                   delivered_at = COALESCE(delivered_at, created_at)
               WHERE external_message_id =
                   '<legacy-' || id || '@eisledger.invalid>'"""
        )
        connection.execute(
            """CREATE UNIQUE INDEX IF NOT EXISTS
               outbound_external_message_id ON outbound_messages(external_message_id)"""
        )
        connection.execute(
            """CREATE INDEX IF NOT EXISTS outbound_delivery_status
               ON outbound_messages(delivery_status, created_at)"""
        )
        onboarding_columns = {
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(onboarding_inbound_messages)"
            )
        }
        if "handled_at" not in onboarding_columns:
            connection.execute(
                """ALTER TABLE onboarding_inbound_messages
                   ADD COLUMN handled_at TEXT"""
            )
        challenge_columns = {
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(verification_challenges)"
            )
        }
        if "challenge_kind" not in challenge_columns:
            # Rows from the short-lived code challenge implementation cannot be
            # authenticated by reply threading. They must rotate to a fresh
            # reply-thread challenge before they can verify an address.
            connection.execute(
                """ALTER TABLE verification_challenges
                   ADD COLUMN challenge_kind TEXT NOT NULL DEFAULT 'legacy_code'"""
            )
        connection.execute(
            """UPDATE verification_challenges
               SET resend_count = 0,
                   max_resends = CASE WHEN max_resends < 1 THEN 1 ELSE max_resends END
               WHERE challenge_kind = 'legacy_code'
                 AND status IN ('pending', 'expired', 'locked')"""
        )
        connection.execute(
            """UPDATE verification_outbound_messages
               SET delivery_status = 'superseded'
               WHERE challenge_id IN (
                   SELECT id FROM verification_challenges
                   WHERE challenge_kind = 'legacy_code'
               )
                 AND delivery_status IN ('pending', 'sending')"""
        )
        connection.execute("DROP INDEX IF EXISTS verification_challenge_code_hash")
        for table in (
            "sender_authentication_profiles",
            "inbound_authentication_decisions",
        ):
            auth_columns = {
                row["name"]
                for row in connection.execute(f"PRAGMA table_info({table})")
            }
            if "spf_identity" not in auth_columns:
                connection.execute(
                    f"ALTER TABLE {table} ADD COLUMN spf_identity TEXT"
                )
        connection.execute(
            """UPDATE sender_authentication_profiles
               SET spf_identity = routing_email
               WHERE spf_identity IS NULL AND spf_domain IS NOT NULL"""
        )
        # An interrupted pre-feature verification cannot be resumed because its
        # reply never carried a durable receiver-authentication decision.
        connection.execute(
            """UPDATE verification_challenges
               SET status = 'authentication_review_required'
               WHERE (
                   status = 'verifying'
                   OR (
                       status = 'verified'
                       AND EXISTS (
                           SELECT 1 FROM onboarding_inbound_messages AS inbound
                           WHERE inbound.external_message_id =
                                 verification_challenges.original_external_message_id
                             AND inbound.released_at IS NULL
                       )
                   )
               )
                 AND NOT EXISTS (
                     SELECT 1 FROM inbound_authentication_decisions AS auth
                     WHERE auth.external_message_id =
                           verification_challenges.verification_external_message_id
                       AND auth.decision = 'enrollment_pass'
                 )"""
        )
        # Queued/running jobs accepted before per-message authentication have no
        # receiver-trusted decision. They must never launch after an upgrade.
        connection.execute(
            """UPDATE jobs
               SET status = 'failed',
                   error = COALESCE(
                       error,
                       'sender authentication unavailable after security upgrade'
                   ),
                   finished_at = COALESCE(finished_at, ?)
               WHERE status IN ('queued', 'running')
                 AND NOT EXISTS (
                     SELECT 1 FROM inbound_authentication_decisions AS auth
                     JOIN messages AS message
                       ON message.external_message_id = auth.external_message_id
                     WHERE message.id = jobs.message_id
                       AND auth.decision IN (
                           'accepted',
                           'released_after_authenticated_verification'
                       )
                 )""",
            (utcnow(),),
        )

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        return connection

    @staticmethod
    def _dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
        return dict(row) if row else None

    def create_tenant(self, values: dict[str, Any]) -> dict[str, Any]:
        with self.connect() as connection:
            connection.execute(
                """INSERT INTO tenants
                (id, email, legal_name, odoo_database, workspace, status, created_at)
                VALUES (:id, :email, :legal_name, :odoo_database, :workspace, :status, :created_at)""",
                values,
            )
        return self.get_tenant(values["id"])

    def get_tenant(self, tenant_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM tenants WHERE id = ?", (tenant_id,)
            ).fetchone()
        return self._dict(row)

    def tenant_by_email(self, email: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM tenants WHERE email = ?", (email,)
            ).fetchone()
        return self._dict(row)

    def tenant_for_routing_email(self, email: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                """SELECT tenants.* FROM routing_identities
                   JOIN tenants ON tenants.id = routing_identities.tenant_id
                   WHERE routing_identities.email = ?""",
                (email,),
            ).fetchone()
            if row is None:
                # Operator-created and pre-verification tenants remain compatible.
                row = connection.execute(
                    "SELECT * FROM tenants WHERE email = ?", (email,)
                ).fetchone()
        return self._dict(row)

    def sender_authentication_profile(self, email: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM sender_authentication_profiles WHERE routing_email = ?",
                (email,),
            ).fetchone()
        return self._dict(row)

    def get_authentication_decision(
        self, external_message_id: str
    ) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                """SELECT * FROM inbound_authentication_decisions
                   WHERE external_message_id = ?""",
                (external_message_id,),
            ).fetchone()
        return self._dict(row)

    def record_authentication_decision(
        self, values: dict[str, Any]
    ) -> tuple[dict[str, Any], bool]:
        with self.connect() as connection:
            created = self._record_authentication_decision(connection, values)
            row = connection.execute(
                """SELECT * FROM inbound_authentication_decisions
                   WHERE external_message_id = ?""",
                (values["external_message_id"],),
            ).fetchone()
        return dict(row), created

    @staticmethod
    def _record_authentication_decision(
        connection: sqlite3.Connection, values: dict[str, Any]
    ) -> bool:
        existing = connection.execute(
            """SELECT * FROM inbound_authentication_decisions
               WHERE external_message_id = ?""",
            (values["external_message_id"],),
        ).fetchone()
        if existing is not None:
            if existing["normalized_from"] != values["normalized_from"]:
                raise ValueError(
                    "Authentication Message-ID is already assigned to another sender"
                )
            if (
                existing["decision"] == "onboarding_pending"
                and values["decision"]
                == "released_after_authenticated_verification"
            ):
                connection.execute(
                    """UPDATE inbound_authentication_decisions
                       SET decision = ?, reason = ?,
                           tenant_id = COALESCE(?, tenant_id),
                           raw_path = COALESCE(?, raw_path)
                       WHERE external_message_id = ?""",
                    (
                        values["decision"],
                        values["reason"],
                        values.get("tenant_id"),
                        values.get("raw_path"),
                        values["external_message_id"],
                    ),
                )
            return False
        connection.execute(
            """INSERT INTO inbound_authentication_decisions
            (external_message_id, normalized_from, tenant_id, decision, reason,
             evidence_source, trusted_authserv_id, dmarc_result,
             dmarc_from_domain, dkim_result, dkim_signing_domain, dkim_identity,
             spf_result, spf_domain, spf_identity, raw_path, created_at)
            VALUES (:external_message_id, :normalized_from, :tenant_id, :decision,
                    :reason, :evidence_source, :trusted_authserv_id,
                    :dmarc_result, :dmarc_from_domain, :dkim_result,
                    :dkim_signing_domain, :dkim_identity, :spf_result,
                    :spf_domain, :spf_identity, :raw_path, :created_at)""",
            values,
        )
        return True

    def suspend_sender_authentication_profile(self, email: str, reason: str) -> None:
        with self.connect() as connection:
            connection.execute(
                """UPDATE sender_authentication_profiles
                   SET status = 'review_required', review_reason = ?, updated_at = ?
                   WHERE routing_email = ? AND status = 'active'""",
                (reason, utcnow(), email),
            )

    def approve_sender_authentication_change(
        self, email: str, external_message_id: str
    ) -> dict[str, Any]:
        """Activate one reviewed, receiver-authenticated replacement profile.

        The quarantined message is never released; the client must send a new
        message after approval.  An authenticated operator surface can call this
        method in a future release without broadening the public HTTP API.
        """
        now = utcnow()
        with self.connect() as connection:
            current = connection.execute(
                """SELECT * FROM sender_authentication_profiles
                   WHERE routing_email = ?""",
                (email,),
            ).fetchone()
            candidate = connection.execute(
                """SELECT * FROM inbound_authentication_decisions
                   WHERE external_message_id = ? AND normalized_from = ?""",
                (external_message_id, email),
            ).fetchone()
            if candidate is None or candidate["reason"] not in {
                "profile_changed",
                "profile_missing",
            }:
                raise ValueError("Authentication decision is not a profile-change candidate")
            if current is None and candidate["reason"] != "profile_missing":
                raise ValueError("Sender authentication profile does not exist")
            if current is not None and current["status"] != "review_required":
                raise ValueError("Sender authentication profile is not awaiting review")
            sender_domain = email.rsplit("@", 1)[-1]
            signing_domain = candidate["dkim_signing_domain"]
            aligned_dkim = (
                candidate["dmarc_result"] == "pass"
                and candidate["dmarc_from_domain"] == sender_domain
                and candidate["dkim_result"] == "pass"
                and bool(signing_domain)
                and (
                    signing_domain == sender_domain
                    or signing_domain.endswith("." + sender_domain)
                )
            )
            exact_spf = (
                candidate["dmarc_result"] not in {"fail", "temperror", "permerror"}
                and candidate["spf_result"] == "pass"
                and candidate["spf_domain"] == sender_domain
                and candidate["spf_identity"] == email
            )
            if not candidate["trusted_authserv_id"] or not (aligned_dkim or exact_spf):
                raise ValueError("Profile-change candidate is not authenticated")
            if current is None:
                if not candidate["tenant_id"]:
                    raise ValueError("Profile candidate is not tenant-bound")
                routing = connection.execute(
                    "SELECT * FROM routing_identities WHERE email = ?", (email,)
                ).fetchone()
                if routing is not None and routing["tenant_id"] != candidate["tenant_id"]:
                    raise ValueError("Routing identity is assigned to another tenant")
                connection.execute(
                    """INSERT OR IGNORE INTO routing_identities
                       (email, tenant_id, verified_at) VALUES (?, ?, ?)""",
                    (email, candidate["tenant_id"], now),
                )
                connection.execute(
                    """INSERT INTO sender_authentication_profiles
                    (routing_email, tenant_id, normalized_from,
                     trusted_authserv_id, dmarc_result, dkim_signing_domain,
                     dkim_identity, spf_domain, spf_identity,
                     enrolled_from_message_id,
                     status, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)""",
                    (
                        email,
                        candidate["tenant_id"],
                        candidate["normalized_from"],
                        candidate["trusted_authserv_id"],
                        candidate["dmarc_result"] or "none",
                        candidate["dkim_signing_domain"] or "",
                        candidate["dkim_identity"],
                        candidate["spf_domain"],
                        candidate["spf_identity"],
                        candidate["external_message_id"],
                        now,
                        now,
                    ),
                )
            else:
                connection.execute(
                    """UPDATE sender_authentication_profiles
                       SET trusted_authserv_id = ?, dmarc_result = ?,
                           dkim_signing_domain = ?, dkim_identity = ?, spf_domain = ?,
                           spf_identity = ?,
                           enrolled_from_message_id = ?, status = 'active',
                           review_reason = NULL, updated_at = ?
                       WHERE routing_email = ?""",
                    (
                        candidate["trusted_authserv_id"],
                        candidate["dmarc_result"] or "none",
                        candidate["dkim_signing_domain"] or "",
                        candidate["dkim_identity"],
                        candidate["spf_domain"],
                        candidate["spf_identity"],
                        candidate["external_message_id"],
                        now,
                        email,
                    ),
                )
            row = connection.execute(
                """SELECT * FROM sender_authentication_profiles
                   WHERE routing_email = ?""",
                (email,),
            ).fetchone()
        return dict(row)

    def list_tenants(self) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute("SELECT * FROM tenants ORDER BY created_at").fetchall()
        return [dict(row) for row in rows]

    def set_tenant_status(self, tenant_id: str, status: str) -> None:
        with self.connect() as connection:
            connection.execute(
                "UPDATE tenants SET status = ? WHERE id = ?", (status, tenant_id)
            )

    def create_message(self, values: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        with self.connect() as connection:
            try:
                cursor = connection.execute(
                    """INSERT INTO messages
                    (tenant_id, external_message_id, sender, subject, body, raw_path,
                     attachments_json, created_at)
                    VALUES (:tenant_id, :external_message_id, :sender, :subject, :body,
                            :raw_path, :attachments_json, :created_at)""",
                    values,
                )
                message_id = cursor.lastrowid
                created = True
            except sqlite3.IntegrityError:
                row = connection.execute(
                    "SELECT * FROM messages WHERE external_message_id = ?",
                    (values["external_message_id"],),
                ).fetchone()
                return dict(row), False
            row = connection.execute(
                "SELECT * FROM messages WHERE id = ?", (message_id,)
            ).fetchone()
        return dict(row), created

    def accept_inbound(
        self,
        message_values: dict[str, Any],
        job_values: dict[str, Any],
        authentication_values: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any], bool]:
        """Atomically bind a new Message-ID to its one accounting job."""
        with self.connect() as connection:
            if authentication_values is not None:
                self._record_authentication_decision(connection, authentication_values)
            existing = connection.execute(
                "SELECT * FROM messages WHERE external_message_id = ?",
                (message_values["external_message_id"],),
            ).fetchone()
            if existing is not None:
                job = connection.execute(
                    "SELECT * FROM jobs WHERE message_id = ? ORDER BY created_at LIMIT 1",
                    (existing["id"],),
                ).fetchone()
                if job is None:
                    connection.execute(
                        """INSERT INTO jobs
                        (id, tenant_id, message_id, status, created_at)
                        VALUES (:id, :tenant_id, :message_id, :status, :created_at)""",
                        {**job_values, "message_id": existing["id"]},
                    )
                    job = connection.execute(
                        "SELECT * FROM jobs WHERE id = ?", (job_values["id"],)
                    ).fetchone()
                    return dict(existing), dict(job), True
                return dict(existing), dict(job), False

            cursor = connection.execute(
                """INSERT INTO messages
                (tenant_id, external_message_id, sender, subject, body, raw_path,
                 attachments_json, created_at)
                VALUES (:tenant_id, :external_message_id, :sender, :subject, :body,
                        :raw_path, :attachments_json, :created_at)""",
                message_values,
            )
            message = connection.execute(
                "SELECT * FROM messages WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
            connection.execute(
                """INSERT INTO jobs
                (id, tenant_id, message_id, status, created_at)
                VALUES (:id, :tenant_id, :message_id, :status, :created_at)""",
                {**job_values, "message_id": message["id"]},
            )
            job = connection.execute(
                "SELECT * FROM jobs WHERE id = ?", (job_values["id"],)
            ).fetchone()
        return dict(message), dict(job), True

    def message_by_external_id(self, external_message_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM messages WHERE external_message_id = ?",
                (external_message_id,),
            ).fetchone()
        return self._dict(row)

    def get_message(self, message_id: int) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM messages WHERE id = ?", (message_id,)
            ).fetchone()
        result = self._dict(row)
        if result:
            result["attachments"] = json.loads(result.pop("attachments_json"))
        return result

    def create_job(self, values: dict[str, Any]) -> dict[str, Any]:
        with self.connect() as connection:
            connection.execute(
                """INSERT INTO jobs
                (id, tenant_id, message_id, status, created_at)
                VALUES (:id, :tenant_id, :message_id, :status, :created_at)""",
                values,
            )
        return self.get_job(values["id"])

    def job_for_message(self, message_id: int) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM jobs WHERE message_id = ? ORDER BY created_at LIMIT 1",
                (message_id,),
            ).fetchone()
        return self._decode_job(self._dict(row))

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return self._decode_job(self._dict(row))

    @staticmethod
    def _decode_job(job: dict[str, Any] | None) -> dict[str, Any] | None:
        if job and job.get("result_json"):
            job["result"] = json.loads(job.pop("result_json"))
        elif job:
            job["result"] = None
            job.pop("result_json", None)
        return job

    def start_job(self, job_id: str) -> bool:
        with self.connect() as connection:
            cursor = connection.execute(
                """UPDATE jobs SET status = 'running', started_at = ?
                   WHERE id = ? AND status = 'queued'""",
                (utcnow(), job_id),
            )
        return cursor.rowcount == 1

    def finish_job(self, job_id: str, result: dict[str, Any]) -> None:
        with self.connect() as connection:
            connection.execute(
                """UPDATE jobs SET status = 'succeeded', result_json = ?, finished_at = ?
                   WHERE id = ?""",
                (json.dumps(result, sort_keys=True), utcnow(), job_id),
            )

    def fail_job(self, job_id: str, error: str) -> None:
        with self.connect() as connection:
            connection.execute(
                """UPDATE jobs SET status = 'failed', error = ?, finished_at = ?
                   WHERE id = ?""",
                (error[:4000], utcnow(), job_id),
            )

    def recoverable_jobs(self) -> list[str]:
        with self.connect() as connection:
            connection.execute(
                """UPDATE jobs SET status = 'queued', started_at = NULL
                   WHERE status = 'running'"""
            )
            rows = connection.execute(
                "SELECT id FROM jobs WHERE status = 'queued' ORDER BY created_at"
            ).fetchall()
        return [row["id"] for row in rows]

    def create_verification_bundle(
        self,
        inbound: dict[str, Any],
        challenge: dict[str, Any],
        outbound: dict[str, Any],
        authentication: dict[str, Any],
    ) -> tuple[dict[str, Any], bool]:
        """Atomically accept first-contact evidence, challenge state, and its reply."""
        with self.connect() as connection:
            existing = connection.execute(
                """SELECT * FROM onboarding_inbound_messages
                   WHERE external_message_id = ?""",
                (inbound["external_message_id"],),
            ).fetchone()
            if existing is not None:
                return dict(existing), False
            self._record_authentication_decision(connection, authentication)
            connection.execute(
                """INSERT INTO onboarding_inbound_messages
                (external_message_id, sender, raw_path, kind, challenge_id, received_at)
                VALUES (:external_message_id, :sender, :raw_path, :kind,
                        :challenge_id, :received_at)""",
                inbound,
            )
            connection.execute(
                """INSERT INTO verification_challenges
                (id, email, original_external_message_id, code_hash,
                 challenge_kind, status,
                 failed_attempts, max_attempts, resend_count, max_resends,
                 current_outbound_id, created_at, expires_at, last_sent_at)
                VALUES (:id, :email, :original_external_message_id, '',
                        'reply_thread', 'pending', 0, 0, 0, :max_resends,
                        :current_outbound_id, :created_at, :expires_at,
                        :last_sent_at)""",
                challenge,
            )
            connection.execute(
                """INSERT INTO verification_outbound_messages
                (id, challenge_id, recipient, external_message_id, raw_path,
                 delivery_status, created_at)
                VALUES (:id, :challenge_id, :recipient, :external_message_id,
                        :raw_path, 'pending', :created_at)""",
                outbound,
            )
            row = connection.execute(
                """SELECT * FROM onboarding_inbound_messages
                   WHERE external_message_id = ?""",
                (inbound["external_message_id"],),
            ).fetchone()
        return dict(row), True

    def record_onboarding_inbound(
        self,
        values: dict[str, Any],
        authentication: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], bool]:
        with self.connect() as connection:
            try:
                if authentication is not None:
                    self._record_authentication_decision(connection, authentication)
                connection.execute(
                    """INSERT INTO onboarding_inbound_messages
                    (external_message_id, sender, raw_path, kind, challenge_id,
                     received_at)
                    VALUES (:external_message_id, :sender, :raw_path, :kind,
                            :challenge_id, :received_at)""",
                    values,
                )
                created = True
            except sqlite3.IntegrityError:
                created = False
            row = connection.execute(
                """SELECT * FROM onboarding_inbound_messages
                   WHERE external_message_id = ?""",
                (values["external_message_id"],),
            ).fetchone()
        return dict(row), created

    def get_onboarding_inbound(
        self, external_message_id: str
    ) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                """SELECT * FROM onboarding_inbound_messages
                   WHERE external_message_id = ?""",
                (external_message_id,),
            ).fetchone()
        return self._dict(row)

    def latest_challenge_for_email(self, email: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                """SELECT * FROM verification_challenges
                   WHERE email = ? ORDER BY created_at DESC LIMIT 1""",
                (email,),
            ).fetchone()
        return self._dict(row)

    def get_challenge(self, challenge_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM verification_challenges WHERE id = ?",
                (challenge_id,),
            ).fetchone()
        return self._dict(row)

    def get_verification_outbound(self, outbound_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                """SELECT * FROM verification_outbound_messages WHERE id = ?""",
                (outbound_id,),
            ).fetchone()
        return self._dict(row)

    def challenge_for_outbound_message_ids(
        self, external_message_ids: tuple[str, ...]
    ) -> dict[str, Any] | None:
        if not external_message_ids:
            return None
        placeholders = ", ".join("?" for _ in external_message_ids)
        with self.connect() as connection:
            row = connection.execute(
                f"""SELECT challenge.* FROM verification_challenges AS challenge
                    JOIN verification_outbound_messages AS outbound
                      ON outbound.challenge_id = challenge.id
                    WHERE outbound.external_message_id IN ({placeholders})
                    ORDER BY outbound.created_at DESC LIMIT 1""",
                external_message_ids,
            ).fetchone()
        return self._dict(row)

    def mark_challenge_expired(
        self, challenge_id: str, external_message_id: str | None = None
    ) -> None:
        with self.connect() as connection:
            connection.execute(
                """UPDATE verification_challenges SET status = 'expired'
                   WHERE id = ? AND status = 'pending'""",
                (challenge_id,),
            )
            if external_message_id:
                connection.execute(
                    """UPDATE onboarding_inbound_messages SET handled_at = ?
                       WHERE external_message_id = ? AND handled_at IS NULL""",
                    (utcnow(), external_message_id),
                )

    def begin_verification(
        self, challenge_id: str, verification_external_message_id: str
    ) -> bool:
        with self.connect() as connection:
            cursor = connection.execute(
                """UPDATE verification_challenges
                   SET status = 'verifying', verification_external_message_id = ?
                   WHERE id = ? AND status = 'pending'
                     AND challenge_kind = 'reply_thread'""",
                (verification_external_message_id, challenge_id),
            )
            if cursor.rowcount == 1:
                connection.execute(
                    """UPDATE onboarding_inbound_messages SET handled_at = ?
                       WHERE external_message_id = ? AND handled_at IS NULL""",
                    (utcnow(), verification_external_message_id),
                )
        return cursor.rowcount == 1

    def complete_verification(
        self, challenge_id: str, email: str, tenant_id: str
    ) -> None:
        now = utcnow()
        with self.connect() as connection:
            existing = connection.execute(
                "SELECT * FROM routing_identities WHERE email = ?", (email,)
            ).fetchone()
            if existing is not None and existing["tenant_id"] != tenant_id:
                raise ValueError("Routing identity is already assigned")
            connection.execute(
                """INSERT OR IGNORE INTO routing_identities
                (email, tenant_id, verified_at) VALUES (?, ?, ?)""",
                (email, tenant_id, now),
            )
            challenge = connection.execute(
                "SELECT * FROM verification_challenges WHERE id = ?",
                (challenge_id,),
            ).fetchone()
            if challenge is None or not challenge["verification_external_message_id"]:
                raise ValueError("Verification has no authenticated reply evidence")
            authentication = connection.execute(
                """SELECT * FROM inbound_authentication_decisions
                   WHERE external_message_id = ?""",
                (challenge["verification_external_message_id"],),
            ).fetchone()
            if authentication is None or authentication["decision"] != "enrollment_pass":
                raise ValueError("Verification reply did not pass sender authentication")
            profile_values = (
                email,
                tenant_id,
                authentication["normalized_from"],
                authentication["trusted_authserv_id"],
                authentication["dmarc_result"] or "none",
                authentication["dkim_signing_domain"] or "",
                authentication["dkim_identity"],
                authentication["spf_domain"],
                authentication["spf_identity"],
                authentication["external_message_id"],
                now,
                now,
            )
            connection.execute(
                """INSERT OR IGNORE INTO sender_authentication_profiles
                (routing_email, tenant_id, normalized_from, trusted_authserv_id,
                 dmarc_result, dkim_signing_domain, dkim_identity, spf_domain,
                 spf_identity,
                 enrolled_from_message_id, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)""",
                profile_values,
            )
            profile = connection.execute(
                """SELECT * FROM sender_authentication_profiles
                   WHERE routing_email = ?""",
                (email,),
            ).fetchone()
            expected = {
                "tenant_id": tenant_id,
                "normalized_from": authentication["normalized_from"],
                "trusted_authserv_id": authentication["trusted_authserv_id"],
                "dmarc_result": authentication["dmarc_result"] or "none",
                "dkim_signing_domain": authentication["dkim_signing_domain"] or "",
                "dkim_identity": authentication["dkim_identity"],
                "spf_identity": authentication["spf_identity"],
                "enrolled_from_message_id": authentication["external_message_id"],
            }
            if profile is None or any(profile[key] != value for key, value in expected.items()):
                raise ValueError("Sender authentication profile conflicts with existing state")
            connection.execute(
                """UPDATE verification_challenges
                   SET status = 'verified', verified_at = ?
                   WHERE id = ? AND status IN ('verifying', 'verified')""",
                (now, challenge_id),
            )

    def establish_authenticated_sender_profile(
        self,
        email: str,
        tenant_id: str,
        authentication: dict[str, Any],
    ) -> dict[str, Any]:
        """Bind a first-contact sender whose receiver evidence already passed."""
        if authentication.get("decision") != "enrollment_pass":
            raise ValueError("First-contact sender authentication did not pass")
        now = utcnow()
        profile_values = (
            email,
            tenant_id,
            authentication["normalized_from"],
            authentication["trusted_authserv_id"],
            authentication["dmarc_result"] or "none",
            authentication["dkim_signing_domain"] or "",
            authentication["dkim_identity"],
            authentication["spf_domain"],
            authentication["spf_identity"],
            authentication["external_message_id"],
            now,
            now,
        )
        with self.connect() as connection:
            existing = connection.execute(
                "SELECT * FROM routing_identities WHERE email = ?", (email,)
            ).fetchone()
            if existing is not None and existing["tenant_id"] != tenant_id:
                raise ValueError("Routing identity is already assigned")
            connection.execute(
                """INSERT OR IGNORE INTO routing_identities
                   (email, tenant_id, verified_at) VALUES (?, ?, ?)""",
                (email, tenant_id, now),
            )
            connection.execute(
                """INSERT OR IGNORE INTO sender_authentication_profiles
                (routing_email, tenant_id, normalized_from, trusted_authserv_id,
                 dmarc_result, dkim_signing_domain, dkim_identity, spf_domain,
                 spf_identity, enrolled_from_message_id, status, created_at,
                 updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)""",
                profile_values,
            )
            profile = connection.execute(
                """SELECT * FROM sender_authentication_profiles
                   WHERE routing_email = ?""",
                (email,),
            ).fetchone()
            expected = {
                "tenant_id": tenant_id,
                "normalized_from": authentication["normalized_from"],
                "trusted_authserv_id": authentication["trusted_authserv_id"],
                "dmarc_result": authentication["dmarc_result"] or "none",
                "dkim_signing_domain": authentication["dkim_signing_domain"] or "",
                "dkim_identity": authentication["dkim_identity"],
                "spf_domain": authentication["spf_domain"],
                "spf_identity": authentication["spf_identity"],
                "enrolled_from_message_id": authentication["external_message_id"],
            }
            if profile is None or any(
                profile[key] != value for key, value in expected.items()
            ):
                raise ValueError("Sender authentication profile conflicts with existing state")
        return dict(profile)

    def establish_synthetic_sender_profile(
        self,
        email: str,
        tenant_id: str,
        authentication: dict[str, Any],
    ) -> None:
        """Test/development compatibility for operator-created mock tenants only."""
        now = utcnow()
        with self.connect() as connection:
            connection.execute(
                """INSERT OR IGNORE INTO routing_identities
                   (email, tenant_id, verified_at) VALUES (?, ?, ?)""",
                (email, tenant_id, now),
            )
            connection.execute(
                """INSERT OR IGNORE INTO sender_authentication_profiles
                (routing_email, tenant_id, normalized_from, trusted_authserv_id,
                 dmarc_result, dkim_signing_domain, dkim_identity, spf_domain,
                 spf_identity, enrolled_from_message_id, status, created_at,
                 updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)""",
                (
                    email,
                    tenant_id,
                    authentication["normalized_from"],
                    authentication["trusted_authserv_id"],
                    authentication["dmarc_result"],
                    authentication["dkim_signing_domain"],
                    authentication["dkim_identity"],
                    authentication["spf_domain"],
                    authentication["spf_identity"],
                    authentication["external_message_id"],
                    now,
                    now,
                ),
            )

    def mark_onboarding_released(self, external_message_id: str) -> None:
        with self.connect() as connection:
            connection.execute(
                """UPDATE onboarding_inbound_messages SET released_at = ?
                   WHERE external_message_id = ? AND released_at IS NULL""",
                (utcnow(), external_message_id),
            )

    def mark_onboarding_handled(self, external_message_id: str) -> None:
        with self.connect() as connection:
            connection.execute(
                """UPDATE onboarding_inbound_messages SET handled_at = ?
                   WHERE external_message_id = ? AND handled_at IS NULL""",
                (utcnow(), external_message_id),
            )

    def recoverable_verifications(self) -> list[str]:
        with self.connect() as connection:
            rows = connection.execute(
                """SELECT challenge.id FROM verification_challenges AS challenge
                   JOIN onboarding_inbound_messages AS inbound
                     ON inbound.external_message_id =
                        challenge.original_external_message_id
                   WHERE challenge.status = 'verifying'
                      OR (challenge.status = 'verified'
                          AND inbound.released_at IS NULL)
                   ORDER BY challenge.created_at"""
            ).fetchall()
        return [row["id"] for row in rows]

    def rotate_challenge(
        self, challenge_id: str, values: dict[str, Any], outbound: dict[str, Any]
    ) -> bool:
        with self.connect() as connection:
            current = connection.execute(
                "SELECT * FROM verification_challenges WHERE id = ?",
                (challenge_id,),
            ).fetchone()
            if current is None:
                return False
            current_outbound = connection.execute(
                """SELECT delivery_status FROM verification_outbound_messages
                   WHERE id = ?""",
                (current["current_outbound_id"],),
            ).fetchone()
            if current_outbound and current_outbound["delivery_status"] == "sending":
                return False
            cursor = connection.execute(
                """UPDATE verification_challenges
                   SET code_hash = '', challenge_kind = 'reply_thread',
                       status = 'pending',
                       failed_attempts = 0, resend_count = resend_count + 1,
                       current_outbound_id = :current_outbound_id,
                       expires_at = :expires_at, last_sent_at = :last_sent_at
                   WHERE id = :id AND resend_count < max_resends
                     AND (status IN ('expired', 'locked')
                          OR challenge_kind = 'legacy_code')""",
                {**values, "id": challenge_id},
            )
            if cursor.rowcount != 1:
                return False
            connection.execute(
                """UPDATE verification_outbound_messages
                   SET delivery_status = 'superseded'
                   WHERE id = ? AND delivery_status IN ('pending', 'sending')""",
                (current["current_outbound_id"],),
            )
            connection.execute(
                """INSERT INTO verification_outbound_messages
                (id, challenge_id, recipient, external_message_id, raw_path,
                 delivery_status, created_at)
                VALUES (:id, :challenge_id, :recipient, :external_message_id,
                        :raw_path, 'pending', :created_at)""",
                outbound,
            )
        return True

    def request_challenge_resend(self, challenge_id: str, sent_at: str) -> bool:
        with self.connect() as connection:
            challenge = connection.execute(
                "SELECT * FROM verification_challenges WHERE id = ?",
                (challenge_id,),
            ).fetchone()
            if challenge is None or challenge["status"] != "pending":
                return False
            if challenge["resend_count"] >= challenge["max_resends"]:
                return False
            cursor = connection.execute(
                """UPDATE verification_outbound_messages
                   SET delivery_status = 'pending', delivered_at = NULL
                   WHERE id = ? AND delivery_status = 'sent'""",
                (challenge["current_outbound_id"],),
            )
            if cursor.rowcount != 1:
                return False
            connection.execute(
                """UPDATE verification_challenges
                   SET resend_count = resend_count + 1, last_sent_at = ?
                   WHERE id = ?""",
                (sent_at, challenge_id),
            )
        return True

    def recover_verification_outbound_deliveries(self) -> None:
        with self.connect() as connection:
            connection.execute(
                """UPDATE verification_outbound_messages
                   SET delivery_status = 'pending'
                   WHERE delivery_status = 'sending'"""
            )

    def claim_verification_outbound(self) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                """SELECT * FROM verification_outbound_messages
                   WHERE delivery_status = 'pending'
                   ORDER BY created_at LIMIT 1"""
            ).fetchone()
            if row is None:
                return None
            cursor = connection.execute(
                """UPDATE verification_outbound_messages
                   SET delivery_status = 'sending',
                       delivery_attempts = delivery_attempts + 1,
                       last_delivery_error = NULL
                   WHERE id = ? AND delivery_status = 'pending'""",
                (row["id"],),
            )
            if cursor.rowcount != 1:
                return None
            claimed = connection.execute(
                """SELECT * FROM verification_outbound_messages WHERE id = ?""",
                (row["id"],),
            ).fetchone()
        return dict(claimed)

    def mark_verification_outbound_sent(self, outbound_id: str) -> None:
        with self.connect() as connection:
            connection.execute(
                """UPDATE verification_outbound_messages
                   SET delivery_status = 'sent', delivered_at = ?,
                       last_delivery_error = NULL
                   WHERE id = ? AND delivery_status = 'sending'""",
                (utcnow(), outbound_id),
            )

    def retry_verification_outbound(self, outbound_id: str, error: str) -> None:
        with self.connect() as connection:
            connection.execute(
                """UPDATE verification_outbound_messages
                   SET delivery_status = 'pending', last_delivery_error = ?
                   WHERE id = ? AND delivery_status = 'sending'""",
                (error[:1000], outbound_id),
            )

    def list_verification_outbound(self) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                """SELECT * FROM verification_outbound_messages
                   ORDER BY created_at"""
            ).fetchall()
        return [dict(row) for row in rows]

    def ensure_vault_subject(
        self, subject_id: str, tenant_id: str, created_at: str
    ) -> dict[str, Any]:
        with self.connect() as connection:
            connection.execute(
                """INSERT OR IGNORE INTO vault_subjects
                   (id, tenant_id, status, created_at)
                   VALUES (?, ?, 'active', ?)""",
                (subject_id, tenant_id, created_at),
            )
            row = connection.execute(
                "SELECT * FROM vault_subjects WHERE tenant_id = ?", (tenant_id,)
            ).fetchone()
        return dict(row)

    def get_vault_subject_by_tenant(self, tenant_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM vault_subjects WHERE tenant_id = ?", (tenant_id,)
            ).fetchone()
        return self._dict(row)

    def verified_routing_email_for_tenant(self, tenant_id: str) -> str | None:
        with self.connect() as connection:
            row = connection.execute(
                """SELECT email FROM routing_identities WHERE tenant_id = ?
                   ORDER BY verified_at LIMIT 1""",
                (tenant_id,),
            ).fetchone()
        return row["email"] if row else None

    def latest_job_for_tenant(self, tenant_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                """SELECT * FROM jobs WHERE tenant_id = ?
                   ORDER BY created_at DESC LIMIT 1""",
                (tenant_id,),
            ).fetchone()
        return self._decode_job(self._dict(row))

    def has_vault_magic_link(self, tenant_id: str) -> bool:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT 1 FROM vault_magic_links WHERE tenant_id = ? LIMIT 1",
                (tenant_id,),
            ).fetchone()
        return row is not None

    def latest_vault_magic_link_for_email(
        self, routing_email: str
    ) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                """SELECT * FROM vault_magic_links WHERE routing_email = ?
                   ORDER BY issued_at DESC LIMIT 1""",
                (routing_email,),
            ).fetchone()
        return self._dict(row)

    def create_vault_link_bundle(
        self, link: dict[str, Any], outbound: dict[str, Any]
    ) -> None:
        with self.connect() as connection:
            self._insert_vault_link(connection, link)
            connection.execute(
                """INSERT INTO vault_outbound_messages
                   (id, link_id, tenant_id, recipient, external_message_id,
                    raw_path, delivery_status, created_at)
                   VALUES (:id, :link_id, :tenant_id, :recipient,
                           :external_message_id, :raw_path, 'pending', :created_at)""",
                outbound,
            )

    @staticmethod
    def _insert_vault_link(
        connection: sqlite3.Connection, link: dict[str, Any]
    ) -> None:
        previous = connection.execute(
            """SELECT outbound_id FROM vault_magic_links
               WHERE routing_email = ? AND status = 'active'""",
            (link["routing_email"],),
        ).fetchall()
        connection.execute(
            """UPDATE vault_magic_links SET status = 'superseded', revoked_at = ?
               WHERE routing_email = ? AND status = 'active'""",
            (link["issued_at"], link["routing_email"]),
        )
        for row in previous:
            connection.execute(
                """UPDATE vault_outbound_messages
                   SET delivery_status = 'superseded'
                   WHERE id = ? AND delivery_status = 'pending'""",
                (row["outbound_id"],),
            )
        connection.execute(
            """INSERT INTO vault_magic_links
               (id, subject_id, tenant_id, routing_email, token_hash, status,
                outbound_id, issued_at, expires_at)
               VALUES (:id, :subject_id, :tenant_id, :routing_email,
                       :token_hash, 'active', :outbound_id, :issued_at,
                       :expires_at)""",
            link,
        )

    def get_vault_magic_link_by_hash(
        self, token_hash: str
    ) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM vault_magic_links WHERE token_hash = ?", (token_hash,)
            ).fetchone()
        return self._dict(row)

    def create_vault_access_grant(self, values: dict[str, Any]) -> None:
        with self.connect() as connection:
            connection.execute(
                "DELETE FROM vault_access_grants WHERE expires_at <= ?",
                (values["created_at"],),
            )
            connection.execute(
                "DELETE FROM vault_access_grants WHERE link_id = ? AND purpose = ?",
                (values["link_id"], values["purpose"]),
            )
            connection.execute(
                """INSERT INTO vault_access_grants
                   (id, link_id, grant_hash, purpose, status, created_at, expires_at)
                   VALUES (:id, :link_id, :grant_hash, :purpose, 'active',
                           :created_at, :expires_at)""",
                values,
            )

    def get_active_vault_grant(
        self, grant_hash: str, purpose: str, now: str
    ) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                """SELECT grant.*, link.subject_id, link.tenant_id,
                          link.routing_email, link.status AS link_status,
                          link.expires_at AS link_expires_at
                   FROM vault_access_grants AS grant
                   LEFT JOIN vault_magic_links AS link ON link.id = grant.link_id
                   WHERE grant.grant_hash = ? AND grant.purpose = ?
                     AND grant.status = 'active' AND grant.expires_at > ?""",
                (grant_hash, purpose, now),
            ).fetchone()
        return self._dict(row)

    def exchange_vault_grant(
        self, grant_hash: str, now: str, session: dict[str, Any]
    ) -> bool:
        with self.connect() as connection:
            grant = connection.execute(
                """SELECT grant.*, link.status AS link_status,
                          link.expires_at AS link_expires_at
                   FROM vault_access_grants AS grant
                   JOIN vault_magic_links AS link ON link.id = grant.link_id
                   WHERE grant.grant_hash = ? AND grant.purpose = 'redeem'
                     AND grant.status = 'active' AND grant.expires_at > ?""",
                (grant_hash, now),
            ).fetchone()
            if (
                grant is None
                or grant["link_status"] != "active"
                or grant["link_expires_at"] <= now
            ):
                return False
            link_cursor = connection.execute(
                """UPDATE vault_magic_links SET status = 'used', used_at = ?
                   WHERE id = ? AND status = 'active' AND expires_at > ?""",
                (now, grant["link_id"], now),
            )
            grant_cursor = connection.execute(
                """UPDATE vault_access_grants SET status = 'used', used_at = ?
                   WHERE id = ? AND status = 'active'""",
                (now, grant["id"]),
            )
            if link_cursor.rowcount != 1 or grant_cursor.rowcount != 1:
                return False
            connection.execute(
                """INSERT INTO vault_sessions
                   (id, subject_id, tenant_id, routing_email, link_id,
                    session_hash, status, created_at, expires_at, last_seen_at)
                   VALUES (:id, :subject_id, :tenant_id, :routing_email, :link_id,
                           :session_hash, 'active', :created_at, :expires_at,
                           :last_seen_at)""",
                session,
            )
        return True

    def mark_vault_grant_used(self, grant_id: str, now: str) -> bool:
        with self.connect() as connection:
            cursor = connection.execute(
                """UPDATE vault_access_grants SET status = 'used', used_at = ?
                   WHERE id = ? AND status = 'active'""",
                (now, grant_id),
            )
        return cursor.rowcount == 1

    def validate_vault_session(
        self, session_hash: str, now: str
    ) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                """SELECT session.*, subject.status AS subject_status
                   FROM vault_sessions AS session
                   JOIN vault_subjects AS subject ON subject.id = session.subject_id
                   WHERE session.session_hash = ? AND session.status = 'active'
                     AND session.expires_at > ?""",
                (session_hash, now),
            ).fetchone()
            if row is None or row["subject_status"] != "active":
                return None
            connection.execute(
                "UPDATE vault_sessions SET last_seen_at = ? WHERE id = ?",
                (now, row["id"]),
            )
        return dict(row)

    def revoke_vault_session(self, session_hash: str, now: str) -> None:
        with self.connect() as connection:
            connection.execute(
                """UPDATE vault_sessions SET status = 'revoked', revoked_at = ?
                   WHERE session_hash = ? AND status = 'active'""",
                (now, session_hash),
            )

    def recover_vault_outbound_deliveries(self) -> None:
        with self.connect() as connection:
            connection.execute(
                """UPDATE vault_outbound_messages SET delivery_status = 'pending'
                   WHERE delivery_status = 'sending'"""
            )

    def claim_vault_outbound(self) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                """SELECT * FROM vault_outbound_messages
                   WHERE delivery_status = 'pending' ORDER BY created_at LIMIT 1"""
            ).fetchone()
            if row is None:
                return None
            cursor = connection.execute(
                """UPDATE vault_outbound_messages
                   SET delivery_status = 'sending',
                       delivery_attempts = delivery_attempts + 1,
                       last_delivery_error = NULL
                   WHERE id = ? AND delivery_status = 'pending'""",
                (row["id"],),
            )
            if cursor.rowcount != 1:
                return None
            claimed = connection.execute(
                "SELECT * FROM vault_outbound_messages WHERE id = ?", (row["id"],)
            ).fetchone()
        return dict(claimed)

    def mark_vault_outbound_sent(self, outbound_id: str) -> None:
        with self.connect() as connection:
            connection.execute(
                """UPDATE vault_outbound_messages
                   SET delivery_status = 'sent', delivered_at = ?,
                       last_delivery_error = NULL
                   WHERE id = ? AND delivery_status = 'sending'""",
                (utcnow(), outbound_id),
            )

    def retry_vault_outbound(self, outbound_id: str, error: str) -> None:
        with self.connect() as connection:
            connection.execute(
                """UPDATE vault_outbound_messages
                   SET delivery_status = 'pending', last_delivery_error = ?
                   WHERE id = ? AND delivery_status = 'sending'""",
                (error[:1000], outbound_id),
            )

    def list_vault_outbound(self) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM vault_outbound_messages ORDER BY created_at"
            ).fetchall()
        return [dict(row) for row in rows]

    def create_outbound(
        self,
        values: dict[str, Any],
        vault_link: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], bool]:
        with self.connect() as connection:
            try:
                connection.execute(
                    """INSERT INTO outbound_messages
                    (id, tenant_id, job_id, external_message_id, recipient, subject,
                     body, raw_path, delivery_status, created_at)
                    VALUES (:id, :tenant_id, :job_id, :external_message_id,
                            :recipient, :subject, :body, :raw_path, 'pending',
                            :created_at)""",
                    values,
                )
            except sqlite3.IntegrityError:
                created = False
            else:
                if vault_link is not None:
                    self._insert_vault_link(connection, vault_link)
                created = True
            row = connection.execute(
                "SELECT * FROM outbound_messages WHERE id = ?", (values["id"],)
            ).fetchone()
            if row is None:
                raise ValueError("Outbound Message-ID is already assigned")
        return dict(row), created

    def recover_outbound_deliveries(self) -> None:
        with self.connect() as connection:
            connection.execute(
                """UPDATE outbound_messages SET delivery_status = 'pending'
                   WHERE delivery_status = 'sending'"""
            )

    def get_outbound(self, outbound_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM outbound_messages WHERE id = ?", (outbound_id,)
            ).fetchone()
        return self._dict(row)

    def claim_outbound(self) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                """SELECT outbound_messages.* FROM outbound_messages
                   JOIN jobs ON jobs.id = outbound_messages.job_id
                   WHERE outbound_messages.delivery_status = 'pending'
                     AND jobs.status = 'succeeded'
                   ORDER BY outbound_messages.created_at LIMIT 1"""
            ).fetchone()
            if row is None:
                return None
            cursor = connection.execute(
                """UPDATE outbound_messages
                   SET delivery_status = 'sending', delivery_attempts = delivery_attempts + 1,
                       last_delivery_error = NULL
                   WHERE id = ? AND delivery_status = 'pending'""",
                (row["id"],),
            )
            if cursor.rowcount != 1:
                return None
            claimed = connection.execute(
                "SELECT * FROM outbound_messages WHERE id = ?", (row["id"],)
            ).fetchone()
        return dict(claimed)

    def mark_outbound_sent(self, outbound_id: str) -> None:
        with self.connect() as connection:
            connection.execute(
                """UPDATE outbound_messages
                   SET delivery_status = 'sent', delivered_at = ?,
                       last_delivery_error = NULL
                   WHERE id = ? AND delivery_status = 'sending'""",
                (utcnow(), outbound_id),
            )

    def retry_outbound(self, outbound_id: str, error: str) -> None:
        with self.connect() as connection:
            connection.execute(
                """UPDATE outbound_messages
                   SET delivery_status = 'pending', last_delivery_error = ?
                   WHERE id = ? AND delivery_status = 'sending'""",
                (error[:1000], outbound_id),
            )

    def list_outbound(self, tenant_id: str) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM outbound_messages WHERE tenant_id = ? ORDER BY created_at",
                (tenant_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def audit(self, event_type: str, details: dict[str, Any], tenant_id: str | None = None) -> None:
        with self.connect() as connection:
            connection.execute(
                """INSERT INTO audit_events
                (tenant_id, event_type, details_json, created_at) VALUES (?, ?, ?, ?)""",
                (tenant_id, event_type, json.dumps(details, sort_keys=True), utcnow()),
            )
