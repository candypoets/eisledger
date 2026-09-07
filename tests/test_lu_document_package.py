"""Independent preparation and company/period binding, using synthetic facts."""
from copy import deepcopy
from datetime import date

import pytest

from test_lu_ccss_documents import load, envelope, absence
from test_lu_rts import rts_payload
from test_lu_ecsp import ecsp_payload

documents = load("documents")
SOURCES = [{"reference": "archive/payroll_social/2026/2026-08/absence.pdf", "sha256": "a" * 64}]


def test_agent_can_read_installed_generator_contract_without_odoo_filesystem():
    contract = documents.generator_contract("RTS_XML")
    assert "generate_rts" in contract["implementation"]
    assert "Declarations" in contract["xsd"]
    assert "MyGuichet" in contract["input_documentation"]
    assert len(contract["implementation_sha256"]) == 64
    with pytest.raises(ValueError, match="Unknown generator"):
        documents.generator_contract("../../secrets")


def test_mixed_document_package_retains_supported_work_and_exact_exception():
    requests = [
        {"key": "<mail>:good", "kind": "DECMAL", "payload": envelope(absence()), "evidence": SOURCES},
        {"key": "<mail>:missing", "kind": "DECMAL", "payload": envelope(absence(hours=None)), "evidence": SOURCES},
    ]
    results = documents.prepare_package(requests)
    assert results[0]["status"] == "prepared"
    assert results[0]["content"].startswith(b"0;")
    assert len(results[0]["sha256"]) == 64
    assert results[1]["status"] == "needs_review"
    assert "hours" in results[1]["exception"]
    assert "content" not in results[1]
    assert results == documents.prepare_package(requests)


def test_missing_evidence_cannot_be_passed_off_as_complete():
    results = documents.prepare_package([{"key": "missing", "kind": "DECMAL", "payload": envelope(absence())}])
    assert results[0]["status"] == "needs_review"
    assert "source references" in results[0]["exception"]
    with pytest.raises(ValueError, match="SHA-256"):
        documents.evidence([{"reference": "source", "sha256": "fake"}])


def test_company_and_month_are_bound_but_subscriber_can_differ():
    payload = envelope(absence())
    payload["subscriber_matricule"] = "9876543210123"
    args = dict(ccss_identifier="1234567890123", authority_identifier=None,
                start=date(2026, 8, 1), end=date(2026, 8, 31))
    documents.check_binding("DECMAL", payload, **args)
    with pytest.raises(ValueError, match="employer"):
        documents.check_binding("DECMAL", payload, **dict(args, ccss_identifier="9876543210123"))
    with pytest.raises(ValueError, match="period"):
        documents.check_binding("DECMAL", payload, **dict(args, start=date(2026, 9, 1)))


def test_rts_binding_uses_acd_dossier_and_full_quarter(rts_payload):
    item = rts_payload["Body"]["Declarations"]["item"][0]
    item["Details"]["Periode"] = "Q2"
    args = dict(ccss_identifier="1234567890123", authority_identifier="20132000019",
                start=date(2026, 4, 1), end=date(2026, 6, 30))
    documents.generate_document("RTS_XML", rts_payload)
    documents.check_binding("RTS_XML", rts_payload, **args)
    rts_payload["Body"]["Declarations"]["item"] = item
    documents.check_binding("RTS_XML", rts_payload, **args)
    with pytest.raises(ValueError, match="period"):
        documents.check_binding("RTS_XML", rts_payload, **dict(args, start=date(2026, 6, 1)))


def test_ecsp_annulment_requires_matching_retained_predecessor(ecsp_payload):
    original = deepcopy(ecsp_payload)
    ecsp_payload["@type"] = "AcdAnnulationMessage"
    del ecsp_payload["Body"]
    ecsp_payload["Header"]["Technique"]["MessageID"] = "annul-001"
    ecsp_payload["Header"]["Technique"]["RefMessageID"] = "test-2025-001"
    ecsp_payload["Header"]["Fonctionnel"]["DebiteurDesRevenus"] = {"RefDebiteurID": "test-debtor"}
    documents.generate_document("ECSP_XML", ecsp_payload)
    args = dict(ccss_identifier=None, authority_identifier="20132000019",
                start=date(2025, 1, 1), end=date(2025, 12, 31))
    with pytest.raises(ValueError, match="retained predecessor"):
        documents.check_binding("ECSP_XML", ecsp_payload, **args)
    documents.check_binding("ECSP_XML", ecsp_payload, predecessor_payload=original, **args)
    original["Header"]["Technique"]["MessageID"] = "wrong"
    with pytest.raises(ValueError, match="references"):
        documents.check_binding("ECSP_XML", ecsp_payload, predecessor_payload=original, **args)
