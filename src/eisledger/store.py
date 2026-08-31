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
    recipient TEXT NOT NULL,
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    raw_path TEXT NOT NULL,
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
"""


class Store:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.executescript(SCHEMA)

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

    def create_outbound(self, values: dict[str, Any]) -> None:
        with self.connect() as connection:
            connection.execute(
                """INSERT INTO outbound_messages
                (id, tenant_id, job_id, recipient, subject, body, raw_path, created_at)
                VALUES (:id, :tenant_id, :job_id, :recipient, :subject, :body,
                        :raw_path, :created_at)""",
                values,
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
