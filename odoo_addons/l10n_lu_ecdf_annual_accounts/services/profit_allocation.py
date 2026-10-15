"""Annual profit allocation and dividend for one approved financial year.

Pure calculation owned by this module: the agent supplies the agreed gross
dividend, the shareholders and their units; everything else is derived here
from the approved annual accounts.

- Legal reserve: at least one twentieth of the year's net profit, after
  absorbing losses brought forward, until the reserve reaches one tenth of the
  subscribed capital (law of 10 August 1915, art. 461-1). Rounded up to the cent
  so the allocation is never below the minimum.
- Available for distribution: the year's result, results brought forward and
  reserves available for distribution (PCN 1381), less the legal reserve
  allocation. Legal, own-share, statutory and other unavailable reserves (131,
  132, 133, 1382) are never distributed.
- Withholding tax on dividends: 15% of the gross dividend per shareholder unless
  an evidenced exemption applies (LIR art. 146-147). A gross-up borne by the
  company is not supported.
- Interim dividends already paid are not supported in an annual decision.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, ROUND_UP, Decimal

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
LEGAL_RESERVE_SHARE = Decimal("0.05")
LEGAL_RESERVE_CAP = Decimal("0.10")
WITHHOLDING_RATE = Decimal("0.15")

LEGAL_RESERVE = ("131",)
FREE_RESERVES = ("1381",)
UNAVAILABLE_RESERVES = ("132", "133", "1382")


def _money(value) -> Decimal:
    return Decimal(str(value or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


def _credit(pcn: dict[str, Decimal], prefixes) -> Decimal:
    """Credit balance of the accounts under the prefixes (PCN balances are debit-positive)."""
    return -sum((_money(v) for code, v in pcn.items() if code.startswith(prefixes)), ZERO)


def _split(total: Decimal, shareholders: list[dict]) -> list[Decimal]:
    units = sum(item["units"] for item in shareholders)
    parts = [(total * item["units"] / units).quantize(CENT, rounding=ROUND_HALF_UP) for item in shareholders]
    # Rounding difference goes to the largest holding (first on ties) so the parts add up.
    largest = max(range(len(shareholders)), key=lambda i: (shareholders[i]["units"], -i))
    parts[largest] += total - sum(parts, ZERO)
    return parts


def prepare_profit_allocation(*, balance: dict[str, Decimal], pcn: dict[str, Decimal], dividend,
                              shareholders: list[dict]) -> dict:
    """Compute the allocation.

    balance: approved balance-sheet amounts by eCDF field (303 capital, 309 reserves,
    319 brought forward, 321 result for the year, 323 interim dividends).
    pcn: approved account balances by PCN code, debit-positive.
    shareholders: [{"units": int, "withholding_exempt": bool}, ...] in document order.
    """
    errors = []
    dividend = _money(dividend)
    capital = _money(balance.get("303"))
    reserves = _money(balance.get("309"))
    brought_forward = _money(balance.get("319"))
    result = _money(balance.get("321"))
    interim = _money(balance.get("323"))

    legal_reserve = _credit(pcn, LEGAL_RESERVE)
    free_reserves = _credit(pcn, FREE_RESERVES)
    unavailable = _credit(pcn, UNAVAILABLE_RESERVES)
    if legal_reserve + free_reserves + unavailable != reserves:
        errors.append("reserve accounts (131, 132, 133, 138x) do not add up to approved reserves (field 309)")
    other = sorted(code for code, v in pcn.items() if code.startswith("138")
                   and not code.startswith(FREE_RESERVES + ("1382",)) and _money(v))
    if other:
        errors.append("unclassified reserve accounts: " + ", ".join(other))
    if interim:
        errors.append("interim dividends are recorded for the year; an annual decision with interim dividends is not supported")
    if capital <= 0:
        errors.append("subscribed capital (field 303) is unavailable")
    if dividend <= 0:
        errors.append("the agreed dividend must be positive")
    if not shareholders or any(int(item.get("units") or 0) <= 0 for item in shareholders):
        errors.append("every shareholder needs a positive number of units")

    legal_base = max(ZERO, result + min(brought_forward, ZERO))
    legal_room = max(ZERO, (capital * LEGAL_RESERVE_CAP).quantize(CENT, rounding=ROUND_HALF_UP) - legal_reserve)
    legal_allocation = min((legal_base * LEGAL_RESERVE_SHARE).quantize(CENT, rounding=ROUND_UP), legal_room)

    profits_available = result + brought_forward - legal_allocation
    available = profits_available + free_reserves
    if dividend > available:
        errors.append(f"the dividend {dividend} exceeds the amount available for distribution {available}")
    from_free_reserves = max(ZERO, dividend - max(profits_available, ZERO))
    carried_forward = profits_available - dividend + from_free_reserves

    lines = []
    if not errors:
        for item, gross in zip(shareholders, _split(dividend, shareholders)):
            withholding = ZERO if item.get("withholding_exempt") else (gross * WITHHOLDING_RATE).quantize(
                CENT, rounding=ROUND_HALF_UP)
            lines.append({"gross": gross, "withholding": withholding, "net": gross - withholding})

    return {
        "errors": errors,
        "capital": capital,
        "result": result,
        "brought_forward": brought_forward,
        "legal_reserve": legal_reserve,
        "free_reserves": free_reserves,
        "unavailable_reserves": unavailable,
        "legal_allocation": legal_allocation,
        "available": available,
        "dividend": dividend,
        "from_free_reserves": from_free_reserves,
        "carried_forward": carried_forward,
        "withholding_rate": WITHHOLDING_RATE,
        "withholding": sum((line["withholding"] for line in lines), ZERO),
        "shareholders": lines,
    }
