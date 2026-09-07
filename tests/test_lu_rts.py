from copy import deepcopy
import importlib.util
from pathlib import Path
import sys
from types import ModuleType

from lxml import etree
import pytest

SERVICES = Path(__file__).resolve().parents[1] / "odoo_addons/eisledger_lu_payroll/services"


def load_service(name):
    package = "payroll_acd_offline_tests"
    if package not in sys.modules:
        module = ModuleType(package)
        module.__path__ = [str(SERVICES)]
        sys.modules[package] = module
    spec = importlib.util.spec_from_file_location(f"{package}.{name}", SERVICES / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def rts_payload():
    address = {"AdressePhysique": {"CodePostal": "1234", "Localite": "Luxembourg", "CodePays": "LU"}}
    return {
        "Header": {"Deposant": {"DenominationSociete": "Test Fiduciary", "Adresse": address,
                               "DonneesContact": {"@type": "tel", "Telephone": "+352123456"}}},
        "Body": {"Declarations": {"item": [{
            "Contribuable": {"NumeroDossierPM": "20132000019",
                             "Personne": {"PersonneMorale": {"Denomination": "Test Employer"}}, "Adresse": address},
            "BureauImposition": "Luxembourg",
            "Details": {"AnneeFiscale": "2026", "Periode": "JUN", "ImpotRetenu": "123.45", "CIS": "50.00"},
        }]}},
    }


def test_rts_validates_official_schema_and_orders_fields(rts_payload):
    generator = load_service("rts")
    declaration = rts_payload["Body"]["Declarations"]["item"][0]
    declaration["Details"] = dict(reversed(list(declaration["Details"].items())))
    data = generator.generate_rts(rts_payload)
    schema = etree.XMLSchema(etree.parse(str(SERVICES.parent / "resources" / generator.SCHEMA)))
    schema.assertValid(etree.fromstring(data))
    assert b"<eFormType>ACD_DECL_RTS</eFormType>" in data
    assert b"<ImpotRetenu>123.45</ImpotRetenu>" in data


@pytest.mark.parametrize("period", ["JAN", "Q2", "Y"])
def test_rts_all_frequencies_are_explicit(rts_payload, period):
    rts_payload["Body"]["Declarations"]["item"][0]["Details"]["Periode"] = period
    assert load_service("rts").generate_rts(rts_payload)


def test_rts_missing_evidence_and_unknown_fields_fail(rts_payload):
    del rts_payload["Body"]["Declarations"]["item"][0]["Contribuable"]["NumeroDossierPM"]
    with pytest.raises(ValueError, match="NumeroDossier"):
        load_service("rts").generate_rts(rts_payload)


def test_rts_no_silent_float_rounding(rts_payload):
    rts_payload["Body"]["Declarations"]["item"][0]["Details"]["ImpotRetenu"] = 1.234
    with pytest.raises(ValueError, match="decimal strings"):
        load_service("rts").generate_rts(rts_payload)


def test_rts_duplicate_and_mismatched_dossier(rts_payload):
    items = rts_payload["Body"]["Declarations"]["item"]
    items.append(deepcopy(items[0]))
    with pytest.raises(ValueError, match="duplicate"):
        load_service("rts").generate_rts(rts_payload)
    items.pop()
    items[0]["Contribuable"]["Personne"] = {"PersonnePhysique": {"Nom": "Test", "Prenom": "Alex"}}
    with pytest.raises(ValueError, match="match person type"):
        load_service("rts").generate_rts(rts_payload)


def test_rts_escapes_untrusted_text_and_rejects_invented_controls(rts_payload):
    rts_payload["Header"]["Deposant"]["DenominationSociete"] = "Test & Co <office>"
    assert b"Test &amp; Co &lt;office&gt;" in load_service("rts").generate_rts(rts_payload)
    rts_payload["Body"]["Declarations"]["item"][0]["Correction"] = True
    with pytest.raises(ValueError, match="unknown field"):
        load_service("rts").generate_rts(rts_payload)


def test_rts_schema_rejects_fractional_cents(rts_payload):
    rts_payload["Body"]["Declarations"]["item"][0]["Details"]["ImpotRetenu"] = "1.001"
    with pytest.raises(ValueError, match="fractionDigits"):
        load_service("rts").generate_rts(rts_payload)
