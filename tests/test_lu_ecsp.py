from copy import deepcopy

from lxml import etree
import pytest

from test_lu_rts import load_service, SERVICES


@pytest.fixture
def ecsp_payload():
    address = {"AdressePostale": {"Rue": "Test street", "Numero": "1", "CodePostal": "1234", "Localite": "Luxembourg", "CodePays": "LU"}}
    return {
        "@type": "AcdInitialMessage",
        "Header": {
            "Technique": {"MessageID": "test-2025-001", "CodeDemarche": "ACD_DEPOT_ECSP_2025"},
            "Fonctionnel": {
                "AnneeRevenu": "2025",
                "DebiteurDesRevenus": {"DebiteurID": "test-debtor", "Matricule": "20132000019",
                                       "Identification": {"PersonneMorale": {"Denomination": "Test Employer"}, "AdresseDebiteur": address}},
                "Expediteur": {"PersonneDeContact": {"Nom": "Test", "Prenom": "Alex", "NumTelephone": "+352123456", "AdresseExpediteur": address}},
            },
        },
        "Body": {"ExtraitsComptes": {"ExtraitSalaire": [{
            "ExtraitID": "test-extract-001",
            "Beneficiaire": {"Matricule": "1990010112345", "DateDeNaissance": "1990-01-01", "Nom": "Test", "Prenoms": "Alex", "AdresseBeneficiaire": address},
            "ClasseDImpot": [{"Classe": "1", "DebutPeriode": "2025-01-01", "FinPeriode": "2025-12-31"}],
            "Regime": "RINO",
            "Salaire": {
                "Periode": {"Debut": "2025-01-01", "Fin": "2025-12-31"},
                "DroitDImposition": {"ImposableAuLuxembourg": 1},
                "RemunerationsBrutes": [{"Montant": "36000.00", "Nature": "S"}],
                "Deductions": {"CSTO": {"Montant": "4200.00"}},
                "ImpotRetenu": {"Montant": "2400.00"},
                "CreditsDImpot": {"CIS": {"Montant": "600.00"}, "CICO2": {"Montant": "192.00"}},
            },
        }]}},
    }


def test_ecsp_matches_official_year_schema(ecsp_payload):
    generator = load_service("ecsp")
    data = generator.generate_ecsp(ecsp_payload)
    schema = etree.XMLSchema(etree.parse(str(SERVICES.parent / "resources" / generator.SCHEMA)))
    schema.assertValid(etree.fromstring(data))
    assert b'urn:lu:etat:acd:ecsp2025-1' in data


def test_ecsp_rejects_unpublished_year(ecsp_payload):
    ecsp_payload["Header"]["Fonctionnel"]["AnneeRevenu"] = "2026"
    with pytest.raises(ValueError, match="2025"):
        load_service("ecsp").generate_ecsp(ecsp_payload)


def test_ecsp_extract_correction_and_annulment(ecsp_payload):
    extracts = ecsp_payload["Body"]["ExtraitsComptes"]
    original = extracts.pop("ExtraitSalaire")[0]
    extracts["ExtraitCorrectif"] = [{"RefExtraitID": "previous-extract", "RefMessageID": "previous-message", "ExtraitSalaire": original}]
    extracts["ExtraitAnnulatif"] = [{"RefExtraitID": "other-extract", "RefMessageID": "other-message"}]
    assert load_service("ecsp").generate_ecsp(ecsp_payload)
    del extracts["ExtraitCorrectif"][0]["RefMessageID"]
    with pytest.raises(ValueError, match="RefMessageID"):
        load_service("ecsp").generate_ecsp(ecsp_payload)


@pytest.mark.parametrize("message_type", ["AcdCorrectionDebiteurMessage", "AcdAnnulationMessage"])
def test_ecsp_whole_message_actions(ecsp_payload, message_type):
    ecsp_payload["@type"] = message_type
    del ecsp_payload["Body"]
    ecsp_payload["Header"]["Technique"]["RefMessageID"] = "previous-message"
    functional = ecsp_payload["Header"]["Fonctionnel"]
    if message_type == "AcdCorrectionDebiteurMessage":
        functional["DebiteurDesRevenus"]["RefDebiteurID"] = "previous-debtor"
    else:
        functional["DebiteurDesRevenus"] = {"RefDebiteurID": "previous-debtor"}
    assert load_service("ecsp").generate_ecsp(ecsp_payload)


def test_ecsp_duplicates_and_empty_message(ecsp_payload):
    extracts = ecsp_payload["Body"]["ExtraitsComptes"]["ExtraitSalaire"]
    extracts.append(deepcopy(extracts[0]))
    with pytest.raises(ValueError, match="unique"):
        load_service("ecsp").generate_ecsp(ecsp_payload)
    ecsp_payload["Body"]["ExtraitsComptes"] = {}
    with pytest.raises(ValueError, match="at least one"):
        load_service("ecsp").generate_ecsp(ecsp_payload)


@pytest.mark.parametrize("change, error", [
    ({"Periode": {"Debut": "2025-12-31", "Fin": "2025-01-01"}}, "starts after"),
    ({"DroitDImposition": {"ImposableAuLuxembourg": 2}}, "partially taxable"),
    ({"ImpotRetenu": {"Montant": "16000.00"}}, "42%"),
    ({"CreditsDImpot": {"CICO2": {"Montant": "193.00"}}}, "192"),
    ({"Deductions": {"FFO": {"Montant": "541.00"}}}, "540"),
    ({"InventedField": "1"}, "unknown field"),
])
def test_ecsp_semantic_errors(ecsp_payload, change, error):
    ecsp_payload["Body"]["ExtraitsComptes"]["ExtraitSalaire"][0]["Salaire"].update(change)
    with pytest.raises(ValueError, match=error):
        load_service("ecsp").generate_ecsp(ecsp_payload)


def test_ecsp_partial_taxation_preserves_explicit_days(ecsp_payload):
    salary = ecsp_payload["Body"]["ExtraitsComptes"]["ExtraitSalaire"][0]["Salaire"]
    salary["DroitDImposition"] = {
        "ImposableAuLuxembourg": 2, "NombreDeJoursImposableLux": 210,
        "NombreDeJoursNonImposableLux": 10, "RemunerationNetExo": {"Montant": "1000.00"},
    }
    assert b"<NombreDeJoursNonImposableLux>10</NombreDeJoursNonImposableLux>" in load_service("ecsp").generate_ecsp(ecsp_payload)


def test_ecsp_rejects_missing_identity_and_self_reference(ecsp_payload):
    extracts = ecsp_payload["Body"]["ExtraitsComptes"]
    extracts["ExtraitAnnulatif"] = [{
        "RefMessageID": ecsp_payload["Header"]["Technique"]["MessageID"], "RefExtraitID": "old-extract",
    }]
    with pytest.raises(ValueError, match="previous message"):
        load_service("ecsp").generate_ecsp(ecsp_payload)
    del extracts["ExtraitAnnulatif"]
    del extracts["ExtraitSalaire"][0]["Beneficiaire"]["Matricule"]
    with pytest.raises(ValueError, match="Matricule"):
        load_service("ecsp").generate_ecsp(ecsp_payload)


def test_ecsp_does_not_mutate_payload(ecsp_payload):
    original = deepcopy(ecsp_payload)
    load_service("ecsp").generate_ecsp(ecsp_payload)
    assert ecsp_payload == original
