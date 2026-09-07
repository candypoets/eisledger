"""Executable complete-input example for the employee certificate generator."""
import copy
import importlib.util
from pathlib import Path
import shutil
import subprocess

import pytest


SOURCE = Path(__file__).resolve().parents[1] / "odoo_addons/eisledger_lu_payroll/services/salary_certificate.py"
spec = importlib.util.spec_from_file_location("salary_certificate", SOURCE)
certificate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(certificate)


@pytest.fixture
def payload():
    return {
        "tax_year": 2025,
        "employee": {"name": "Zoé Exemple", "address": "1 rue Exemple, L-1234 Luxembourg", "national_id": "1990010100000"},
        "employer": {"name": "Exemple SARL", "address": "2 rue Exemple, L-1234 Luxembourg", "tax_file_number": "12345678901"},
        "contact": {"name": "Comptabilité", "address": "2 rue Exemple, L-1234 Luxembourg", "email": "payroll@example.test", "phone": "+352 123456"},
        "periods": [{"start": "2025-01-01", "end": "2025-12-31", "tax_class": "1", "tax_rate": None, "rate_basis": "tax_scale"}],
        "remunerations": [{"nature": "S", "description": "Salaire annuel", "amount": "60000.00"}],
        "gross_total": "60000.00", "social_contributions": "6600.00",
        "social_exclusions": {key: "0.00" for key in certificate.SOCIAL_EXCLUSIONS},
        "deductions": {key: "0.00" for key in certificate.DEDUCTIONS},
        "exemptions": {key: "0.00" for key in certificate.EXEMPTIONS},
        "other_exemptions": [], "taxable_remuneration": "53400.00", "tax_withheld": "9000.00",
        "credits": {"CIS": "0.00", "CI_CO2": "0.00", "CIM": "0.00"},
        "cns": {"status": "no", "periods": []}, "lrcp": False,
        "taxable_days": 220, "nontaxable_days": 0,
        "evidence_refs": ["payroll/2025/annual-reconciliation.json", "employees/example/tax-card-2025.pdf"],
    }


def test_generated_pdf_roundtrips_with_real_pdf_tools(payload, tmp_path):
    if not shutil.which("pdftotext") or not shutil.which("pdfinfo"):
        pytest.skip("Poppler required for independent PDF verification")
    path = tmp_path / "certificate.pdf"
    path.write_bytes(certificate.generate_salary_certificate(payload))
    info = subprocess.run(["pdfinfo", str(path)], check=True, capture_output=True, text=True)
    assert "Pages:" in info.stdout
    parsed = subprocess.run(["pdftotext", str(path), "-"], check=True, capture_output=True, text=True).stdout
    for expected in ("Zoé Exemple", "53400.00 EUR", "2025-01-01", "ECSP", "LRCP", "CNS", "Page 2/"):
        assert expected in parsed


@pytest.mark.parametrize("key", ["tax_year", "social_contributions", "credits", "evidence_refs", "cns", "lrcp", "nontaxable_days"])
def test_unknown_required_fact_is_not_defaulted(payload, key):
    del payload[key]
    with pytest.raises(ValueError):
        certificate.generate_salary_certificate(payload)


@pytest.mark.parametrize("key,value", [("tax_year", 2026), ("gross_total", "60001.00"), ("taxable_remuneration", "53401.00"), ("social_contributions", "NaN"), ("tax_withheld", "1.001"), ("lrcp", None), ("taxable_days", True), ("evidence_refs", [])])
def test_invalid_facts_fail_before_emitting_document(payload, key, value):
    payload[key] = value
    with pytest.raises(ValueError):
        certificate.generate_salary_certificate(payload)


def test_complete_nonzero_sections_and_cns(payload):
    payload["social_exclusions"]["prime participative"] = "100.00"
    payload["deductions"]["FD"] = "200.00"
    payload["exemptions"]["prime participative"] = "300.00"
    payload["other_exemptions"] = [{"description": "Exemption documentée", "amount": "100.00"}]
    payload["taxable_remuneration"] = "52900.00"
    payload["cns"] = {"status": "yes", "periods": [{"start": "2025-04-01", "end": "2025-04-10"}]}
    assert certificate.generate_salary_certificate(payload)


def test_no_forged_or_silently_rewritten_identity(payload):
    payload["employee"]["name"] = "Unsupported 字"
    with pytest.raises(ValueError, match="font"):
        certificate.generate_salary_certificate(payload)


def test_cns_and_tax_card_periods_must_be_consistent(payload):
    payload["periods"].append(copy.deepcopy(payload["periods"][0]))
    with pytest.raises(ValueError, match="nonoverlapping"):
        certificate.generate_salary_certificate(payload)
    payload["periods"].pop()
    payload["cns"]["status"] = "yes"
    with pytest.raises(ValueError, match="CNS periods"):
        certificate.generate_salary_certificate(payload)
