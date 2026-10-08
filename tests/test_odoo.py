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

@pytest.mark.parametrize("installed", [False, True])
def test_company_context_reads_native_fiscal_configuration_only_when_available(installed):
    from eisledger.odoo import OdooClient
    from types import SimpleNamespace

    client = OdooClient(SimpleNamespace(database="synthetic"))
    client._uid = 7
    calls = []

    def execute(model, method, args, kwargs=None):
        calls.append((model, method, args, kwargs))
        if model == "res.users":
            return [{"name": "Agent"}]
        if method == "fields_get":
            return {"fiscalyear_last_day": {}, "fiscalyear_last_month": {}} if installed else {}
        if model == "ir.config_parameter":
            return "ledger-incarnation"
        fields = kwargs["fields"]
        assert ("fiscalyear_last_month" in fields) == installed
        return [{"id": 1, "name": "Synthetic", "fiscalyear_last_day": 31 if installed else None,
                 "fiscalyear_last_month": "12" if installed else None}]

    client.execute_kw = execute
    context = client.company_context()
    assert context["fiscal_year_end"] == {"day": 31 if installed else None, "month": 12 if installed else None}
    assert context["company_id"] == 1
    assert context["ledger_id"] == "ledger-incarnation"


def test_rpc_preserves_remote_validation_type(monkeypatch):
    from types import SimpleNamespace
    import urllib.request
    from eisledger.odoo import OdooClient, OdooProvisioningError

    class Response:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def read(self):
            return json.dumps({"error": {"data": {"name": "odoo.exceptions.ValidationError", "message": "VAT number is invalid"}}}).encode()

    monkeypatch.setattr(urllib.request, "urlopen", lambda *args, **kwargs: Response())
    client = OdooClient(SimpleNamespace(url="http://synthetic.invalid"))
    with pytest.raises(OdooProvisioningError) as caught:
        client._call("object", "execute_kw", [])
    assert caught.value.remote_exception == "odoo.exceptions.ValidationError"
    assert str(caught.value) == "VAT number is invalid"


def test_company_context_carries_installed_identity_fields_without_extra_discovery():
    from eisledger.odoo import OdooClient
    from types import SimpleNamespace
    client = OdooClient(SimpleNamespace(database='synthetic'));client._uid = 7
    def execute(model, method, args, kwargs=None):
        if model == 'res.users':return [{'name': 'Agent'}]
        if method == 'fields_get':return {key: {} for key in ['company_registry', 'street', 'city', 'l10n_lu_vat_filing_regime']}
        if model == 'ir.config_parameter':return 'ledger'
        assert kwargs['fields'] == ['name','country_id','currency_id','vat','company_registry','street','city','l10n_lu_vat_filing_regime']
        return [{'id': 1,'name': 'Synthetic','company_registry': 'B123','street': '2 Main St','city': 'Luxembourg','l10n_lu_vat_filing_regime': 'quarterly'}]
    client.execute_kw = execute
    context = client.company_context()
    assert context['company_details'] == {'company_registry': 'B123','street':'2 Main St','city':'Luxembourg','l10n_lu_vat_filing_regime':'quarterly'}
    assert 'partner_id' not in context['company_details']
