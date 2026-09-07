from copy import deepcopy

from eisledger.vault_summary import build_financial_summary
from eisledger import vault_ui
from test_vault_summary import ledger_fixture, STAMP


def historical_ledger():
    ledger = ledger_fixture()
    ledger["companies"] = ledger["companies"][:1]
    ledger["entries"] = [r for r in ledger["entries"] if r["company_id"][0] == 1 and r["move_id"][0] not in (7, 8)]
    return ledger


def test_historical_activity_visible_without_opening_or_complete_books():
    result = build_financial_summary(historical_ledger(), {}, {}, {}, STAMP, document_years=[2022, 2024])
    years = {p["date_from"][:4]: p for p in result["periods"]}
    assert set(years) == {"2022", "2023", "2024", "2025", "2026"}
    revenue = years["2024"]["metrics"]["revenue"]
    assert revenue["value"] == "1000.00"
    assert revenue["status"] == "partial"
    assert "financial_year_dates_unconfirmed" in revenue["reasons"]
    assert "opening_and_closing_classification_missing" in revenue["reasons"]
    assert years["2025"]["metrics"]["expenses"]["value"] == "230.00"
    for period in years.values():
        for key in ("opening_bank_book_balance", "closing_bank_book_balance", "result_before_tax"):
            assert period["metrics"][key]["value"] is None
    assert years["2022"]["metrics"]["revenue"]["value"] is None
    assert years["2026"]["metrics"]["revenue"]["value"] is None
    context = vault_ui.resolve_year_context(None, None, None, "2024", result)
    page = vault_ui.render_financial_summary(result, year_context=context)
    assert "€1,000.00" in page
    assert "Calendar-year activity only" in page
    assert "Recorded income-account movements" in page


def test_actual_non_calendar_periods_are_not_replaced_or_overlapped():
    policy = {"periods": [{"date_from": "2024-07-01", "date_to": "2025-06-30"}]}
    result = build_financial_summary(historical_ledger(), {}, policy, {}, STAMP, document_years=[2022])
    keys = {p["key"] for p in result["periods"]}
    assert "2024-07-01_2025-06-30" in keys
    assert "2024-01-01_2024-12-31" not in keys
    assert "2025-01-01_2025-12-31" not in keys
    assert "2023-01-01_2023-12-31" in keys


def test_malformed_policy_and_ledger_still_fail_closed():
    ledger = historical_ledger()
    invalid = build_financial_summary(ledger, {}, {"periods": []}, {}, STAMP, document_years=[2022])
    assert invalid["periods"] == []
    ledger["entries"][2]["balance"] = "NaN"
    result = build_financial_summary(ledger, {}, {}, {}, STAMP, document_years=[2022])
    assert all(p["metrics"]["revenue"]["value"] is None for p in result["periods"])


def test_activity_year_discovery_is_company_scoped_and_bounded():
    ledger = historical_ledger()
    unrelated = deepcopy(ledger["entries"][0])
    unrelated.update(company_id=[2, "Other"], date="1900-01-01")
    ledger["entries"].append(unrelated)
    result = build_financial_summary(ledger, {}, {}, {}, STAMP, document_years=[])
    assert min(p["date_from"] for p in result["periods"]) == "2023-01-01"
    result = build_financial_summary(ledger, {}, {}, {}, STAMP, document_years=[1900])
    assert "activity_year_range_exceeds_limit" in result["reasons"]
    assert result["periods"] == []
