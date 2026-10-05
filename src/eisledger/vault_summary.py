"""Display projection of native Odoo financial overviews; no accounting arithmetic."""
from __future__ import annotations

from copy import deepcopy
from typing import Any

METRICS = ("revenue", "expenses", "result_before_tax", "bank_book_balance",
           "opening_bank_book_balance", "closing_bank_book_balance", "payroll_cost", "employee_count")


def _id(value):
    value = value[0] if isinstance(value, (list, tuple)) and value else value
    return value if type(value) is int and value > 0 else None


def read_summary_metadata(client: Any) -> dict:
    """Use actual installed fields; Community installations may lack fiscal fields."""
    fields = client.execute_kw(
        "res.company", "fields_get", [], {"attributes": ["type"]}
    )
    from .company import ODOO_COMPANY_FIELDS
    selected = ["currency_id"] + [key for key in ODOO_COMPANY_FIELDS if key in fields]
    companies = client.execute_kw(
        "res.company", "search_read", [[]], {"fields": selected, "limit": 1001}
    )
    if len(companies) > 1000:
        raise ValueError("Summary company projection exceeds the safe bound")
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
    return {
        "companies": companies,
        "company_fields": selected,
        "currencies": currencies,
    }


def project_financial_summary(payload: Any, generated_at: str) -> dict:
    """Keep native values/rounding/coverage intact. Never fall back to local sums."""
    if payload is None:
        return {"schema_version": 1, "generated_at": generated_at, "status": "unavailable",
                "reasons": ["odoo_financial_summary_unavailable"], "currency": None, "periods": []}
    if not isinstance(payload, dict) or type(payload.get("schema_version")) is not int or payload.get("schema_version") != 1:
        raise ValueError("Unsupported native financial summary schema")
    if payload.get("provider") != "eisledger.accounting.financial.summary":
        raise ValueError("Financial summary must come from the native Odoo method")
    if payload.get("status") not in {"available", "partial", "unavailable"}:
        raise ValueError("Invalid native financial summary status")
    periods = payload.get("periods")
    if not isinstance(periods, list) or len(periods) > 100:
        raise ValueError("Invalid native financial summary periods")
    for period in periods:
        if (not isinstance(period, dict) or not isinstance(period.get("metrics"), dict)
                or set(period["metrics"]) != set(METRICS)):
            raise ValueError("Incomplete native financial summary metrics")
        for metric in period["metrics"].values():
            if (not isinstance(metric, dict) or metric.get("status") not in {"available", "partial", "unavailable"}
                    or metric.get("value") is not None and not isinstance(metric["value"], str)):
                raise ValueError("Invalid native financial summary metric")
    return deepcopy(payload)
