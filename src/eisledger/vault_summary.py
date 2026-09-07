"""Read-only financial-year summaries. No accounting treatments are inferred.

Workspace company/financial-summary.json supplies effective-period mappings and
coverage facts. It is accounting input, never executable instructions. Missing
facts disable only the affected metrics. See product/VAULT_FINANCIAL_SUMMARY_API.md.
"""

from __future__ import annotations

import calendar
import hashlib
import json
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, localcontext
from pathlib import Path
from typing import Any

from .vault_payroll import _history_sign, _is_finalized, _result_amounts

METRICS = (
    "revenue",
    "expenses",
    "result_before_tax",
    "bank_book_balance",
    "opening_bank_book_balance",
    "closing_bank_book_balance",
    "payroll_cost",
    "employee_count",
)
INCOME_TYPES = {"income", "income_other"}
EXPENSE_TYPES = {"expense", "expense_depreciation", "expense_direct_cost"}


def _day(value: Any) -> date | None:
    try:
        parsed = date.fromisoformat(value) if isinstance(value, str) else None
        return parsed if parsed and parsed.isoformat() == value else None
    except ValueError:
        return None


def _id(value: Any) -> int | None:
    value = value[0] if isinstance(value, (list, tuple)) and value else value
    return (
        value
        if isinstance(value, int) and not isinstance(value, bool) and value > 0
        else None
    )


def _amount(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        result = Decimal(str(value))
        return result if result.is_finite() and abs(result) < Decimal("1e20") else None
    except (InvalidOperation, ValueError):
        return None


def read_summary_policy(workspace: Path) -> dict:
    path = workspace / "company" / "financial-summary.json"
    try:
        if any(part.is_symlink() for part in (workspace, path.parent, path)):
            return {"_error": "invalid_summary_policy"}
        if not path.exists():
            return {}
        if not path.is_file() or path.stat().st_size > 128 * 1024:
            return {"_error": "invalid_summary_policy"}
        content = path.read_bytes()
        value = json.loads(content)
        if (
            not isinstance(value, dict)
            or type(value.get("schema_version")) is not int
            or value["schema_version"] != 1
        ):
            return {"_error": "invalid_summary_policy"}
        value["_sha256"] = hashlib.sha256(content).hexdigest()
        return value
    except (OSError, ValueError):
        return {"_error": "invalid_summary_policy"}


def read_summary_metadata(client: Any) -> dict:
    """Use actual installed fields; Community installations may lack fiscal fields."""
    fields = client.execute_kw(
        "res.company", "fields_get", [], {"attributes": ["type"]}
    )
    selected = ["currency_id"] + [
        key for key in ("fiscalyear_last_day", "fiscalyear_last_month") if key in fields
    ]
    companies = client.execute_kw(
        "res.company", "search_read", [[]], {"fields": selected, "limit": 1001}
    )
    if len(companies) > 1000:
        raise ValueError("Summary company projection exceeds the safe bound")
    journals = client.execute_kw(
        "account.journal",
        "search_read",
        [[["type", "=", "bank"]]],
        {
            "fields": ["company_id", "default_account_id"],
            "limit": 1001,
            "context": {"active_test": False},
        },
    )
    if len(journals) > 1000:
        raise ValueError("Summary bank journal projection exceeds the safe bound")
    currency_ids = sorted({_id(c.get("currency_id")) for c in companies} - {None})
    currencies = (
        client.execute_kw(
            "res.currency",
            "read",
            [currency_ids],
            {"fields": ["name", "decimal_places"]},
        )
        if currency_ids
        else []
    )
    annual_periods = []
    if client.execute_kw(
        "ir.model", "search_count", [[["model", "=", "lu.annual.accounts"]]]
    ):
        annual_periods = client.execute_kw(
            "lu.annual.accounts",
            "search_read",
            [[]],
            {"fields": ["company_id", "period_start", "period_end"], "limit": 1001},
        )
        if len(annual_periods) > 1000:
            raise ValueError("Summary annual period projection exceeds the safe bound")
    return {
        "companies": companies,
        "bank_journals": journals,
        "currencies": currencies,
        "financial_periods": annual_periods,
    }


def _metric(
    value: Decimal | int | None,
    unit: str | None,
    basis: str,
    reasons: list[str],
    coverage: dict,
    precision: int = 2,
) -> dict:
    with localcontext() as context:
        context.prec = 50
        text = (
            str(value)
            if isinstance(value, int)
            else format(
                value.quantize(Decimal(1).scaleb(-precision), rounding=ROUND_HALF_UP),
                "f",
            )
            if value is not None
            else None
        )
    return {
        "value": text,
        "unit": unit,
        "basis": basis,
        "status": "unavailable"
        if value is None
        else "partial"
        if reasons
        else "available",
        "reasons": sorted(set(reasons)),
        "coverage": coverage,
    }


def _periods(
    policy: dict, company: dict, profile: dict, ledger: dict, payroll: dict, today: date
) -> tuple[list[dict], list[str]]:
    if "periods" not in policy:
        # Existing annual-account records establish their date range, not any
        # approval/filing/completeness status. Duplicate versions share a period.
        pairs = {
            (p.get("period_start"), p.get("period_end"))
            for p in ledger.get("financial_periods", [])
            if _id(p.get("company_id")) == company["id"]
        }
        derived = [
            {
                "date_from": first,
                "date_to": last,
                "period_basis": "odoo_annual_accounts_dates",
            }
            for first, last in sorted(pairs, key=str)
        ]
        # Only the current period can be derived from the current Odoo year-end
        # setting. Never assume it was also effective in previous years.
        try:
            month, day = (
                int(company["fiscalyear_last_month"]),
                int(company["fiscalyear_last_day"]),
            )
            if not 1 <= month <= 12 or not 1 <= day <= 31:
                raise ValueError

            def year_end(year: int) -> date:
                return date(year, month, min(day, calendar.monthrange(year, month)[1]))

            end = year_end(today.year)
            if end < today:
                end = year_end(today.year + 1)
            start = year_end(end.year - 1) + timedelta(days=1)
            if not any(
                _day(p["date_from"])
                and _day(p["date_to"])
                and _day(p["date_from"]) <= end
                and _day(p["date_to"]) >= start
                for p in derived
            ):
                derived.append(
                    {
                        "date_from": start.isoformat(),
                        "date_to": end.isoformat(),
                        "period_basis": "current_odoo_company_fiscal_year",
                    }
                )
        except (KeyError, TypeError, ValueError):
            pass
        if derived:
            policy = {**policy, "periods": derived}
    if "periods" in policy:
        periods = policy["periods"]
        if not isinstance(periods, list) or not periods or len(periods) > 100:
            return [], ["invalid_financial_periods"]
        previous_end = None
        normalized = []
        for period in periods:
            if not isinstance(period, dict):
                return [], ["invalid_financial_periods"]
            start, end = _day(period.get("date_from")), _day(period.get("date_to"))
            if not start or not end or end < start or (end - start).days > 731:
                return [], ["invalid_financial_periods"]
            normalized.append(dict(period))
        normalized.sort(key=lambda p: p["date_from"])
        for period in normalized:
            if previous_end and period["date_from"] <= previous_end:
                return [], ["overlapping_financial_periods"]
            previous_end = period["date_to"]
        return normalized, []
    return [], ["financial_periods_missing"]


def _account_sets(ledger: dict, company_id: int, config: dict) -> tuple[dict, dict]:
    accounts = [
        a for a in ledger.get("accounts", []) if _id(a.get("company_id")) == company_id
    ]
    by_code: dict[str, list[dict]] = {}
    for account in accounts:
        by_code.setdefault(account.get("code"), []).append(account)
    mappings = config.get("mappings", {})
    if not isinstance(mappings, dict):
        mappings = {}
    sets, errors = {}, {}
    for key, types in (
        ("revenue", INCOME_TYPES),
        ("expenses", EXPENSE_TYPES),
        ("income_tax", EXPENSE_TYPES),
        ("bank", None),
    ):
        codes = mappings.get(key)
        if codes is None and key in {"revenue", "expenses"}:
            sets[key] = {
                _id(a.get("id")) for a in accounts if a.get("account_type") in types
            }
            if not sets[key]:
                errors[key] = "account_mapping_missing"
            continue
        if codes is None and key == "bank":
            journals = [
                j
                for j in ledger.get("bank_journals", [])
                if _id(j.get("company_id")) == company_id
            ]
            sets[key] = {_id(j.get("default_account_id")) for j in journals}
            known = {_id(a.get("id")) for a in accounts}
            if not sets[key] or None in sets[key] or not sets[key] <= known:
                errors[key] = "bank_account_mapping_missing"
            elif any(
                a.get("account_type") not in {"asset_cash", "liability_current"}
                for a in accounts
                if a["id"] in sets[key]
            ):
                errors[key] = "invalid_account_mapping"
            continue
        if not isinstance(codes, list) or any(not isinstance(c, str) for c in codes):
            sets[key], errors[key] = set(), "account_mapping_missing"
            continue
        if len(codes) != len(set(codes)) or any(
            len(by_code.get(c, [])) != 1 for c in codes
        ):
            sets[key], errors[key] = set(), "invalid_account_mapping"
            continue
        chosen = [by_code[c][0] for c in codes]
        sets[key] = {_id(a.get("id")) for a in chosen}
        if (
            (types and any(a.get("account_type") not in types for a in chosen))
            or (
                key == "bank"
                and any(
                    a.get("account_type") not in {"asset_cash", "liability_current"}
                    for a in chosen
                )
            )
            or (not chosen and key != "income_tax")
        ):
            errors[key] = "invalid_account_mapping"
    if sets["revenue"] & sets["expenses"] or not sets["income_tax"] <= sets["expenses"]:
        errors["income_tax"] = "invalid_account_mapping"
    # PBT requires explicit, exhaustive income and expense account sets and an
    # explicit tax subset (including [] if none). Broad types alone are not enough.
    if not all(key in mappings for key in ("revenue", "expenses", "income_tax")):
        errors["income_tax"] = "pbt_mapping_missing"
    for key, types in (("revenue", INCOME_TYPES), ("expenses", EXPENSE_TYPES)):
        if {a["id"] for a in accounts if a.get("account_type") in types} - sets[key]:
            errors[key] = "incomplete_account_mapping"
    return sets, errors


def _ledger_metrics(
    ledger: dict,
    company: dict,
    config: dict,
    start: date,
    end: date,
    cutoff: date,
    currency: str,
    precision: int,
) -> dict:
    company_id = company["id"]
    sets, mapping_errors = _account_sets(ledger, company_id, config)
    configured_mappings = config.get("mappings", {})
    configured_mappings = (
        configured_mappings if isinstance(configured_mappings, dict) else {}
    )

    def mapping_basis(key: str) -> dict:
        return {
            "basis": "explicit_account_codes"
            if key in configured_mappings
            else "odoo_bank_journal_default_accounts"
            if key == "bank"
            else "odoo_account_type",
            "account_codes": sorted(
                a["code"]
                for a in ledger.get("accounts", [])
                if a.get("id") in sets[key] and _id(a.get("company_id")) == company_id
            ),
        }

    coverage = config.get("coverage", {})
    coverage = coverage if isinstance(coverage, dict) else {}
    covered_from, covered_to = (
        _day(coverage.get("ledger_from")),
        _day(coverage.get("ledger_through")),
    )
    public_coverage = {
        "requested_from": start.isoformat(),
        "requested_through": cutoff.isoformat(),
        "ledger_from": covered_from.isoformat() if covered_from else None,
        "ledger_through": covered_to.isoformat() if covered_to else None,
        "basis": "posted_company_currency_ledger",
    }
    errors = []
    if ledger.get("extraction_complete") is not True:
        errors.append("ledger_extraction_incomplete")
    if cutoff < start:
        errors.append("period_not_started")
    if coverage.get("classifications_complete") is not True:
        errors.append("opening_and_closing_classification_missing")
    imported, closing = (
        config.get("imported_opening_move_ids"),
        config.get("pnl_closing_move_ids"),
    )
    if any(
        not isinstance(v, list) or any(_id(i) != i or i is None for i in v)
        for v in (imported, closing)
    ):
        errors.append("invalid_move_classification")
        imported, closing = [], []
    imported, closing = set(imported), set(closing)
    if imported & closing:
        errors.append("conflicting_move_classification")
    rows = []
    known_accounts = {
        _id(a.get("id"))
        for a in ledger.get("accounts", [])
        if _id(a.get("company_id")) == company_id
    }
    known_types = (
        INCOME_TYPES
        | EXPENSE_TYPES
        | {
            "asset_receivable",
            "asset_cash",
            "asset_current",
            "asset_non_current",
            "asset_prepayments",
            "asset_fixed",
            "liability_payable",
            "liability_credit_card",
            "liability_current",
            "liability_non_current",
            "equity",
            "equity_unaffected",
            "off_balance",
        }
    )
    account_types = {
        a.get("id"): a.get("account_type") for a in ledger.get("accounts", [])
    }
    for row in ledger.get("entries", []):
        if _id(row.get("company_id")) != company_id:
            if _id(row.get("company_id")) is None:
                errors.append("ledger_company_scope_missing")
            continue
        day = _day(row.get("date"))
        account, move = _id(row.get("account_id")), _id(row.get("move_id"))
        debit, credit, balance = (
            _amount(row.get(k)) for k in ("debit", "credit", "balance")
        )
        if (
            not day
            or account not in known_accounts
            or move is None
            or balance is None
            or debit is None
            or credit is None
            or abs(debit - credit - balance) > Decimal("0.000001")
        ):
            errors.append("invalid_ledger_record")
            continue
        if account_types.get(account) not in known_types:
            errors.append("ledger_account_classification_missing")
        rows.append((day, account, move, balance))
    known_moves = {r[2] for r in rows}
    if not (imported | closing) <= known_moves:
        errors.append("classified_move_not_found")
    completeness = []
    if not covered_from or not covered_to:
        completeness.append("ledger_coverage_missing")
    elif covered_from > start or covered_to < cutoff:
        completeness.append("ledger_coverage_incomplete")
    if covered_from and covered_to and covered_to < covered_from:
        errors.append("invalid_ledger_coverage")
    result = {}
    for name in ("revenue", "expenses", "result_before_tax"):
        required = (
            ("revenue", "expenses", "income_tax")
            if name == "result_before_tax"
            else (name,)
        )
        reasons = errors + [mapping_errors[k] for k in required if k in mapping_errors]
        activity_view = config.get("period_basis") == "calendar_year_activity" and name in {"revenue", "expenses"}
        activity_warnings = []
        if activity_view and "opening_and_closing_classification_missing" in reasons:
            # Show the net movements actually recorded in these account types,
            # explicitly NOT a completed P&L. Malformed data still fails closed.
            reasons = [r for r in reasons if r != "opening_and_closing_classification_missing"]
            activity_warnings = ["opening_and_closing_classification_missing"]
        value = None
        if not reasons:

            def total(key: str) -> Decimal:
                return sum(
                    (
                        r[3]
                        for r in rows
                        if start <= r[0] <= cutoff
                        and r[1] in sets[key]
                        and r[2] not in imported | closing
                    ),
                    Decimal(0),
                )

            value = (
                -total("revenue")
                if name == "revenue"
                else total("expenses")
                if name == "expenses"
                else -total("revenue") - total("expenses") + total("income_tax")
            )
            if completeness and not any(
                start <= r[0] <= cutoff
                and r[1] in set().union(*(sets[k] for k in required))
                and r[2] not in imported | closing
                for r in rows
            ):
                value = None
                reasons.append("no_covered_ledger_records")
        result[name] = _metric(
            value,
            currency,
            "recorded_account_net_movements_not_final_performance"
            if activity_view
            else "posted_income_all"
            if name == "revenue"
            else "posted_expenses_including_income_tax"
            if name == "expenses"
            else "mapped_income_less_expenses_excluding_income_tax",
            reasons + completeness + activity_warnings,
            {
                **public_coverage,
                "account_mappings": {k: mapping_basis(k) for k in required},
            },
            precision,
        )
    opening = config.get("opening", {})
    opening = opening if isinstance(opening, dict) else {}
    anchor = _day(opening.get("date"))
    mode = opening.get("mode")
    bank_errors = errors + (
        [mapping_errors["bank"]] if "bank" in mapping_errors else []
    )
    if mode not in {"full_history", "opening_snapshot"} or not anchor or anchor > start:
        bank_errors.append("bank_opening_history_missing")
    if not covered_from or not anchor or covered_from > anchor:
        bank_errors.append("bank_opening_history_incomplete")
    if (
        mode == "full_history"
        and anchor
        and any(
            r[0] < anchor and r[1] in sets["bank"] and r[2] not in imported
            for r in rows
        )
    ):
        bank_errors.append("bank_history_origin_conflicts_with_records")
    anchor_ids = opening.get("move_ids", [])
    if not isinstance(anchor_ids, list) or any(
        _id(i) != i or i is None for i in anchor_ids
    ):
        bank_errors.append("invalid_opening_snapshot")
        anchor_ids = []
    anchor_ids = set(anchor_ids)
    if mode == "opening_snapshot" and (
        not anchor_ids
        or not anchor_ids <= imported
        or any(r[0] != anchor for r in rows if r[2] in anchor_ids)
        or not any(r[2] in anchor_ids and r[1] in sets["bank"] for r in rows)
    ):
        bank_errors.append("invalid_opening_snapshot")
    bank_coverage = {
        **public_coverage,
        "opening_basis": mode if mode in {"full_history", "opening_snapshot"} else None,
        "history_anchor": anchor.isoformat() if anchor else None,
        "account_mappings": {"bank": mapping_basis("bank")},
    }
    opening_value = closing_value = None
    if not bank_errors:
        base = sum(
            (
                r[3]
                for r in rows
                if mode == "opening_snapshot"
                and r[2] in anchor_ids
                and r[1] in sets["bank"]
            ),
            Decimal(0),
        )
        movements = [
            r
            for r in rows
            if r[1] in sets["bank"] and r[0] >= anchor and r[2] not in imported
        ]
        opening_value = base + sum(
            (r[3] for r in movements if r[0] < start), Decimal(0)
        )
        closing_value = opening_value + sum(
            (r[3] for r in movements if start <= r[0] <= cutoff), Decimal(0)
        )
    opening_errors = list(bank_errors)
    before_start = start - timedelta(days=1) if start > date.min else date.min
    if not covered_to or covered_to < before_start:
        opening_errors.append("bank_opening_history_incomplete")
        opening_value = None
    if not covered_to or covered_to < cutoff:
        bank_errors.append("bank_balance_coverage_incomplete")
        closing_value = None
    for name, value, reasons in (
        ("opening_bank_book_balance", opening_value, opening_errors),
        ("closing_bank_book_balance", closing_value, bank_errors),
        ("bank_book_balance", closing_value, bank_errors),
    ):
        result[name] = _metric(
            value,
            currency,
            "bank_book_not_statement",
            reasons,
            bank_coverage,
            precision,
        )
    return result


def _payroll_metrics(
    raw: dict, company_id: int, start: date, cutoff: date, currency: str, precision: int
) -> dict:
    reasons, total, employee_ids, intervals = [], Decimal(0), set(), []
    finalized = usable = drafts = 0
    scope_missing = False
    if raw.get("extraction_complete") is not True:
        reasons.append("payroll_extraction_incomplete")
    for slip in raw.get("payslips", []):
        if _id(slip.get("company_id")) != company_id:
            scope_missing |= _id(slip.get("company_id")) is None
            continue
        if slip.get("state") == "cancel":
            continue
        first, last = _day(slip.get("date_from")), _day(slip.get("date_to"))
        if not first or not last or first > last:
            reasons.append("invalid_payroll_dates")
            continue
        if last < start or first > cutoff:
            continue
        if first < start or last > cutoff:
            reasons.append("payroll_crosses_period_boundary")
            continue
        if not _is_finalized(slip):
            drafts += 1
            continue
        finalized += 1
        employee = _id(slip.get("employee_id"))
        if employee is not None:
            employee_ids.add(employee)
        else:
            reasons.append("payroll_employee_missing")
        try:
            snapshot = json.loads(slip.get("lu_snapshot") or "{}")
            employer, period = snapshot.get("employer", {}), snapshot.get("period", {})
            if employer.get("currency") != currency:
                reasons.append("payroll_snapshot_currency_missing_or_mismatched")
            if (
                period.get("from") != first.isoformat()
                or period.get("to") != last.isoformat()
            ):
                reasons.append("payroll_snapshot_period_missing_or_mismatched")
        except (ValueError, TypeError, AttributeError):
            reasons.append("invalid_payroll_snapshot")
        amounts = _result_amounts(slip)
        if amounts is None or abs(amounts["EMPLOYER_COST"]) >= Decimal("1e20"):
            reasons.append("payroll_amount_missing")
            continue
        total += _history_sign(slip) * amounts["EMPLOYER_COST"]
        usable += 1
        intervals.append({"date_from": first.isoformat(), "date_to": last.isoformat()})
    if scope_missing:
        reasons.append("payroll_company_scope_missing")
    if drafts:
        reasons.append("payroll_in_preparation")
    if not finalized:
        reasons.append("no_finalized_payroll_records")
    coverage = {
        "requested_from": start.isoformat(),
        "requested_through": cutoff.isoformat(),
        "finalized_payslips": finalized,
        "usable_payslips": usable,
        "draft_payslips": drafts,
        "recorded_intervals": sorted(
            {(i["date_from"], i["date_to"]) for i in intervals}
        ),
        "expected_payroll_completeness": "not_established",
    }
    # Available recorded totals are still partial-period accounting coverage:
    # existing records alone cannot prove all expected employees/months exist.
    partial = reasons + (
        ["expected_payroll_coverage_not_established"] if finalized else []
    )
    bad_cost = {
        "payroll_amount_missing",
        "payroll_company_scope_missing",
        "invalid_payroll_dates",
        "payroll_crosses_period_boundary",
        "payroll_extraction_incomplete",
        "payroll_snapshot_currency_missing_or_mismatched",
        "payroll_snapshot_period_missing_or_mismatched",
        "invalid_payroll_snapshot",
    }
    cost = total if finalized and not bad_cost.intersection(reasons) else None
    count_errors = {
        "payroll_company_scope_missing",
        "invalid_payroll_dates",
        "payroll_crosses_period_boundary",
        "payroll_extraction_incomplete",
        "payroll_snapshot_period_missing_or_mismatched",
        "invalid_payroll_snapshot",
        "payroll_employee_missing",
    }
    count = (
        len(employee_ids)
        if employee_ids and not count_errors.intersection(reasons)
        else None
    )
    return {
        "payroll_cost": _metric(
            cost,
            currency,
            "finalized_stored_employer_cost_signed",
            partial,
            coverage,
            precision,
        ),
        "employee_count": _metric(
            count,
            "employees",
            "unique_employees_on_finalized_payslips_in_period",
            partial,
            coverage,
        ),
    }


def build_financial_summary(
    ledger: dict, payroll: dict, policy: dict, company_profile: dict, generated_at: str,
    *, document_years: list[int] | None = None,
) -> dict:
    today = _day(generated_at[:10])
    if today is None:
        raise ValueError("Summary generation date is invalid")
    result = {
        "schema_version": 1,
        "generated_at": generated_at,
        "status": "unavailable",
        "reasons": [],
        "currency": None,
        "policy_sha256": policy.get("_sha256"),
        "periods": [],
    }
    if policy.get("_error"):
        result["reasons"] = [policy["_error"]]
        return result
    companies = ledger.get("companies", [])
    company_id = policy.get("company_id")
    if company_id is not None and _id(company_id) != company_id:
        result["reasons"] = ["company_scope_missing_or_ambiguous"]
        return result
    selected = (
        [c for c in companies if c.get("id") == company_id]
        if company_id is not None
        else companies
    )
    if len(selected) != 1:
        result["reasons"] = ["company_scope_missing_or_ambiguous"]
        return result
    company = selected[0]
    currencies = [
        c
        for c in ledger.get("currencies", [])
        if c.get("id") == _id(company.get("currency_id"))
    ]
    if len(currencies) != 1 or not isinstance(currencies[0].get("name"), str):
        result["reasons"] = ["company_currency_missing"]
        return result
    currency = currencies[0]["name"]
    precision = currencies[0].get("decimal_places")
    if (
        not isinstance(precision, int)
        or isinstance(precision, bool)
        or not 0 <= precision <= 6
    ):
        result["reasons"] = ["company_currency_precision_missing"]
        return result
    result["currency"] = currency
    periods, result["reasons"] = _periods(
        policy, company, company_profile, ledger, payroll, today
    )
    if document_years is not None and not set(result["reasons"]) - {"financial_periods_missing"}:
        # Browsing years are not assertions about historical statutory periods.
        # Fill gaps with explicitly provisional calendar-activity views, leaving
        # actual fiscal periods and their accounting controls intact.
        years = {y for y in document_years if type(y) is int and 1900 <= y <= 2200}
        for row in ledger.get("entries", []):
            day = _day(row.get("date"))
            if day and _id(row.get("company_id")) == company["id"] and 1900 <= day.year <= 2200:
                years.add(day.year)
        for slip in payroll.get("payslips", []):
            if _id(slip.get("company_id")) == company["id"]:
                for field in ("date_from", "date_to"):
                    day = _day(slip.get(field))
                    if day and 1900 <= day.year <= 2200:
                        years.add(day.year)
        if years:
            first, last = min(years), max(max(years), today.year)
            if last - first >= 100:
                result["reasons"].append("activity_year_range_exceeds_limit")
            else:
                for year in range(first, last + 1):
                    start, end = f"{year}-01-01", f"{year}-12-31"
                    if any(p["date_from"] <= end and p["date_to"] >= start for p in periods):
                        continue
                    periods.append({
                        "date_from": start, "date_to": end,
                        "period_basis": "calendar_year_activity",
                        "imported_opening_move_ids": [], "pnl_closing_move_ids": [],
                    })
                if periods:
                    result["reasons"] = [r for r in result["reasons"] if r != "financial_periods_missing"]
        periods.sort(key=lambda p: p["date_from"])
    for config in reversed(periods):
        start, end = _day(config["date_from"]), _day(config["date_to"])
        cutoff = min(today, end)
        with localcontext() as context:
            context.prec = 50
            metrics = _ledger_metrics(
                ledger, company, config, start, end, cutoff, currency, precision
            )
            metrics.update(
                _payroll_metrics(
                    payroll, company["id"], start, cutoff, currency, precision
                )
            )
        if config.get("period_basis") == "calendar_year_activity":
            for metric in metrics.values():
                metric["reasons"] = sorted(set(metric["reasons"] + ["financial_year_dates_unconfirmed"]))
                if metric["value"] is not None:
                    metric["status"] = "partial"
        result["periods"].append(
            {
                "key": f"{start.isoformat()}_{end.isoformat()}",
                "date_from": start.isoformat(),
                "date_to": end.isoformat(),
                "as_of": cutoff.isoformat(),
                "to_date": today < end,
                "metrics": metrics,
                "period_basis": config.get(
                    "period_basis", "workspace_company_financial_period"
                ),
            }
        )
    statuses = [m["status"] for p in result["periods"] for m in p["metrics"].values()]
    if statuses:
        result["status"] = (
            "available"
            if all(s == "available" for s in statuses)
            else (
                "partial"
                if any(s != "unavailable" for s in statuses)
                else "unavailable"
            )
        )
    return result
