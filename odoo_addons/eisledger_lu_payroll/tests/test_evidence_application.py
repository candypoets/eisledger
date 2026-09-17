"""Actual ORM boundaries that caused the focused agent's setup-error cascade."""
import hashlib

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestPayrollEvidenceApplication(TransactionCase):
    def setUp(self):
        super().setUp()
        self.company = self.env.company
        self.company.country_id = self.env.ref("base.lu")
        self.employee = self.env["hr.employee"].create({
            "name": "Synthetic evidence employee", "company_id": self.company.id,
        })
        self.documents = self.env["eisledger.authority.document"]
        self.cards = self.env["eisledger.lu.tax.card"]

    def _document(self, suffix="card", **overrides):
        payload = {
            "company_id": self.company.id, "authority": "acd",
            "document_type": "electronic_tax_card", "accounting_domain": "direct_tax",
            "source_message_id": "<atomic-evidence@example.invalid>",
            "archive_path": "archive/correspondence/2025/%s.pdf" % suffix,
            "source_filename": "%s.pdf" % suffix, "source_mimetype": "application/pdf",
            "source_sha256": hashlib.sha256(suffix.encode()).hexdigest(),
            "received_at": "2025-01-01T09:00:00Z",
            "effective_from": "2025-01-01", "effective_to": "2025-12-31",
            "employee_ids": self.employee.ids,
        }
        payload.update(overrides)
        return self.documents.browse(self.documents.ingest_document(payload))

    def _card_values(self, document, **overrides):
        values = {
            "company_id": self.company.id, "employee_id": self.employee.id,
            "mode": "main", "tax_class": "1", "valid_from": "2025-01-01",
            "valid_to": "2025-12-31", "authority_document_id": document.id,
            "source_reference": document.archive_path, "source_sha256": document.source_sha256,
        }
        values.update(overrides)
        return values

    def test_consumer_contract_discovery_does_not_record_or_apply(self):
        document = self._document()
        company_contract = self.documents.describe_application('res.company')
        card_contract = self.documents.describe_application(self.cards._name)
        self.assertTrue(company_contract['contract_available'])
        self.assertFalse(company_contract['application_validated'])
        ccss = company_contract['contract']['links'][0]
        self.assertEqual(ccss['field'], 'lu_ccss_registration_document_id')
        self.assertEqual(ccss['facts']['seculine_id'], 'lu_seculine_id')
        self.assertIn('ccss_registration_notice', ccss['document_types'])
        self.assertIn('electronic_tax_card', card_contract['contract']['links'][0]['document_types'])
        self.assertEqual(document.state, 'draft')
        self.assertFalse(self.cards.search_count([]))
        unknown = self.documents.describe_application('res.partner')
        self.assertFalse(unknown['contract_available'])
        self.assertFalse(unknown['application_validated'])

    def _reject(self, document, values, exception=ValidationError, expected=None):
        before = self.cards.search_count([])
        # No test savepoint around the call: record_and_apply must roll back itself
        # when a caller catches the consumer failure in the same transaction.
        try:
            document.record_and_apply(self.cards._name, values)
        except exception as error:
            if expected:
                self.assertIn(expected, str(error))
        else:
            self.fail("Invalid consumer input was accepted")
        self.assertEqual(document.state, "draft")
        self.assertFalse(document.recorded_at)
        self.assertEqual(self.cards.search_count([]), before)
        document.write({"classification_notes": "Still editable after application failed"})

    def test_missing_employee_can_be_corrected_without_sealing_bad_evidence(self):
        document = self._document(employee_ids=[])
        values = self._card_values(document)
        self._reject(document, values, expected="explicitly identify the employee")
        document.write({"employee_ids": [(6, 0, self.employee.ids)]})
        result = document.record_and_apply(self.cards._name, values)
        self.assertEqual(result["operation"], "create")
        self.assertEqual(result["evidence_ids"], document.ids)
        card = self.cards.browse(result["ids"])
        self.assertEqual(card.authority_document_id, document)
        self.assertEqual(card.employee_id, self.employee)
        self.assertEqual(card.source_reference, document.archive_path)
        self.assertEqual(card.source_sha256, document.source_sha256)
        self.assertEqual(document.state, "recorded")
        self.assertEqual(card.state, "draft")  # No implicit payroll/card finalization.
        with self.assertRaises(UserError):
            document.write({"employee_ids": [(5, 0, 0)]})

    def test_invalid_treatment_keeps_evidence_editable(self):
        document = self._document()
        self._reject(document, self._card_values(document, mode="electronic"), ValueError)

    def test_incompatible_classification_keeps_draft_and_explains_accepted_types(self):
        document = self._document(document_type="tax_notice")
        self._reject(document, self._card_values(document), expected="electronic_tax_card")
        document.write({"document_type": "electronic_tax_card"})
        self.assertTrue(document.record_and_apply(self.cards._name, self._card_values(document))["ids"])

    def test_wrong_provenance_or_period_is_still_rejected(self):
        document = self._document()
        for changes in ({"source_reference": "archive/different.pdf"},
                        {"source_sha256": "f" * 64},
                        {"valid_to": "2026-01-01"}):
            self._reject(document, self._card_values(document, **changes))

    def test_other_company_cannot_supply_the_projection(self):
        other = self.env["res.company"].create({"name": "Other synthetic company"})
        document = self._document(company_id=other.id, employee_ids=[])
        self._reject(document, self._card_values(document), expected="another company")

    def test_failed_application_does_not_unlock_previously_recorded_source(self):
        document = self._document()
        document.action_record()
        before = self.cards.search_count([])
        try:
            document.record_and_apply(self.cards._name,
                                      self._card_values(document, source_reference="archive/wrong.pdf"))
        except ValidationError:
            pass
        else:
            self.fail("Bad source reference must be rejected")
        self.assertEqual(self.cards.search_count([]), before)
        self.assertEqual(document.state, "recorded")
        with self.assertRaises(UserError):
            document.write({"document_type": "different"})

    def test_company_write_rolls_back_every_draft_when_one_type_is_incompatible(self):
        ccss = self._document("ccss", authority="ccss", document_type="generic_notice",
            accounting_domain="payroll_social", employee_ids=[], facts=[
                {"fact_key": "ccss_employer_matricule", "value_type": "text", "value_text": "2000000000001"},
                {"fact_key": "seculine_id", "value_type": "text", "value_text": "TST001"},
            ])
        acd = self._document("acd", document_type="acd_employer_identifier_notice",
            employee_ids=[], facts=[
                {"fact_key": "acd_employer_identifier", "value_type": "text", "value_text": "ACD-TST-001"},
            ])
        documents = ccss | acd
        values = {"lu_ccss_employer_matricule": "2000000000001", "lu_seculine_id": "TST001",
                  "lu_ccss_registration_document_id": ccss.id,
                  "lu_acd_employer_identifier": "ACD-TST-001", "lu_acd_registration_document_id": acd.id}
        before = self.company.read(list(values))[0]
        try:
            documents.record_and_apply("res.company", values, self.company.ids)
        except ValidationError as error:
            self.assertIn("ccss_employer_registration", str(error))
        else:
            self.fail("Incompatible employer evidence must be rejected")
        self.assertEqual(documents.mapped("state"), ["draft", "draft"])
        self.assertEqual(self.company.read(list(values))[0], before)
        ccss.write({"document_type": "ccss_payroll_configuration_notice"})
        result = documents.record_and_apply("res.company", values, self.company.ids)
        self.assertEqual(result["operation"], "write")
        self.assertEqual(result["ids"], self.company.ids)
        self.assertEqual(documents.mapped("state"), ["recorded", "recorded"])
        self.assertEqual(self.company.lu_seculine_id, "TST001")
        self.assertEqual(self.company.lu_acd_registration_document_id, acd)
