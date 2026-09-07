from pathlib import Path

import pytest

from eisledger.vault import VaultProjectionBuilder


@pytest.mark.parametrize("root", ["archive", "reports"])
def test_canonical_annual_accounts_are_visible_in_their_financial_year(root):
    path = Path(root) / "annual_accounts/2022/profit_allocation/2023-09-25_resolution.pdf"
    category = VaultProjectionBuilder._document_category(path)
    assert category == "year_end"
    assert VaultProjectionBuilder._document_facets(path, category) == {"year": 2022}


def test_undated_annual_accounts_do_not_guess_year_from_filename():
    path = Path("archive/annual_accounts/undated/accounts-2022.pdf")
    category = VaultProjectionBuilder._document_category(path)
    assert category == "year_end"
    assert VaultProjectionBuilder._document_facets(path, category) == {}


@pytest.mark.parametrize("root", ["archive", "reports"])
@pytest.mark.parametrize("suffix,year", [
    ("2023/Q1/purchase_invoices/INV-230279.pdf", 2023),
    ("2023/Q4/bank_statements/USD_Q4.pdf", 2023),
    ("2026/Q3/correspondence/letter.pdf", 2026),
    ("2022/annual/2024-signed-accounts.pdf", 2022),
])
def test_legacy_year_layouts_remain_dated(root, suffix, year):
    path = Path(root) / suffix
    category = VaultProjectionBuilder._document_category(path)
    assert VaultProjectionBuilder._document_facets(path, category) == {"year": year}


@pytest.mark.parametrize("suffix", [
    "2023/Q9/purchase_invoices/invoice.pdf",
    "2023/random/purchase_invoices/invoice.pdf",
    "2023/Q1/unknown/invoice.pdf",
    "2023/invoice.pdf",
    "UNKNOWN/needs_review/invoice-2023.pdf",
    "purchase_invoices/undated/invoice-2023.pdf",
    "2023/Q1/purchase_invoices",
])
def test_unrecognized_paths_do_not_gain_year_from_incidental_numbers(suffix):
    path = Path("archive") / suffix
    assert VaultProjectionBuilder._document_facets(path, VaultProjectionBuilder._document_category(path)) == {}
