from __future__ import annotations

import copy
import json
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_vault import configured_service, verified_tenant

from eisledger.vault_gateway import (
    SESSION_COOKIE,
    VaultGatewaySettings,
    create_vault_app,
)
from eisledger.vault_summary import (
    build_financial_summary,
    read_summary_metadata,
    read_summary_policy,
)

STAMP = "2026-09-06T10:00:00+00:00"
KEY = "2024-07-01_2025-06-30"


def line(day, account, move, balance, company=1):
    amount = Decimal(str(balance))
    return {
        "id": move * 10 + account,
        "date": day,
        "account_id": [account, "Account"],
        "move_id": [move, "Move"],
        "company_id": [company, "Company"],
        "journal_id": [1, "Journal"],
        "balance": str(amount),
        "debit": str(max(amount, Decimal(0))),
        "credit": str(max(-amount, Decimal(0))),
        # Deliberately foreign transaction currency: balances remain EUR.
        "currency_id": [2, "USD"],
    }


def ledger_fixture():
    accounts = [
        {
            "id": i,
            "code": code,
            "name": "Account",
            "account_type": kind,
            "company_id": [1, "Company"],
        }
        for i, code, kind in [
            (1, "700", "income"),
            (2, "600", "expense"),
            (3, "680", "expense"),
            (4, "513", "asset_cash"),
            (5, "100", "equity"),
        ]
    ]
    rows = []
    for day, move, account, balance in [
        ("2023-01-01", 1, 5, "-500"),
        ("2024-07-01", 2, 1, "-1000"),
        ("2025-01-01", 3, 1, "100"),  # customer refund
        ("2025-02-01", 4, 2, "200"),
        ("2025-03-01", 5, 2, "-20"),  # expense refund
        ("2025-06-30", 6, 3, "50"),
    ]:
        rows.extend(
            [line(day, account, move, balance), line(day, 4, move, -Decimal(balance))]
        )
    # An imported opening duplicates the complete history. It must be excluded.
    rows.extend(
        [
            line("2024-07-01", 7, 50, "99999", company=2),
            line("2024-07-01", 4, 7, "500"),
            line("2024-07-01", 5, 7, "-500"),
        ]
    )
    # P&L closing transfer must not wipe out the year's performance.
    rows.extend(
        [
            line("2025-06-30", 1, 8, "900"),
            line("2025-06-30", 2, 8, "-180"),
            line("2025-06-30", 3, 8, "-50"),
            line("2025-06-30", 5, 8, "-670"),
        ]
    )
    return {
        "companies": [
            {"id": 1, "currency_id": [1, "EUR"]},
            {"id": 2, "currency_id": [2, "USD"]},
        ],
        "currencies": [
            {"id": 1, "name": "EUR", "decimal_places": 2},
            {"id": 2, "name": "USD", "decimal_places": 2},
        ],
        "bank_journals": [
            {"company_id": [1, "Company"], "default_account_id": [4, "Bank"]}
        ],
        "accounts": accounts,
        "entries": rows,
        "extraction_complete": True,
    }


def policy_fixture():
    return {
        "schema_version": 1,
        "company_id": 1,
        "periods": [
            {
                "date_from": "2024-07-01",
                "date_to": "2025-06-30",
                "mappings": {
                    "revenue": ["700"],
                    "expenses": ["600", "680"],
                    "income_tax": ["680"],
                    "bank": ["513"],
                },
                "coverage": {
                    "ledger_from": "2023-01-01",
                    "ledger_through": "2025-06-30",
                    "classifications_complete": True,
                },
                "opening": {"mode": "full_history", "date": "2023-01-01"},
                "imported_opening_move_ids": [7],
                "pnl_closing_move_ids": [8],
            }
        ],
    }


def slip(first="2024-07-01", last="2024-07-31", amount="100", employee=1, **extra):
    return {
        "company_id": [1, "Company"],
        "employee_id": [employee, "Private Name"],
        "date_from": first,
        "date_to": last,
        "state": "done",
        "lu_history_locked": True,
        "lu_statutory_result": json.dumps(
            {"amounts": {"GROSS": amount, "NET": amount, "EMPLOYER_COST": amount}}
        ),
        "lu_snapshot": json.dumps(
            {
                "employer": {"currency": "EUR", "matricule": "SECRET"},
                "period": {"from": first, "to": last},
            }
        ),
        **extra,
    }


def summary(ledger=None, policy=None, payroll=None, stamp=STAMP):
    return build_financial_summary(
        ledger if ledger is not None else ledger_fixture(),
        payroll
        if payroll is not None
        else {"payslips": [], "extraction_complete": True},
        policy if policy is not None else policy_fixture(),
        {},
        stamp,
    )


def metrics(**kwargs):
    return summary(**kwargs)["periods"][0]["metrics"]


def test_exact_financial_year_signed_totals_closing_transfer_and_currency():
    view = summary()
    assert view["schema_version"] == 1
    period = view["periods"][0]
    assert period["key"] == KEY
    assert (period["date_from"], period["date_to"], period["as_of"]) == (
        "2024-07-01",
        "2025-06-30",
        "2025-06-30",
    )
    values = period["metrics"]
    for name, value in {
        "revenue": "900.00",
        "expenses": "230.00",
        "result_before_tax": "720.00",
        "opening_bank_book_balance": "500.00",
        "closing_bank_book_balance": "1170.00",
        "bank_book_balance": "1170.00",
    }.items():
        assert values[name]["value"] == value
        assert values[name]["status"] == "available"
        assert values[name]["unit"] == "EUR"
    assert Decimal(values["opening_bank_book_balance"]["value"]) + Decimal(
        670
    ) == Decimal(values["closing_bank_book_balance"]["value"])
    assert set(values) == {
        "revenue",
        "expenses",
        "result_before_tax",
        "bank_book_balance",
        "opening_bank_book_balance",
        "closing_bank_book_balance",
        "payroll_cost",
        "employee_count",
    }


def test_bank_snapshot_includes_anchor_once_and_ignores_preimport_history():
    policy = policy_fixture()
    policy["periods"][0]["opening"] = {
        "mode": "opening_snapshot",
        "date": "2024-07-01",
        "move_ids": [7],
    }
    policy["periods"][0]["coverage"]["ledger_from"] = "2024-07-01"
    result = metrics(policy=policy)
    assert result["opening_bank_book_balance"]["value"] == "500.00"
    assert result["closing_bank_book_balance"]["value"] == "1170.00"


def test_real_year_end_adjustments_are_retained():
    ledger = ledger_fixture()
    ledger["entries"] += [
        line("2025-06-30", 2, 9, "0.105"),
        line("2025-06-30", 4, 9, "-0.105"),
    ]
    result = metrics(ledger=ledger)
    assert result["expenses"]["value"] == "230.11"
    assert result["result_before_tax"]["value"] == "719.90"


def test_account_types_and_bank_journal_mapping_supported_but_not_implicit_pbt():
    policy = policy_fixture()
    policy["periods"][0].pop("mappings")
    result = metrics(policy=policy)
    assert result["revenue"]["value"] == "900.00"
    assert result["bank_book_balance"]["value"] == "1170.00"
    assert result["result_before_tax"]["value"] is None
    assert "pbt_mapping_missing" in result["result_before_tax"]["reasons"]


@pytest.mark.parametrize(
    "change,metric,reason",
    [
        (
            lambda p: p["coverage"].pop("classifications_complete"),
            "revenue",
            "opening_and_closing_classification_missing",
        ),
        (
            lambda p: p.pop("opening"),
            "bank_book_balance",
            "bank_opening_history_missing",
        ),
        (
            lambda p: p["opening"].update(date="2024-07-02"),
            "bank_book_balance",
            "bank_opening_history_missing",
        ),
        (
            lambda p: p["coverage"].update(ledger_from="2024-01-01"),
            "bank_book_balance",
            "bank_opening_history_incomplete",
        ),
        (
            lambda p: p.update(imported_opening_move_ids=[999]),
            "revenue",
            "classified_move_not_found",
        ),
        (
            lambda p: p.update(pnl_closing_move_ids=[7]),
            "revenue",
            "conflicting_move_classification",
        ),
        (
            lambda p: p["mappings"].update(bank=["700"]),
            "bank_book_balance",
            "invalid_account_mapping",
        ),
        (
            lambda p: p["mappings"].update(expenses=["600"]),
            "expenses",
            "incomplete_account_mapping",
        ),
        (
            lambda p: p["mappings"].update(income_tax=["100"]),
            "result_before_tax",
            "invalid_account_mapping",
        ),
        (
            lambda p: p.update(imported_opening_move_ids=[False]),
            "revenue",
            "invalid_move_classification",
        ),
    ],
)
def test_missing_or_invalid_facts_disable_affected_metric(change, metric, reason):
    policy = policy_fixture()
    change(policy["periods"][0])
    item = metrics(policy=policy)[metric]
    assert item["value"] is None
    assert item["status"] == "unavailable"
    assert reason in item["reasons"]


def test_coverage_gaps_partial_flows_but_no_invented_bank_balance():
    policy = policy_fixture()
    policy["periods"][0]["coverage"]["ledger_through"] = "2025-05-31"
    result = metrics(policy=policy)
    assert result["revenue"]["status"] == "partial"
    assert result["revenue"]["value"] == "900.00"
    assert result["bank_book_balance"]["value"] is None
    assert result["opening_bank_book_balance"]["value"] == "500.00"


def test_empty_recorded_ledger_is_zero_only_with_complete_facts():
    ledger, policy = ledger_fixture(), policy_fixture()
    ledger["entries"] = []
    policy["periods"][0].update(imported_opening_move_ids=[], pnl_closing_move_ids=[])
    assert metrics(ledger=ledger, policy=policy)["revenue"]["value"] == "0.00"
    policy["periods"][0]["coverage"].pop("classifications_complete")
    assert metrics(ledger=ledger, policy=policy)["revenue"]["value"] is None


@pytest.mark.parametrize("value", ["NaN", "Infinity", True, None, "bad", "1e100"])
def test_invalid_ledger_money_never_coerces_to_zero(value):
    ledger = ledger_fixture()
    ledger["entries"][0]["balance"] = value
    assert metrics(ledger=ledger)["revenue"]["value"] is None


def test_company_scope_and_extraction_completeness():
    assert summary(policy={})["reasons"] == ["company_scope_missing_or_ambiguous"]
    ledger = ledger_fixture()
    ledger["extraction_complete"] = False
    assert (
        "ledger_extraction_incomplete" in metrics(ledger=ledger)["revenue"]["reasons"]
    )
    ledger = ledger_fixture()
    ledger["entries"][0].pop("company_id")
    assert (
        "ledger_company_scope_missing" in metrics(ledger=ledger)["revenue"]["reasons"]
    )


def test_current_cutoff_excludes_future_transactions_and_future_period_is_unavailable():
    result = metrics(stamp="2025-01-01T12:00:00Z")
    assert result["revenue"]["value"] == "900.00"
    assert result["expenses"]["value"] == "0.00"
    assert result["bank_book_balance"]["value"] == "1400.00"
    future = metrics(stamp="2024-06-30T12:00:00Z")
    assert future["bank_book_balance"]["value"] is None
    assert future["revenue"]["value"] is None


def test_no_coverage_with_no_records_does_not_emit_partial_zero():
    policy, ledger = policy_fixture(), ledger_fixture()
    ledger["entries"] = []
    policy["periods"][0].update(imported_opening_move_ids=[], pnl_closing_move_ids=[])
    policy["periods"][0]["coverage"].pop("ledger_through")
    assert metrics(policy=policy, ledger=ledger)["revenue"]["value"] is None


def test_bank_origin_conflict_and_currency_precision():
    policy = policy_fixture()
    policy["periods"][0]["opening"]["date"] = "2024-01-01"
    assert (
        "bank_history_origin_conflicts_with_records"
        in metrics(policy=policy)["bank_book_balance"]["reasons"]
    )
    ledger = ledger_fixture()
    ledger["currencies"][0].update(name="KWD", decimal_places=3)
    assert metrics(ledger=ledger)["revenue"]["value"] == "900.000"
    assert metrics(ledger=ledger)["revenue"]["unit"] == "KWD"


def test_unknown_account_type_does_not_disappear_from_income():
    ledger = ledger_fixture()
    ledger["accounts"][0]["account_type"] = "unknown"
    assert metrics(ledger=ledger)["revenue"]["value"] is None


def test_periods_from_odoo_are_exact_and_never_backfill_current_config():
    ledger = ledger_fixture()
    ledger["companies"][0].update(fiscalyear_last_month="6", fiscalyear_last_day=30)
    ledger["financial_periods"] = [
        {
            "company_id": [1, "Company"],
            "period_start": "2023-04-01",
            "period_end": "2024-03-31",
        }
    ]
    view = summary(ledger=ledger, policy={"company_id": 1})
    assert [p["key"] for p in view["periods"]] == [
        "2026-07-01_2027-06-30",
        "2023-04-01_2024-03-31",
    ]
    assert view["periods"][0]["as_of"] == "2026-09-06"
    assert view["periods"][0]["to_date"] is True
    assert view["periods"][1]["metrics"]["revenue"]["value"] is None


def test_overlapping_periods_rejected_and_leap_period_supported():
    policy = policy_fixture()
    policy["periods"].append(copy.deepcopy(policy["periods"][0]))
    assert summary(policy=policy)["reasons"] == ["overlapping_financial_periods"]
    policy["periods"] = [{"date_from": "2023-03-01", "date_to": "2024-02-29"}]
    assert summary(policy=policy)["periods"][0]["key"] == "2023-03-01_2024-02-29"


def test_payroll_exact_fiscal_dates_corrections_and_private_snapshot():
    payroll = {
        "extraction_complete": True,
        "payslips": [
            slip(),
            slip(amount="100", credit_note=True),
            slip(amount="120"),
            slip("2025-06-01", "2025-06-30", "200", employee=2),
            slip("2024-06-01", "2024-06-30", "999"),
            slip("2025-07-01", "2025-07-31", "999"),
            slip(amount="999", company_id=[2, "Other"]),
            slip(state="cancel"),
        ],
    }
    view = summary(payroll=payroll)
    result = view["periods"][0]["metrics"]
    assert result["payroll_cost"]["value"] == "320.00"
    assert result["employee_count"]["value"] == "2"
    assert (
        result["employee_count"]["basis"]
        == "unique_employees_on_finalized_payslips_in_period"
    )
    assert result["payroll_cost"]["status"] == "partial"
    assert result["payroll_cost"]["coverage"]["finalized_payslips"] == 4
    assert "SECRET" not in json.dumps(view) and "Private Name" not in json.dumps(view)


@pytest.mark.parametrize(
    "record,reason",
    [
        (slip("2024-06-15", "2024-07-15"), "payroll_crosses_period_boundary"),
        (slip(lu_statutory_result="{}"), "payroll_amount_missing"),
        (
            slip(lu_snapshot='{"employer":{"currency":"USD"}}'),
            "payroll_snapshot_currency_missing_or_mismatched",
        ),
        (slip(date_to="bad"), "invalid_payroll_dates"),
        (slip(company_id=False), "payroll_company_scope_missing"),
    ],
)
def test_payroll_missing_facts_do_not_publish_partial_amount_as_total(record, reason):
    result = metrics(
        payroll={"extraction_complete": True, "payslips": [slip(), record]}
    )
    assert result["payroll_cost"]["value"] is None
    assert reason in result["payroll_cost"]["reasons"]
    assert result["revenue"]["value"] == "900.00"


def test_payroll_empty_unknown_and_drafts_do_not_become_zero():
    assert metrics()["payroll_cost"]["value"] is None
    assert metrics()["employee_count"]["value"] is None
    result = metrics(
        payroll={"extraction_complete": True, "payslips": [slip(), slip(state="draft")]}
    )
    assert result["payroll_cost"]["value"] == "100.00"
    assert "payroll_in_preparation" in result["payroll_cost"]["reasons"]


def test_policy_file_bounds_hash_and_symlink(tmp_path: Path):
    (tmp_path / "company").mkdir()
    path = tmp_path / "company" / "financial-summary.json"
    assert read_summary_policy(tmp_path) == {}
    path.write_text(json.dumps(policy_fixture()))
    assert len(read_summary_policy(tmp_path)["_sha256"]) == 64
    path.write_text("[]")
    assert read_summary_policy(tmp_path)["_error"] == "invalid_summary_policy"
    path.unlink()
    elsewhere = tmp_path / "elsewhere.json"
    elsewhere.write_text(json.dumps(policy_fixture()))
    path.symlink_to(elsewhere)
    assert read_summary_policy(tmp_path)["_error"] == "invalid_summary_policy"


def test_metadata_reads_only_available_fiscal_fields_and_real_currency_precision():
    calls = []

    class Client:
        def execute_kw(self, model, method, args, kwargs=None):
            calls.append((model, method, args, kwargs))
            if method == "fields_get":
                return {"fiscalyear_last_month": {}, "currency_id": {}}
            if model == "res.company":
                return [{"id": 1, "currency_id": [3, "KWD"]}]
            if model == "res.currency":
                return [{"id": 3, "name": "KWD", "decimal_places": 3}]
            if method == "search_count":
                return 0
            return []

    metadata = read_summary_metadata(Client())
    assert metadata["currencies"][0]["decimal_places"] == 3
    assert calls[1][3]["fields"] == ["currency_id", "fiscalyear_last_month"]
    assert all(
        method in {"fields_get", "search_read", "search_count", "read"}
        for _, method, _, _ in calls
    )


def test_summary_two_tenant_sessions_cannot_select_each_others_snapshot(tmp_path: Path):
    service = configured_service(tmp_path)
    identities = {}

    class Source:
        def read(self, tenant):
            return ledger_fixture()

    service.vault.projections.source = Source()
    for token, start, end in [
        ("one", "2024-07-01", "2025-06-30"),
        ("two", "2023-01-01", "2023-12-31"),
    ]:
        tenant = verified_tenant(service, f"{token}@example.com")
        workspace = service.workspaces.workspace(tenant["id"])
        policy = policy_fixture()
        policy["periods"][0].update(date_from=start, date_to=end)
        (workspace / "company" / "financial-summary.json").write_text(
            json.dumps(policy)
        )
        subject = service.vault._subject(tenant["id"])
        service.vault.projections.publish(tenant, subject)
        identities[token] = {
            "ok": True,
            "subject_id": subject["id"],
            "tenant_id": tenant["id"],
        }

    class Control:
        def call(self, operation, **values):
            return identities.get(values.get("session"), {"ok": False})

    client = TestClient(
        create_vault_app(
            VaultGatewaySettings(
                service.settings.resolved_vault_public_root, tmp_path / "unused.sock"
            ),
            Control(),
        ),
        base_url="https://vault.example.com",
    )
    client.cookies.set(SESSION_COOKIE, "one")
    own_periods = client.get(
            "/vault/summary",
            params={
                "tenant_id": identities["two"]["tenant_id"],
                "subject": identities["two"]["subject_id"],
            },
        ).json()["periods"]
    assert [p["key"] for p in own_periods if p["period_basis"] == "workspace_company_financial_period"] == [KEY]
    client.cookies.set(SESSION_COOKIE, "two")
    own_periods = client.get("/vault/summary").json()["periods"]
    assert [p["key"] for p in own_periods if p["period_basis"] == "workspace_company_financial_period"] == ["2023-01-01_2023-12-31"]


def test_summary_publication_authenticated_api_and_exact_index_selection(
    tmp_path: Path, monkeypatch
):
    service = configured_service(tmp_path)
    tenant = verified_tenant(service, "metrics@example.com")
    workspace = service.workspaces.workspace(tenant["id"])
    (workspace / "company" / "financial-summary.json").write_text(
        json.dumps(policy_fixture())
    )

    class Source:
        def read(self, tenant):
            return ledger_fixture()

    service.vault.projections.source = Source()
    subject = service.vault._subject(tenant["id"])
    service.vault.projections.publish(tenant, subject)
    root = (
        service.settings.resolved_vault_public_root
        / "subjects"
        / subject["id"]
        / "current"
    )
    manifest = json.loads((root / "manifest.json").read_text())
    assert manifest["views"]["summary"]["source"] == "public"
    first_path = root / manifest["views"]["summary"]["path"]
    first_bytes = first_path.read_bytes()

    class Control:
        def call(self, operation, **values):
            return (
                {"ok": True, "subject_id": subject["id"], "tenant_id": tenant["id"]}
                if values.get("session") == "valid"
                else {"ok": False}
            )

    app = create_vault_app(
        VaultGatewaySettings(
            service.settings.resolved_vault_public_root, tmp_path / "unused.sock"
        ),
        Control(),
    )
    client = TestClient(app, base_url="https://vault.example.com")
    assert client.get("/vault/summary").status_code == 401
    client.cookies.set(SESSION_COOKIE, "invalid")
    assert client.get("/vault/summary").status_code == 401
    client.cookies.set(SESSION_COOKIE, "valid")
    # Gateway must never consult the source or run an agent.
    monkeypatch.setattr(
        Source, "read", lambda *_: pytest.fail("live source called from gateway")
    )
    response = client.get("/vault/summary?tenant_id=other")
    assert response.status_code == 200
    assert [p["key"] for p in response.json()["periods"] if p["period_basis"] == "workspace_company_financial_period"] == [KEY]
    assert response.headers["etag"]
    assert response.headers["cache-control"] == "private, no-cache"
    captured = {}

    def render(*args, **kwargs):
        captured.update(kwargs)
        return "ok"

    monkeypatch.setattr("eisledger.vault_ui.render_index", render)
    assert client.get("/vault/app?year=2024&period=").status_code == 200
    assert "period" not in captured
    assert captured["year_context"]["selected"] == "2024"
    assert [p["key"] for p in captured["financial_summary"]["periods"] if p["period_basis"] == "workspace_company_financial_period"] == [KEY]
    assert client.get("/vault/app?period=unknown").status_code == 200
    assert "period" not in captured
    # A failed publication does not switch the active manifest.
    with pytest.raises(pytest.fail.Exception):
        service.vault.projections.publish(tenant, subject)
    assert first_path.read_bytes() == first_bytes
    assert (
        json.loads((root / "manifest.json").read_text())["publication"]
        == manifest["publication"]
    )
    # Older manifests keep the page working; JSON API asks for a fresh projection.
    manifest["views"].pop("summary")
    (root / "manifest.json").write_text(json.dumps(manifest))
    assert client.get("/vault/summary").status_code == 503
    assert client.get("/vault/app").status_code == 200
    assert captured["financial_summary"] is None
