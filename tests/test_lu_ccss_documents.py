"""Wire-format and correction tests without Odoo or a live tenant."""
import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest


ROOT = Path(__file__).resolve().parents[1] / "odoo_addons/eisledger_lu_payroll/services"
PACKAGE = "eisledger_ccss_document_tests"
package = ModuleType(PACKAGE)
package.__path__ = [str(ROOT)]
sys.modules[PACKAGE] = package


def load(name):
    spec = importlib.util.spec_from_file_location(f"{PACKAGE}.{name}", ROOT / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


decmal = load("decmal")
decaff = load("decaff")


def envelope(*rows):
    return {"subscriber_matricule": "1234567890123", "seculine_id": "ABC123",
            "prepared_on": "2026-09-04", "records": list(rows)}


def absence(**changes):
    row = {"action": "1", "employer_matricule": "1234567890123",
           "employee_matricule": "1990010112345", "period": "202608",
           "incapacity_type": "1", "start": "20260803", "end": "20260807",
           "hours": 40, "internal_reference": "CASE-1"}
    return dict(row, **changes)


def entry(**changes):
    row = {"action": "1", "employer_matricule": "1234567890123",
           "employee_matricule": "1990010112345", "country_code": "018",
           "postal_code": "1234", "locality": "Luxembourg", "house_number": "12",
           "street": "Rue Exemple", "occupation": "Comptable", "citp_code": "2411",
           "regime": "03", "weekly_hours": 40, "contract_type": "",
           "entry_date": "20260901", "trial_end": "20261130", "contract_end": "",
           "work_lu": True, "work_be": False, "work_de": False, "work_fr": False,
           "work_nl": False, "work_other": False, "work_postal_code": "1234",
           "work_locality": "Luxembourg", "business_permit_holder": False,
           "ownership_percent": 0, "director": False,
           "unlimited_salary_continuation": False, "public_pension_regime": "",
           "internal_reference": "CASE-ENTRY"}
    return dict(row, **changes)


def test_decmal_exact_trace():
    assert decmal.generate_decmal(envelope(absence())) == (
        b"0;1234567890123;ABC123\r\n"
        b"1;1234567890123;1990010112345;202608;1;20260803;20260807;40;CASE-1\r\n"
    )


def test_decmal_official_correction_order_and_scope():
    deletion = {"action": "2", "employer_matricule": "1234567890123",
                "employee_matricule": "1990010112345", "period": "202608",
                "complete_month_replacement": True}
    output = decmal.generate_decmal(envelope(deletion, absence(hours=32)))
    assert output.splitlines()[1] == b"2;1234567890123;1990010112345;202608;;;;;"
    with pytest.raises(ValueError, match="before"):
        decmal.generate_decmal(envelope(absence(), deletion))
    deletion.pop("complete_month_replacement")
    with pytest.raises(ValueError, match="complete_month"):
        decmal.generate_decmal(envelope(deletion))


@pytest.mark.parametrize("change, match", [
    ({"period": "202609"}, "current/future"),
    ({"end": "20260901"}, "split cross-month"),
    ({"hours": 2.5}, "integer"),
    ({"hours": True}, "integer"),
    ({"incapacity_type": "6"}, "parental"),
    ({"start": "20260230"}, "invalid"),
    ({"internal_reference": "evil;row"}, "ASCII"),
])
def test_decmal_rejects_invalid_or_unevidenced_values(change, match):
    with pytest.raises(ValueError, match=match):
        decmal.generate_decmal(envelope(absence(**change)))


@pytest.mark.parametrize("end", ["", "00000000", "20260831"])
def test_decmal_ongoing_absence(end):
    assert decmal.generate_decmal(envelope(absence(end=end))).endswith(b"\r\n")


def test_decaff_entry_field_positions():
    output = decaff.generate_decaff(envelope(entry()))
    fields = output.splitlines()[1].decode().split(";")
    assert len(fields) == 33
    assert fields[:3] == ["1", "1234567890123", "1990010112345"]
    assert fields[8:16] == ["Comptable", "2411", "03", "40", "", "20260901", "20261130", ""]
    assert fields[16:24] == ["Y", "", "", "", "", "", "1234", "Luxembourg"]
    assert fields[24:] == ["", "0", "", "", "", "", "", "", "CASE-ENTRY"]


@pytest.mark.parametrize("action,count", [("1", 33), ("3", 34), ("5", 33)])
def test_decaff_entry_variants(action, count):
    row = entry(action=action, original_date="20260831")
    fields = decaff.generate_decaff(envelope(row)).splitlines()[1].split(b";")
    assert len(fields) == count
    if action == "3":
        assert fields[-1] == b"20260831"


@pytest.mark.parametrize("action,count", [("2", 11), ("4", 12)])
def test_decaff_exit_variants(action, count):
    row = entry(action=action, exit_date="20260930", exit_reason="1", original_date="20260929")
    fields = decaff.generate_decaff(envelope(row)).splitlines()[1].split(b";")
    assert len(fields) == count
    assert fields[8:11] == [b"20260930", b"1", b"CASE-ENTRY"]


@pytest.mark.parametrize("change, match", [
    ({"country_code": "LU"}, "RNPP"),
    ({"weekly_hours": None}, "weekly_hours"),
    ({"director": None}, "explicit"),
    ({"street": "Allée"}, "ASCII"),
    ({"contract_type": "D"}, "contract_end"),
    ({"contract_end": "20260801"}, "chronological"),
    ({"public_pension_regime": "S"}, "private-sector"),
    ({"action": "3", "original_date": "20260901"}, "changed"),
])
def test_decaff_missing_or_contradictory_facts(change, match):
    with pytest.raises(ValueError, match=match):
        decaff.generate_decaff(envelope(entry(**change)))


def test_duplicate_rows_are_not_silently_double_reported():
    for generator, row in ((decmal.generate_decmal, absence()), (decaff.generate_decaff, entry())):
        with pytest.raises(ValueError, match="duplicate"):
            generator(envelope(row, row))
