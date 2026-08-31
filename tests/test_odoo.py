from __future__ import annotations

import json
from pathlib import Path

import pytest

from eisledger.odoo import OdooCredentials


def write_secret(path: Path) -> None:
    path.write_text(
        json.dumps(
            {
                "tenant_id": "tnt_0123456789abcdefabcd",
                "url": "http://odoo-app:8069",
                "database": "acct_tnt_0123456789abcdefabcd",
                "username": "agent@example.invalid",
                "password": "synthetic-secret",
            }
        ),
        encoding="utf-8",
    )


def test_credentials_are_bound_to_tenant_and_database(tmp_path: Path) -> None:
    secret = tmp_path / "odoo.json"
    write_secret(secret)
    credentials = OdooCredentials.from_file(
        secret,
        expected_tenant_id="tnt_0123456789abcdefabcd",
        expected_database="acct_tnt_0123456789abcdefabcd",
    )
    assert credentials.database == "acct_tnt_0123456789abcdefabcd"

    with pytest.raises(ValueError, match="does not belong"):
        OdooCredentials.from_file(secret, expected_tenant_id="tnt_fedcba9876543210abcd")
    with pytest.raises(ValueError, match="assigned database"):
        OdooCredentials.from_file(
            secret, expected_database="acct_tnt_fedcba9876543210abcd"
        )


def test_credentials_reject_database_outside_tenant_namespace(tmp_path: Path) -> None:
    secret = tmp_path / "odoo.json"
    write_secret(secret)
    values = json.loads(secret.read_text(encoding="utf-8"))
    values["database"] = "existing_company_database"
    secret.write_text(json.dumps(values), encoding="utf-8")
    with pytest.raises(ValueError, match="outside the tenant namespace"):
        OdooCredentials.from_file(secret)
