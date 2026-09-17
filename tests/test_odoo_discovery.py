"""Tenant-bound read-only diagnostics, with no Odoo process or credentials."""
import copy
import json
import sys

import pytest

from eisledger import odoo_cli
from eisledger.odoo_discovery import bank_context, reconciliation_check


class Registry:
    def __init__(self):
        self.calls = []
        self.missing = {}
        self.data = {
            "res.company": [{"id": 1, "name": "Synthetic", "currency_id": [2, "EUR"],
                "account_journal_payment_debit_account_id": [10, "Receipts"],
                "account_journal_payment_credit_account_id": [11, "Payments"]}],
            "account.journal": [{"id": 7, "name": "Bank", "code": "BNK", "type": "bank", "company_id": [1, "Synthetic"],
                "currency_id": False, "default_account_id": [12, "Bank"], "suspense_account_id": [13, "Suspense"],
                "inbound_payment_method_line_ids": [21], "outbound_payment_method_line_ids": [22]}],
            "account.payment.method.line": [{"id": n, "name": "Manual", "journal_id": [7, "Bank"],
                "payment_account_id": False, "payment_type": direction, "code": "manual"}
                for n, direction in ((21, "inbound"), (22, "outbound"))],
            "account.move.line": [{"id": n, "move_id": [n + 20, "Entry"], "company_id": [1, "Synthetic"],
                "account_id": [10, "Receivable"], "partner_id": [30, "Customer"], "currency_id": [2, "EUR"],
                "parent_state": "posted", "reconciled": False, "amount_residual": amount,
                "amount_residual_currency": amount} for n, amount in ((31, 117), (32, -117))],
            "account.account": [{"id": 10, "name": "Receivable", "code": "401100", "company_id": [1, "Synthetic"],
                "reconcile": True, "account_type": "asset_receivable", "deprecated": False}],
        }

    def execute_kw(self, model, method, args, kwargs):
        self.calls.append((model, method, args, kwargs))
        assert method in ("fields_get", "read", "search_read"), "Discovery mutated Odoo"
        if method == "fields_get":
            return {key: {"type": "test"} for key in args[0] if key not in self.missing.get(model, [])}
        rows = copy.deepcopy(self.data[model])
        if method == "read": rows = [row for row in rows if row["id"] in args[0]]
        if model == "account.journal":
            assert ["type", "in", ["bank", "cash"]] in args[0]
            assert ["company_id", "=", 1] in args[0]
            for field, operator, value in args[0]:
                if field == "id": rows = [row for row in rows if row["id"] == value]
        return rows


def test_bank_discovery_reports_actual_ids_currency_and_payment_fallbacks():
    client = Registry()
    result = bank_context(client)
    assert result["selected_journal_id"] is None
    assert result["journals"][0]["id"] == 7
    assert result["journals"][0]["effective_currency_id"] == [2, "EUR"]
    assert result["company"]["account_journal_payment_debit_account_id"] == [10, "Receipts"]
    assert {row["id"] for row in result["payment_method_lines"]} == {21, 22}


def test_wrong_journal_id_is_not_replaced_by_first_available_journal():
    with pytest.raises(ValueError, match="not an available bank/cash journal"):
        bank_context(Registry(), 1)


@pytest.mark.parametrize("change", [{"type": "general"}, {"company_id": [2, "Other"]}])
def test_bank_response_must_match_requested_type_and_tenant(change):
    client = Registry(); client.data["account.journal"][0].update(change)
    with pytest.raises(ValueError, match="scope"):
        bank_context(client)


def test_multiple_bank_journals_require_agent_choice_and_gaps_are_visible():
    client = Registry()
    other = copy.deepcopy(client.data["account.journal"][0])
    other.update(id=8, suspense_account_id=False, inbound_payment_method_line_ids=[], outbound_payment_method_line_ids=[])
    client.data["account.journal"].append(other)
    result = bank_context(client)
    assert result["selected_journal_id"] is None and len(result["journals"]) == 2
    assert result["journals"][1]["configuration_gaps"] == ["suspense_account_id"]


def test_missing_optional_fields_reported_and_never_requested_in_reads():
    client = Registry(); client.missing = {"account.journal": ["inbound_payment_method_line_ids"]}
    result = bank_context(client)
    assert result["missing_optional_fields"]["account.journal"] == ["inbound_payment_method_line_ids"]
    request = next(row for row in client.calls if row[0:2] == ("account.journal", "search_read"))
    assert "inbound_payment_method_line_ids" not in request[3]["fields"]


def test_missing_required_contract_is_not_silently_treated_as_compatible():
    client = Registry(); client.missing = {"account.journal": ["suspense_account_id"]}
    with pytest.raises(ValueError, match="lacks required fields"):
        bank_context(client)
    assert not any(call[:2] == ("account.journal", "search_read") for call in client.calls)


def test_bank_method_read_cannot_cross_selected_journal():
    client = Registry(); client.data["account.payment.method.line"][0]["journal_id"] = [99, "Other"]
    with pytest.raises(ValueError, match="journal scope"):
        bank_context(client)


@pytest.mark.parametrize("helper,args", [(bank_context, ()), (reconciliation_check, ([31, 32],))])
def test_multiple_visible_companies_fail_closed(helper, args):
    client = Registry(); client.data["res.company"].append({"id": 2})
    with pytest.raises(ValueError, match="exactly one"):
        helper(client, *args)


def test_reconciliation_check_does_not_claim_a_business_match_or_calculate():
    client = Registry()
    result = reconciliation_check(client, [31, 32])
    assert result["blockers"] == [] and result["business_match_verified"] is False
    assert result["lines"][0]["amount_residual"] == 117
    assert all(method != "reconcile" for _, method, _, _ in client.calls)


def test_cross_account_match_detected_without_changing_accounts():
    client = Registry()
    client.data["account.move.line"][1]["account_id"] = [13, "Suspense"]
    client.data["account.account"].append({**client.data["account.account"][0], "id": 13, "reconcile": False})
    before = copy.deepcopy(client.data)
    result = reconciliation_check(client, [31, 32])
    assert result["blockers"] == ["different_or_missing_accounts", "account_not_reconcilable"]
    assert client.data == before


@pytest.mark.parametrize("field,value,expected", [
    ("parent_state", "draft", "unposted_items"), ("reconciled", True, "already_reconciled_items"),
])
def test_state_findings_are_explicit(field, value, expected):
    client = Registry(); client.data["account.move.line"][1][field] = value
    assert expected in reconciliation_check(client, [31, 32])["blockers"]


@pytest.mark.parametrize("model", ["account.move.line", "account.account"])
def test_reconciliation_observation_rejects_foreign_company(model):
    client = Registry(); client.data[model][0]["company_id"] = [2, "Other"]
    with pytest.raises(ValueError, match="tenant company"):
        reconciliation_check(client, [31, 32])


def test_liquidity_account_exception_matches_installed_odoo_contract():
    client = Registry(); client.data["account.account"][0].update(reconcile=False, account_type="asset_cash")
    assert "account_not_reconcilable" not in reconciliation_check(client, [31, 32])["blockers"]


@pytest.mark.parametrize("ids", [[], [31], [31, 31], [True, 32], [-1, 32], [31, 999]])
def test_invalid_or_missing_items_never_produce_a_clean_group(ids):
    with pytest.raises(ValueError):
        reconciliation_check(Registry(), ids)


@pytest.mark.parametrize("command", [["bank-context", "--journal-id", "7"], ["reconcile-check", "31", "32"]])
def test_cli_dispatches_read_only_helpers(command, monkeypatch, capsys):
    monkeypatch.setattr(odoo_cli, "_client", Registry)
    monkeypatch.setattr(sys, "argv", ["eisledger-odoo", *command])
    odoo_cli.main()
    assert json.loads(capsys.readouterr().out)
