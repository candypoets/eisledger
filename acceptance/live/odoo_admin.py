#!/usr/bin/env python3
"""Narrow live-acceptance Odoo inventory, evidence, and proved cleanup helper."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

import psycopg2
from psycopg2 import sql


DATABASE = re.compile(r"^acct_tnt_[a-f0-9]{20}$")
COUNT_TABLES = ("res_partner", "account_move", "account_move_line", "ir_attachment")


def server_connection(database: str | None = None):
    return psycopg2.connect(
        host=os.environ["ODOO_DB_HOST"],
        port=int(os.environ.get("ODOO_DB_PORT", "5432")),
        user=os.environ["ODOO_DB_USER"],
        password=os.environ["ODOO_DB_PASSWORD"],
        dbname=database or os.environ.get("POSTGRES_DB") or "postgres",
    )


def inventory() -> list[str]:
    connection = server_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT datname FROM pg_database ORDER BY datname")
            return [str(row[0]) for row in cursor.fetchall()]
    finally:
        connection.close()


def database_counts(database: str) -> dict[str, int | str | None]:
    connection = server_connection(database)
    try:
        counts: dict[str, int | str | None] = {}
        with connection.cursor() as cursor:
            for table in COUNT_TABLES:
                cursor.execute("SELECT to_regclass(%s)", (f"public.{table}",))
                if cursor.fetchone()[0] is None:
                    counts[f"{table}.count"] = None
                    counts[f"{table}.latest_write"] = None
                    continue
                cursor.execute(sql.SQL("SELECT COUNT(*) FROM {}").format(sql.Identifier(table)))
                counts[f"{table}.count"] = int(cursor.fetchone()[0])
                cursor.execute(
                    "SELECT 1 FROM information_schema.columns "
                    "WHERE table_schema = 'public' AND table_name = %s "
                    "AND column_name = 'write_date'",
                    (table,),
                )
                if cursor.fetchone() is None:
                    counts[f"{table}.latest_write"] = None
                else:
                    cursor.execute(
                        sql.SQL("SELECT MAX(write_date) FROM {}").format(
                            sql.Identifier(table)
                        )
                    )
                    value = cursor.fetchone()[0]
                    counts[f"{table}.latest_write"] = str(value) if value else None
        return counts
    finally:
        connection.close()


def fingerprint(databases: list[str]) -> dict[str, dict[str, int | str | None]]:
    result: dict[str, dict[str, int | str | None]] = {}
    for database in databases:
        try:
            result[database] = database_counts(database)
        except psycopg2.Error as exc:
            # template0 and other deliberately non-connectable databases still
            # belong in the protected inventory. Keep only a stable SQLSTATE;
            # server errors can echo connection details and are not evidence.
            result[database] = {"connection": f"unavailable:{exc.pgcode or 'unknown'}"}
    return result


def relevant_records(database: str, document_number: str) -> list[dict]:
    if not DATABASE.fullmatch(database):
        raise SystemExit("database is outside the acceptance tenant namespace")
    connection = server_connection(database)
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """SELECT move.name AS move_name, move.ref,
                          move.invoice_date, move.invoice_date_due,
                          move.amount_untaxed, move.amount_tax, move.amount_total,
                          currency.name AS currency, partner.name AS counterparty,
                          move.state
                   FROM account_move AS move
                   LEFT JOIN res_currency AS currency ON currency.id = move.currency_id
                   LEFT JOIN res_partner AS partner ON partner.id = move.partner_id
                   WHERE move.name = %s OR move.ref = %s
                   ORDER BY move.id""",
                (document_number, document_number),
            )
            columns = [item.name for item in cursor.description]
            return [
                {key: str(value) if value is not None else None for key, value in zip(columns, row)}
                for row in cursor.fetchall()
            ]
    finally:
        connection.close()


def protected_hash(databases: list[str]) -> str:
    encoded = json.dumps(sorted(databases), separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def drop_proved(proof_path: Path) -> dict:
    proof = json.loads(proof_path.read_text(encoding="utf-8"))
    candidate = str(proof.get("candidate") or "")
    protected = [str(item) for item in proof.get("protected", [])]
    if not DATABASE.fullmatch(candidate):
        raise SystemExit("cleanup candidate is outside the tenant namespace")
    if candidate in protected:
        raise SystemExit("cleanup candidate belongs to the protected pre-run set")
    if proof.get("protected_sha256") != protected_hash(protected):
        raise SystemExit("protected inventory proof does not match")
    current = inventory()
    if not set(protected).issubset(current):
        raise SystemExit("a protected pre-run database is missing; cleanup refused")
    candidates = set(current) - set(protected)
    if candidates != {candidate}:
        raise SystemExit("current inventory does not contain exactly one proved candidate")

    connection = server_connection()
    connection.autocommit = True
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = %s AND pid <> pg_backend_pid()",
                (candidate,),
            )
            cursor.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(candidate)))
    finally:
        connection.close()

    filestore_root = Path("/var/lib/odoo/filestore").resolve()
    filestore = (filestore_root / candidate).resolve()
    if filestore.parent != filestore_root:
        raise SystemExit("filestore cleanup target escaped its root")
    if filestore.exists():
        shutil.rmtree(filestore)
    return {"dropped": candidate, "inventory": inventory()}


def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "inventory":
        result = {"databases": inventory()}
    elif mode == "fingerprint":
        result = {"fingerprint": fingerprint(json.loads(sys.argv[2]))}
    elif mode == "counts":
        result = {"counts": database_counts(sys.argv[2])}
    elif mode == "records":
        result = {"records": relevant_records(sys.argv[2], sys.argv[3])}
    elif mode == "drop-proved":
        result = drop_proved(Path(sys.argv[2]))
    else:
        raise SystemExit("mode must be inventory, fingerprint, counts, records, or drop-proved")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
