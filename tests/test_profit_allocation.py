import importlib.util
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "profit_allocation", ROOT / "odoo_addons/l10n_lu_ecdf_annual_accounts/services/profit_allocation.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
prepare = module.prepare_profit_allocation

SOLE = [{"units": 100, "withholding_exempt": False}]


def balance(capital="12000.00", reserves="0.00", brought_forward="0.00", result="40000.00", interim="0.00"):
    return {"303": D(capital), "309": D(reserves), "319": D(brought_forward), "321": D(result), "323": D(interim)}


def test_sole_owner_first_year_funds_legal_reserve_and_withholds():
    out = prepare(balance=balance(), pcn={}, dividend="30000", shareholders=SOLE)
    assert out["errors"] == []
    assert out["legal_allocation"] == D("1200.00")  # 5% of 40,000 = 2,000, capped at 10% of capital
    assert out["available"] == D("38800.00")
    assert out["carried_forward"] == D("8800.00")
    assert out["shareholders"] == [{"gross": D("30000.00"), "withholding": D("4500.00"), "net": D("25500.00")}]


def test_full_legal_reserve_needs_no_allocation():
    out = prepare(balance=balance(reserves="1200.00"), pcn={"131000": D("-1200.00")}, dividend="40000",
                  shareholders=SOLE)
    assert out["legal_allocation"] == D("0.00")
    assert out["carried_forward"] == D("0.00")


def test_losses_brought_forward_reduce_legal_base_and_availability():
    out = prepare(balance=balance(capital="100000.00", brought_forward="-15000.00"), pcn={}, dividend="20000",
                  shareholders=SOLE)
    assert out["legal_allocation"] == D("1250.00")  # 5% of (40,000 - 15,000)
    assert out["available"] == D("23750.00")
    assert out["carried_forward"] == D("3750.00")


def test_free_reserves_fund_dividend_beyond_profit():
    out = prepare(balance=balance(reserves="11200.00", result="5000.00"),
                  pcn={"131000": D("-1200.00"), "138100": D("-10000.00")}, dividend="9000", shareholders=SOLE)
    assert out["errors"] == []
    assert out["from_free_reserves"] == D("4000.00")
    assert out["carried_forward"] == D("0.00")


def test_dividend_above_available_is_refused():
    out = prepare(balance=balance(), pcn={}, dividend="38800.01", shareholders=SOLE)
    assert any("exceeds the amount available" in e for e in out["errors"])
    assert out["shareholders"] == []


def test_unavailable_reserves_are_never_distributed():
    out = prepare(balance=balance(reserves="6200.00", result="0.00"),
                  pcn={"131000": D("-1200.00"), "138210": D("-5000.00")}, dividend="1", shareholders=SOLE)
    assert out["available"] == D("0.00")
    assert out["errors"]


def test_split_by_units_with_exemption_and_rounding():
    holders = [{"units": 1, "withholding_exempt": False}, {"units": 2, "withholding_exempt": True}]
    out = prepare(balance=balance(), pcn={}, dividend="1000", shareholders=holders)
    gross = [line["gross"] for line in out["shareholders"]]
    assert gross == [D("333.33"), D("666.67")]
    assert [line["withholding"] for line in out["shareholders"]] == [D("50.00"), D("0.00")]
    assert out["withholding"] == D("50.00")


def test_unsupported_inputs_are_reported():
    out = prepare(balance=balance(interim="-500.00", reserves="10.00"), pcn={"138300": D("-10.00")},
                  dividend="0", shareholders=[{"units": 0}])
    text = " ".join(out["errors"])
    assert "interim dividends" in text and "1383" in text and "positive" in text and "units" in text
