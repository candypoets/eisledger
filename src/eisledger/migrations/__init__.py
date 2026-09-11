"""Ordered, transactional SQLite migrations for fresh and existing control databases."""
from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path


def statements(script: str):
    pending = ""
    for line in script.splitlines(keepends=True):
        pending += line
        if sqlite3.complete_statement(pending):
            yield pending
            pending = ""
    if pending.strip():
        raise ValueError("Incomplete migration SQL")


def migrate(connection: sqlite3.Connection, directory: Path | None = None) -> None:
    directory = directory or Path(__file__).parent
    files = sorted(directory.glob("[0-9][0-9][0-9]_*.sql"))
    # Lock before inspecting versions: concurrent application starts cannot race.
    connection.execute("BEGIN IMMEDIATE")
    try:
        connection.execute("""CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY, name TEXT NOT NULL, sha256 TEXT NOT NULL,
            applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        )""")
        applied = {row[0]: (row[1], row[2]) for row in connection.execute(
            "SELECT version,name,sha256 FROM schema_migrations"
        )}
        known = {int(path.name.split("_")[0]) for path in files}
        if set(applied) - known:
            raise ValueError("Database schema is newer than this application")
        for path in files:
            version = int(path.name.split("_")[0])
            content = path.read_bytes()
            digest = hashlib.sha256(content).hexdigest()
            if version in applied:
                if applied[version] != (path.name, digest):
                    raise ValueError(f"Applied migration changed: {path.name}")
                continue
            for statement in statements(content.decode()):
                connection.execute(statement)
            connection.execute(
                "INSERT INTO schema_migrations(version,name,sha256) VALUES (?,?,?)",
                (version, path.name, digest),
            )
        violations = connection.execute("PRAGMA foreign_key_check").fetchall()
        if violations:
            raise ValueError("Database migration found invalid foreign key references")
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
