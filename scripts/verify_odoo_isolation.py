#!/usr/bin/env python3
from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
from pathlib import Path

from eisledger.odoo import (
    OdooAuthenticationError,
    OdooClient,
    OdooCredentials,
    OdooProvisioningError,
)


def authentication_succeeds(credentials: OdooCredentials) -> bool:
    try:
        return bool(OdooClient(credentials).authenticate())
    except (OdooAuthenticationError, OdooProvisioningError):
        return False


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Verify two synthetic Odoo tenants cannot cross authentication boundaries"
    )
    parser.add_argument("secret_a", type=Path)
    parser.add_argument("secret_b", type=Path)
    parser.add_argument("--url", required=True)
    parser.add_argument("--protected-db-file", type=Path, required=True)
    args = parser.parse_args()

    a = dataclasses.replace(OdooCredentials.from_file(args.secret_a), url=args.url)
    b = dataclasses.replace(OdooCredentials.from_file(args.secret_b), url=args.url)
    if a.database == b.database or a.username == b.username or a.password == b.password:
        raise SystemExit("tenant database and credentials must be distinct")

    context_a = OdooClient(a).company_context()
    context_b = OdooClient(b).company_context()
    checks = {
        "tenant_a_own_access": context_a["visible_company_count"] == 1,
        "tenant_b_own_access": context_b["visible_company_count"] == 1,
        "tenant_a_denied_tenant_b": not authentication_succeeds(
            dataclasses.replace(a, database=b.database)
        ),
        "tenant_b_denied_tenant_a": not authentication_succeeds(
            dataclasses.replace(b, database=a.database)
        ),
    }

    protected = [
        name.strip()
        for name in args.protected_db_file.read_text(encoding="utf-8").splitlines()
        if name.strip()
    ]
    checks["tenant_a_denied_all_protected"] = all(
        not authentication_succeeds(dataclasses.replace(a, database=database))
        for database in protected
    )
    checks["tenant_b_denied_all_protected"] = all(
        not authentication_succeeds(dataclasses.replace(b, database=database))
        for database in protected
    )
    if not all(checks.values()):
        raise SystemExit(json.dumps({"status": "failed", "checks": checks}, indent=2))

    protected_hash = hashlib.sha256(
        ("\n".join(protected) + "\n").encode("utf-8")
    ).hexdigest()
    print(
        json.dumps(
            {
                "status": "passed",
                "checks": checks,
                "tenant_databases": [a.database, b.database],
                "companies": [context_a["company"], context_b["company"]],
                "protected_database_count": len(protected),
                "protected_database_names_sha256": protected_hash,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
