from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP


CENT = Decimal("0.01")


BALANCE_LAYOUT = (
    ("101", "Subscribed capital not paid", "capital_unpaid"),
    ("107", "Formation expenses", "formation"),
    ("109", "Fixed assets", "fixed_assets"),
    ("111", "Intangible fixed assets", "intangible"),
    ("125", "Tangible fixed assets", "tangible"),
    ("135", "Financial fixed assets", "financial_fixed"),
    ("151", "Current assets", "current_assets"),
    ("153", "Stocks", "stocks"),
    ("163", "Receivables", "receivables"),
    ("203", "Receivables due within one year", "receivables_current"),
    ("205", "Receivables due after one year", "receivables_noncurrent"),
    ("189", "Transferable securities", "securities"),
    ("197", "Cash at bank and in hand", "cash"),
    ("199", "Prepayments", "prepayments"),
    ("201", "TOTAL ASSETS", "total_assets"),
    ("301", "Capital and reserves", "equity"),
    ("303", "Subscribed capital", "capital"),
    ("305", "Share premium", "share_premium"),
    ("307", "Revaluation reserve", "revaluation"),
    ("309", "Reserves", "reserves"),
    ("319", "Profit or loss brought forward", "retained_result"),
    ("321", "Profit or loss for the financial year", "current_result"),
    ("323", "Interim dividends", "interim_dividends"),
    ("325", "Capital investment subsidies", "capital_subsidies"),
    ("331", "Provisions", "provisions"),
    ("435", "Creditors", "creditors"),
    ("453", "Creditors due within one year", "creditors_current"),
    ("455", "Creditors due after one year", "creditors_noncurrent"),
    ("403", "Deferred income", "deferred_income"),
    ("405", "TOTAL EQUITY AND LIABILITIES", "total_equity_liabilities"),
)

PNL_LAYOUT = (
    ("651", "Gross profit or loss", "gross_result"),
    ("605", "Staff costs", "staff_costs"),
    ("657", "Value adjustments", "value_adjustments"),
    ("621", "Other operating expenses", "other_operating_expenses"),
    ("727", "Other interest and financial income", "financial_income"),
    ("627", "Interest and other financial expenses", "financial_expenses"),
    ("635", "Tax on profit or loss", "income_taxes"),
    ("667", "Profit or loss after income taxes", "result_after_tax"),
    ("637", "Other taxes", "other_taxes"),
    ("669", "PROFIT OR LOSS FOR THE FINANCIAL YEAR", "result"),
)


def _money(value) -> Decimal:
    return Decimal(str(value or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


def _prefix(code: str, *prefixes: str) -> bool:
    return any(code.startswith(prefix) for prefix in prefixes)


def _pnl(values: list[dict], amount_key: str) -> dict[str, Decimal]:
    def signed(*prefixes):
        return -sum(
            (_money(item[amount_key]) for item in values if _prefix(item["code"], *prefixes)),
            Decimal("0.00"),
        )

    result = {
        "gross_result": signed("60", "61", "70", "71", "72", "73", "74"),
        "staff_costs": signed("62"),
        "value_adjustments": signed("63"),
        "other_operating_expenses": signed("64"),
        "financial_income": signed("75", "76"),
        "financial_expenses": signed("65", "66"),
        "income_taxes": signed("67"),
        "other_taxes": signed("68"),
    }
    result["result_after_tax"] = sum(
        (result[key] for key in result if key != "other_taxes"), Decimal("0.00")
    ).quantize(CENT)
    result["result"] = (result["result_after_tax"] + result["other_taxes"]).quantize(CENT)
    return result


def _balance(values: list[dict], amount_key: str, pnl: dict[str, Decimal]) -> tuple[dict, list[str]]:
    totals = {key: Decimal("0.00") for _field, _label, key in BALANCE_LAYOUT}
    unsupported = []

    for item in values:
        code = item["code"]
        amount = _money(item[amount_key])
        if not amount or _prefix(code, "6", "7"):
            continue

        # Equity and fixed-asset categories must be netted by PCN code family.
        # Debit balances reduce equity; credit balances reduce fixed assets.
        if _prefix(code, "10") and code not in {"102000", "103000"}:
            totals["capital"] -= amount
            continue
        if _prefix(code, "11"):
            totals["share_premium"] -= amount
            continue
        if _prefix(code, "12"):
            totals["revaluation"] -= amount
            continue
        if _prefix(code, "13"):
            totals["reserves"] -= amount
            continue
        if _prefix(code, "141"):
            totals["retained_result"] -= amount
            continue
        if _prefix(code, "142"):
            totals["current_result"] -= amount
            continue
        if _prefix(code, "15"):
            totals["interim_dividends"] -= amount
            continue
        if _prefix(code, "16"):
            totals["capital_subsidies"] -= amount
            continue
        if code in {"102000", "103000"}:
            totals["capital_unpaid"] += amount
            continue
        if _prefix(code, "20"):
            totals["formation"] += amount
            continue
        if _prefix(code, "21"):
            totals["intangible"] += amount
            continue
        if _prefix(code, "22"):
            totals["tangible"] += amount
            continue
        if _prefix(code, "23"):
            totals["financial_fixed"] += amount
            continue
        if _prefix(code, "3"):
            totals["stocks"] += amount
            continue
        if _prefix(code, "18"):
            totals["provisions"] -= amount
            continue
        if _prefix(code, "48"):
            if amount > 0:
                totals["prepayments"] += amount
            else:
                totals["deferred_income"] -= amount
            continue

        if amount > 0:
            if _prefix(code, "4"):
                totals["receivables"] += amount
            elif _prefix(code, "50"):
                totals["securities"] += amount
            elif _prefix(code, "51", "52", "53", "54", "55", "56", "57", "58"):
                totals["cash"] += amount
            else:
                unsupported.append(f"unmapped debit balance {code}: {amount}")
            continue

        credit = -amount
        if _prefix(code, "10"):
            totals["capital"] += credit
        elif _prefix(code, "11"):
            totals["share_premium"] += credit
        elif _prefix(code, "12"):
            totals["revaluation"] += credit
        elif _prefix(code, "13"):
            totals["reserves"] += credit
        elif _prefix(code, "141"):
            totals["retained_result"] += credit
        elif _prefix(code, "142"):
            totals["current_result"] += credit
        elif _prefix(code, "15"):
            totals["interim_dividends"] -= credit
        elif _prefix(code, "16"):
            totals["capital_subsidies"] += credit
        elif item.get("account_type") == "liability_non_current" or _prefix(code, "19", "432", "4422", "4522", "472"):
            totals["creditors_noncurrent"] += credit
        elif _prefix(code, "4", "5") or item.get("account_type", "").startswith("liability"):
            totals["creditors_current"] += credit
        else:
            unsupported.append(f"unmapped credit balance {code}: {credit}")

    if not totals["current_result"]:
        totals["current_result"] = pnl["result"]
    totals["fixed_assets"] = totals["intangible"] + totals["tangible"] + totals["financial_fixed"]
    totals["receivables_current"] = totals["receivables"]
    totals["receivables_noncurrent"] = Decimal("0.00")
    totals["current_assets"] = (
        totals["stocks"] + totals["receivables"] + totals["securities"] + totals["cash"]
    )
    totals["total_assets"] = (
        totals["capital_unpaid"]
        + totals["formation"]
        + totals["fixed_assets"]
        + totals["current_assets"]
        + totals["prepayments"]
    )
    totals["equity"] = sum(
        (
            totals[key]
            for key in (
                "capital", "share_premium", "revaluation", "reserves", "retained_result",
                "current_result", "interim_dividends", "capital_subsidies",
            )
        ),
        Decimal("0.00"),
    )
    totals["creditors"] = totals["creditors_current"] + totals["creditors_noncurrent"]
    totals["total_equity_liabilities"] = (
        totals["equity"] + totals["provisions"] + totals["creditors"] + totals["deferred_income"]
    )
    return {key: _money(value) for key, value in totals.items()}, unsupported


def prepare_annual_profile(accounts: list[dict]) -> dict:
    values = [
        {
            **item,
            "current": _money(item.get("current")),
            "previous": _money(item.get("previous")),
        }
        for item in accounts
    ]
    current_pnl = _pnl(values, "current")
    previous_pnl = _pnl(values, "previous")
    current_balance, current_unsupported = _balance(values, "current", current_pnl)
    previous_balance, previous_unsupported = _balance(values, "previous", previous_pnl)

    errors = current_unsupported + [f"previous period: {item}" for item in previous_unsupported]
    for label, balance in (("current", current_balance), ("previous", previous_balance)):
        difference = _money(balance["total_assets"] - balance["total_equity_liabilities"])
        if difference:
            errors.append(f"{label} balance sheet differs by {difference}")

    debit = sum((_money(item["current"]) for item in values if item["current"] > 0), Decimal("0.00"))
    credit = sum((-_money(item["current"]) for item in values if item["current"] < 0), Decimal("0.00"))
    if _money(debit - credit):
        errors.append(f"current PCN debit/credit differs by {_money(debit - credit)}")

    return {
        "pcn": sorted(
            (item for item in values if item["current"] or item["previous"]),
            key=lambda item: item["code"],
        ),
        "balance": [
            {
                "field_id": field_id,
                "label": label,
                "current": current_balance[key],
                "previous": previous_balance[key],
            }
            for field_id, label, key in BALANCE_LAYOUT
        ],
        "pnl": [
            {
                "field_id": field_id,
                "label": label,
                "current": current_pnl[key],
                "previous": previous_pnl[key],
            }
            for field_id, label, key in PNL_LAYOUT
        ],
        "errors": errors,
        "pcn_debit": _money(debit),
        "pcn_credit": _money(credit),
    }
