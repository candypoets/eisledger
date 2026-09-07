"""Orchestrator-side payroll projection for the client vault.

Reads finalized Luxembourg payroll records from the tenant's Odoo database
(read-only, tenant-bound) and reduces them to a small, display-safe payload.
Amounts are Decimal sums of the immutable ``lu_statutory_result`` snapshots the
payroll engine stored at finalization time; the vault never recomputes payroll
and never estimates employer cost. Corrections follow the engine's own history
sign convention: a reversal or credit note contributes its stored amounts with a
negative sign, so a reversed original and its replacement net to the replacement
value without discarding anything.

The payload contains only display fields: no matricules, no bank or tax
identifiers, no raw snapshots, and no workspace paths. Unknown amounts stay
null; they are never rendered as zero. Payment, filing, and submission claims
are out of scope: the strongest state this projection can assert is "prepared".
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Protocol

from .config import Settings
from .odoo import OdooClient, OdooCredentials

MAX_PAYROLL_PAYSLIP_PROJECTIONS = 20000
MAX_PAYROLL_CONTRACT_PROJECTIONS = 10000
MAX_PAYROLL_EMPLOYEE_PROJECTIONS = 5000
MAX_PAYROLL_EXPORT_PROJECTIONS = 10000

CENT = Decimal("0.01")
_YEAR_RE = re.compile(r"^\d{4}$")
_PAYSLIP_BASE_FIELDS = [
    "company_id",
    "employee_id",
    "contract_id",
    "date_from",
    "date_to",
    "state",
    "credit_note",
    "number",
    "name",
]
_PAYSLIP_LU_FIELDS = [
    "lu_snapshot",
    "lu_correction_kind",
    "lu_correction_of_id",
    "lu_history_locked",
    "lu_statutory_result",
]
_CONTRACT_BASE_FIELDS = ["employee_id", "date_start", "date_end", "state", "wage"]
_CONTRACT_LU_FIELDS = ["lu_standard_monthly_hours"]
_DECLARATION_PREPARED_STATES = {"prepared", "reviewed"}


class PayrollProjectionSource(Protocol):
    def read(self, tenant: dict[str, Any]) -> dict[str, Any]: ...


def _empty_payroll(source: str, module_available: bool) -> dict[str, Any]:
    return {
        "source": source,
        "module_available": module_available,
        "payslips": [],
        "contracts": [],
        "employees": [],
        "exports": [],
        "currency": None,
    }


class MockPayrollProjectionSource:
    """Honest empty payroll projection when Odoo is mocked."""

    def read(self, tenant: dict[str, Any]) -> dict[str, Any]:
        return _empty_payroll("mock", module_available=False)


class OdooPayrollProjectionSource:
    """Read-only, tenant-bound payroll extraction used only by the orchestrator."""

    def __init__(self, settings: Settings):
        self.settings = settings

    def read(self, tenant: dict[str, Any]) -> dict[str, Any]:
        credentials = OdooCredentials.from_file(
            self.settings.data_root
            / "secrets"
            / "tenants"
            / tenant["id"]
            / "odoo.json",
            expected_tenant_id=tenant["id"],
            expected_database=tenant["odoo_database"],
        )
        client = OdooClient(credentials)
        payroll_model_count = client.execute_kw(
            "ir.model", "search_count", [[["model", "=", "hr.payslip"]]]
        )
        if not payroll_model_count:
            return _empty_payroll("odoo", module_available=False)
        lu_engine_count = client.execute_kw(
            "ir.model",
            "search_count",
            [[["model", "=", "eisledger.lu.payroll.export"]]],
        )
        lu_fields = bool(lu_engine_count)

        payslip_fields = list(_PAYSLIP_BASE_FIELDS)
        if lu_fields:
            payslip_fields.extend(_PAYSLIP_LU_FIELDS)
        payslip_count = client.execute_kw("hr.payslip", "search_count", [[]])
        if payslip_count > MAX_PAYROLL_PAYSLIP_PROJECTIONS:
            raise ValueError("Payroll projection exceeds the payslip bound")
        payslips = client.execute_kw(
            "hr.payslip",
            "search_read",
            [[]],
            {
                "fields": payslip_fields,
                "order": "date_to,id",
                "limit": MAX_PAYROLL_PAYSLIP_PROJECTIONS,
            },
        )

        contract_fields = list(_CONTRACT_BASE_FIELDS)
        if lu_fields:
            contract_fields.extend(_CONTRACT_LU_FIELDS)
        contract_count = client.execute_kw(
            "hr.contract", "search_count", [[["state", "in", ["open", "close"]]]]
        )
        if contract_count > MAX_PAYROLL_CONTRACT_PROJECTIONS:
            raise ValueError("Payroll projection exceeds the contract bound")
        contracts = client.execute_kw(
            "hr.contract",
            "search_read",
            [[["state", "in", ["open", "close"]]]],
            {
                "fields": contract_fields,
                "order": "date_start,id",
                "limit": MAX_PAYROLL_CONTRACT_PROJECTIONS,
            },
        )

        employee_ids = sorted(
            {
                int(value[0])
                for record in [*payslips, *contracts]
                for value in [record.get("employee_id") or [None, None]]
                if value[0]
            }
        )
        if len(employee_ids) > MAX_PAYROLL_EMPLOYEE_PROJECTIONS:
            raise ValueError("Payroll projection exceeds the employee bound")
        employees = (
            client.execute_kw(
                "hr.employee",
                "read",
                [employee_ids],
                {"fields": ["name", "job_id"]},
            )
            if employee_ids
            else []
        )

        exports: list[dict[str, Any]] = []
        if lu_fields:
            export_count = client.execute_kw(
                "eisledger.lu.payroll.export",
                "search_count",
                [[["export_type", "=", "DECSAL"]]],
            )
            if export_count > MAX_PAYROLL_EXPORT_PROJECTIONS:
                raise ValueError("Payroll projection exceeds the export bound")
            exports = client.execute_kw(
                "eisledger.lu.payroll.export",
                "search_read",
                [[["export_type", "=", "DECSAL"]]],
                {
                    "fields": [
                        "export_type",
                        "state",
                        "date_from",
                        "date_to",
                        "superseded_by_id",
                    ],
                    "order": "id",
                    "limit": MAX_PAYROLL_EXPORT_PROJECTIONS,
                },
            )

        currency = None
        companies = client.execute_kw(
            "res.company",
            "search_read",
            [[]],
            {"fields": ["currency_id"], "limit": 2},
        )
        if len(companies) == 1:
            currency_value = companies[0].get("currency_id") or [None, None]
            currency = currency_value[1] or None

        return {
            "source": "odoo",
            "module_available": True,
            "payslips": payslips,
            "contracts": contracts,
            "employees": employees,
            "exports": exports,
            "currency": currency,
            "extraction_complete": len(payslips) == payslip_count,
        }


def _decimal(value: Any) -> Decimal | None:
    """Parse an Odoo JSON amount exactly; None when missing or malformed."""
    if value is None or isinstance(value, bool):
        return None
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return amount if amount.is_finite() else None


def _money_text(value: Decimal | None) -> str | None:
    if value is None:
        return None
    return str(value.quantize(CENT))


def _display_name(name: Any) -> str:
    """First name plus surname initial; the vault never shows full legal names."""
    parts = str(name or "").split()
    if not parts:
        return "Employee"
    if len(parts) == 1:
        return parts[0]
    return f"{parts[0]} {parts[-1][0]}."


def _parse_date(value: Any) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.strptime(value[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _month_key(day: date) -> str:
    return f"{day.year:04d}-{day.month:02d}"


def _history_sign(slip: dict[str, Any]) -> Decimal:
    """Mirror of hr.payslip._lu_history_sign in the payroll engine."""
    if slip.get("credit_note") or slip.get("lu_correction_kind") == "reversal":
        return Decimal("-1")
    return Decimal("1")


def _is_finalized(slip: dict[str, Any]) -> bool:
    if slip.get("state") != "done":
        return False
    # When the Luxembourg engine fields are present, finalization requires the
    # immutable history lock; without the engine, "done" is the finalized state.
    if "lu_history_locked" in slip:
        return bool(slip.get("lu_history_locked"))
    return True


def _result_amounts(slip: dict[str, Any]) -> dict[str, Decimal] | None:
    raw = slip.get("lu_statutory_result")
    if not raw or not isinstance(raw, str):
        return None
    try:
        result = json.loads(raw)
    except ValueError:
        return None
    amounts = result.get("amounts") if isinstance(result, dict) else None
    if not isinstance(amounts, dict):
        return None
    parsed = {
        key: _decimal(amounts.get(key)) for key in ("GROSS", "NET", "EMPLOYER_COST")
    }
    if any(value is None for value in parsed.values()):
        return None
    return parsed  # type: ignore[return-value]


def _contract_overlap_days(contract: dict[str, Any], year: int) -> int:
    start = _parse_date(contract.get("date_start"))
    if start is None:
        return 0
    end = _parse_date(contract.get("date_end")) or date(year, 12, 31)
    window_start = max(start, date(year, 1, 1))
    window_end = min(end, date(year, 12, 31))
    return (window_end - window_start).days + 1 if window_end >= window_start else 0


def _build_roster(
    year: int,
    contracts: list[dict[str, Any]],
    employees: dict[int, dict[str, Any]],
    employee_ids: set[int],
) -> list[dict[str, Any]]:
    roster = []
    for employee_id in sorted(employee_ids):
        employee = employees.get(employee_id) or {}
        best: dict[str, Any] | None = None
        best_key: tuple[int, str] | None = None
        for contract in contracts:
            holder = contract.get("employee_id") or [None, None]
            if holder[0] != employee_id:
                continue
            overlap = _contract_overlap_days(contract, year)
            if overlap <= 0:
                continue
            key = (overlap, str(contract.get("date_start") or ""))
            if best_key is None or key > best_key:
                best, best_key = contract, key
        job_value = employee.get("job_id") or [None, None]
        entry: dict[str, Any] = {
            "name": _display_name(employee.get("name")),
            "role": str(job_value[1]) if job_value[1] else None,
            "monthly_hours": None,
            "gross_monthly": None,
        }
        if best is not None:
            hours = best.get("lu_standard_monthly_hours")
            if isinstance(hours, (int, float)) and not isinstance(hours, bool):
                entry["monthly_hours"] = round(float(hours), 2)
            wage = _decimal(best.get("wage"))
            if wage is not None:
                entry["gross_monthly"] = _money_text(wage)
        roster.append(entry)
    roster.sort(key=lambda item: item["name"])
    return roster


def _declaration_periods(exports: list[dict[str, Any]]) -> set[str]:
    """Monthly periods with a current prepared DECSAL declaration artifact.

    "reviewed" is an internal review mark, not a submission; superseded exports
    make no current claim. Nothing here asserts authority filing.
    """
    periods: set[str] = set()
    for export in exports:
        if export.get("export_type") != "DECSAL":
            continue
        if export.get("state") not in _DECLARATION_PREPARED_STATES:
            continue
        if export.get("superseded_by_id"):
            continue
        start = _parse_date(export.get("date_from"))
        end = _parse_date(export.get("date_to"))
        if start is None or end is None:
            continue
        if (start.year, start.month) != (end.year, end.month):
            continue
        periods.add(_month_key(end))
    return periods


def build_payroll_view(
    raw: dict[str, Any],
    documents: list[dict[str, Any]],
    generated_at: str,
) -> dict[str, Any]:
    """Reduce raw payroll records plus published documents to the vault view."""
    current_year = int(str(generated_at)[:4]) if _YEAR_RE.match(str(generated_at)[:4]) else 0

    employees: dict[int, dict[str, Any]] = {}
    for employee in raw.get("employees", []):
        if isinstance(employee, dict) and employee.get("id") is not None:
            employees[int(employee["id"])] = employee

    contracts = [
        contract
        for contract in raw.get("contracts", [])
        if isinstance(contract, dict) and contract.get("state") in {"open", "close"}
    ]

    declarations = _declaration_periods(
        [item for item in raw.get("exports", []) if isinstance(item, dict)]
    )

    # Signed accumulation over finalized payslips. Drafts stay visible as
    # "in preparation" counts; cancelled payslips never finalized and are
    # excluded from every figure.
    months: dict[str, dict[str, Any]] = {}
    for slip in raw.get("payslips", []):
        if not isinstance(slip, dict):
            continue
        if slip.get("state") == "cancel":
            continue
        period_end = _parse_date(slip.get("date_to"))
        if period_end is None:
            continue
        key = _month_key(period_end)
        bucket = months.setdefault(
            key,
            {
                "payslips": 0,
                "in_preparation": 0,
                "gross": Decimal("0"),
                "net": Decimal("0"),
                "employer_cost": Decimal("0"),
                "amounts_complete": True,
                "correction": False,
                "employees": set(),
            },
        )
        if not _is_finalized(slip):
            bucket["in_preparation"] += 1
            continue
        amounts = _result_amounts(slip)
        if amounts is None:
            # A finalized payslip without parseable stored amounts makes the
            # month's totals unknown; they must render as unavailable, not zero.
            bucket["amounts_complete"] = False
        sign = _history_sign(slip)
        bucket["payslips"] += 1
        if amounts is not None:
            bucket["gross"] += sign * amounts["GROSS"]
            bucket["net"] += sign * amounts["NET"]
            bucket["employer_cost"] += sign * amounts["EMPLOYER_COST"]
        if slip.get("credit_note") or slip.get("lu_correction_kind"):
            bucket["correction"] = True
        employee_value = slip.get("employee_id") or [None, None]
        if employee_value[0]:
            bucket["employees"].add(int(employee_value[0]))

    payroll_documents = [
        item
        for item in documents
        if isinstance(item, dict) and item.get("category") == "payroll_social"
    ]
    documents_by_period: dict[tuple[str, str], list[dict[str, Any]]] = {}
    documents_by_year: dict[str, list[dict[str, Any]]] = {}
    for item in payroll_documents:
        handle = item.get("handle")
        if not isinstance(handle, str):
            continue
        year = item.get("year")
        if not isinstance(year, int):
            continue
        year_key = f"{year:04d}"
        reference = {"handle": handle, "title": str(item.get("title") or "Document")}
        period = item.get("period")
        if period == "annual" or (
            isinstance(period, str) and re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", period)
        ):
            documents_by_period.setdefault((year_key, period), []).append(reference)
        else:
            documents_by_year.setdefault(year_key, []).append(reference)

    year_keys = sorted(
        {key[:4] for key in months}
        | {f"{item['year']:04d}" for item in payroll_documents if isinstance(item.get("year"), int)}
        | {key[:4] for key in declarations},
        reverse=True,
    )

    per_year: dict[str, Any] = {}
    for year_key in year_keys:
        year = int(year_key)
        year_months = []
        for key in sorted((key for key in months if key.startswith(year_key)), reverse=True):
            bucket = months[key]
            # Amounts exist only when finalized payslips contribute and every
            # one of them parsed; a drafts-only month is unknown, not zero.
            has_amounts = bucket["payslips"] > 0 and bucket["amounts_complete"]
            year_months.append(
                {
                    "period": key,
                    "month": int(key[5:7]),
                    "payslips": bucket["payslips"],
                    "in_preparation": bucket["in_preparation"],
                    "gross": _money_text(bucket["gross"]) if has_amounts else None,
                    "net": _money_text(bucket["net"]) if has_amounts else None,
                    "employer_cost": (
                        _money_text(bucket["employer_cost"]) if has_amounts else None
                    ),
                    "amounts_complete": bucket["amounts_complete"],
                    "correction": bucket["correction"],
                    "declaration_prepared": key in declarations,
                    "documents": documents_by_period.get((year_key, key), []),
                }
            )
        quarters = []
        for quarter in (4, 3, 2, 1):
            members = [
                item for item in year_months if (item["month"] - 1) // 3 + 1 == quarter
            ]
            if not members:
                continue
            has_amounts = (
                all(item["amounts_complete"] for item in members)
                and sum(item["payslips"] for item in members) > 0
            )

            def _quarter_sum(key: str) -> str | None:
                if not has_amounts:
                    return None
                return _money_text(
                    sum(
                        (Decimal(item[key]) for item in members if item[key] is not None),
                        Decimal("0"),
                    )
                )

            paid_months = [item for item in members if item["payslips"] > 0]
            quarters.append(
                {
                    "quarter": quarter,
                    "payslips": sum(item["payslips"] for item in members),
                    "in_preparation": sum(item["in_preparation"] for item in members),
                    "gross": _quarter_sum("gross"),
                    "net": _quarter_sum("net"),
                    "employer_cost": _quarter_sum("employer_cost"),
                    "amounts_complete": all(
                        item["amounts_complete"] for item in members
                    ),
                    "correction": any(item["correction"] for item in members),
                    "declaration_prepared": bool(paid_months)
                    and all(item["declaration_prepared"] for item in paid_months),
                    "documents": [
                        reference for item in members for reference in item["documents"]
                    ],
                }
            )
        complete_year = all(item["amounts_complete"] for item in year_months)
        finalized_employees = {
            employee
            for key, bucket in months.items()
            if key.startswith(year_key)
            for employee in bucket["employees"]
        }
        contracted = {
            int((contract.get("employee_id") or [None, None])[0])
            for contract in contracts
            if (contract.get("employee_id") or [None, None])[0]
            and _contract_overlap_days(contract, year) > 0
        }
        roster = _build_roster(
            year, contracts, employees, finalized_employees | contracted
        )
        # Totals exist only when at least one finalized payslip contributes and
        # every finalized payslip had parseable amounts; otherwise they stay
        # null rather than presenting partial or zero sums as real totals.
        has_totals = complete_year and any(item["payslips"] for item in year_months)

        def _year_sum(key: str) -> str | None:
            if not has_totals:
                return None
            return _money_text(
                sum(
                    (
                        Decimal(item[key])
                        for item in year_months
                        if item[key] is not None
                    ),
                    Decimal("0"),
                )
            )

        totals = {
            "gross": _year_sum("gross"),
            "net": _year_sum("net"),
            "employer_cost": _year_sum("employer_cost"),
            "amounts_complete": complete_year,
        }
        per_year[year_key] = {
            "roster": roster,
            "months": year_months,
            "quarters": quarters,
            "totals": totals,
            "annual_documents": documents_by_period.get((year_key, "annual"), []),
            "documents": documents_by_year.get(year_key, []),
        }

    metric = None
    for year_key in year_keys:
        year_view = per_year[year_key]
        if not year_view["months"]:
            continue
        if year_view["totals"]["employer_cost"] is None:
            continue
        metric = {
            "year": year_key,
            "to_date": int(year_key) == current_year,
            "employer_cost": year_view["totals"]["employer_cost"],
            "employees": len(year_view["roster"]),
            "currency": raw.get("currency") if isinstance(raw.get("currency"), str) else None,
        }
        break

    return {
        "generated_at": generated_at,
        "status": "available" if year_keys else "not_available",
        "source": raw.get("source", "unknown"),
        "currency": raw.get("currency") if isinstance(raw.get("currency"), str) else None,
        "current_year": current_year,
        "years": year_keys,
        "metric": metric,
        "per_year": per_year,
    }
