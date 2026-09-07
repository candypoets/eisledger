import base64
import hashlib
import json
from datetime import datetime
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase

from ..models.lu_engine import _LU_ENGINE_INTERNAL


EMPLOYER_MATRICULE = "2000000000001"
SECULINE_ID = "TST001"
ACD_EMPLOYER_IDENTIFIER = "20240000123"


class TestLuxembourgPayrollExport(TransactionCase):
    def _document_values(self, **changes):
        payload = {
            "subscriber_matricule": EMPLOYER_MATRICULE, "seculine_id": SECULINE_ID,
            "records": [{"action": "1", "employer_matricule": EMPLOYER_MATRICULE,
                         "employee_matricule": "1990010112345", "period": "202501",
                         "incapacity_type": "1", "start": "20250106", "end": "20250110", "hours": 40}],
        }
        values = {"company_id": self.company.id, "export_type": "DECMAL",
                  "date_from": "2025-01-01", "date_to": "2025-01-31",
                  "document_payload_json": json.dumps(payload),
                  "document_evidence_json": json.dumps([{"reference": "archive/absence.pdf", "sha256": "a" * 64}])}
        values.update(changes)
        return values

    def test_independent_document_without_payslip_is_immutable(self):
        export = self.env["eisledger.lu.payroll.export"].create(self._document_values())
        export.action_prepare()
        self.assertEqual(export.state, "prepared")
        self.assertIn(b"202501;1;20250106;20250110;40", self._attachment_bytes(export))
        with self.assertRaises(UserError):
            export.write({"document_payload_json": "{}"})
        with self.assertRaises(UserError):
            export.attachment_id.write({"datas": base64.b64encode(b"changed")})
        action = export.action_new_version()
        successor = self.env["eisledger.lu.payroll.export"].browse(action["res_id"])
        self.assertEqual(successor.document_evidence_json, export.document_evidence_json)
        self.assertEqual(successor.document_payload_json, export.document_payload_json)

    def test_document_package_partial_success_and_idempotency(self):
        model = self.env["eisledger.lu.payroll.export"]
        requests = [{"key": "<message>:good", "values": self._document_values()},
                    {"key": "<message>:missing", "values": self._document_values(document_evidence_json="[]")}]
        result = model.prepare_document_package(requests)
        self.assertEqual([row["status"] for row in result], ["prepared", "needs_review"])
        self.assertEqual(result, model.prepare_document_package(requests))
        failed = model.browse(result[1]["export_id"])
        with self.assertRaises(UserError):
            failed.write({"document_evidence_json": requests[0]["values"]["document_evidence_json"]})
        with self.assertRaises(UserError):
            failed.unlink()
        requests[0]["values"]["date_to"] = "2025-02-28"
        conflict = model.prepare_document_package(requests)[0]
        self.assertEqual(conflict["status"], "needs_review")
        self.assertIn("different input", conflict["exception"])

    def test_document_company_mismatch_retains_exception_without_attachment(self):
        values = self._document_values()
        payload = json.loads(values["document_payload_json"])
        payload["records"][0]["employer_matricule"] = "9999999999999"
        values["document_payload_json"] = json.dumps(payload)
        export = self.env["eisledger.lu.payroll.export"].create(values)
        export.action_prepare()
        self.assertEqual(export.state, "draft")
        self.assertFalse(export.attachment_id)
        self.assertIn("employer", export.exception_details)

    def setUp(self):
        super().setUp()
        self.company = self.env.company
        self.company.write(
            {
                "country_id": self.env.ref("base.lu").id,
                "currency_id": self.env.ref("base.EUR").id,
                "lu_ccss_employer_matricule": EMPLOYER_MATRICULE,
                "lu_seculine_id": SECULINE_ID,
            }
        )

    def _statutory_payload(self, date_to="2025-01-31"):
        return {
            "date": date_to,
            "paid_hours": "173",
            "theoretical_hours": "173",
            "components": [
                {
                    "code": "LU_BASIC",
                    "amount": "3500.00",
                    "tax": "ordinary",
                    "social": "regular",
                    "cash": True,
                    "gross": True,
                    "decsal_category": "base",
                },
                {
                    "code": "LU_MONTHLY_ACCESSORY",
                    "amount": "125.50",
                    "tax": "ordinary",
                    "social": "regular",
                    "cash": True,
                    "gross": True,
                    "decsal_category": "accessory",
                },
                {
                    "code": "LU_OVERTIME_BASE",
                    "amount": "100.00",
                    "hours": "5",
                    "tax": "exempt",
                    "social": "overtime_base",
                    "cash": True,
                    "gross": True,
                    "decsal_category": "overtime",
                },
                {
                    "code": "LU_OVERTIME_PREMIUM",
                    "amount": "50.00",
                    "tax": "exempt",
                    "social": "none",
                    "cash": True,
                    "gross": True,
                    "decsal_category": "ignored",
                },
                {
                    "code": "LU_GRATUITY",
                    "amount": "200.00",
                    "tax": "nonperiodic",
                    "social": "gratuity",
                    "cash": True,
                    "gross": True,
                    "decsal_category": "gratuity_benefit",
                },
                {
                    "code": "LU_BENEFIT",
                    "amount": "50.00",
                    "tax": "ordinary",
                    "social": "benefit",
                    "cash": False,
                    "gross": True,
                    "decsal_category": "gratuity_benefit",
                },
            ],
        }

    def _statutory_result(self):
        return {
            "calculator_version": "transaction-test-v1",
            "amounts": {
                "GROSS": "4025.50",
                "EE_HEALTH": "120.00",
                "EE_PENSION": "300.00",
                "EE_DEPENDENCY": "40.00",
                "EE_SOCIAL_TOTAL_EXCL_DEPENDENCY": "420.00",
                "EE_OVERTIME_HEALTH_NONDEDUCTIBLE": "0.00",
                "EE_SOCIAL_DEDUCTIBLE": "420.00",
                "TAX_PERIODIC": "500.00",
                "TAX_NONPERIODIC": "50.00",
                "TAX_GROSS": "550.00",
                "CIS": "47.50",
                "CI_CO2": "15.20",
                "CISSM": "0.00",
                "CIM": "0.00",
                "AMVP": "0.00",
                "TAX_NET": "487.30",
            },
            "bases": {"pension": "3875.50"},
            "parameters": {"contributable_ceiling": "13518.68"},
            "warnings": [],
        }

    def _finalized_slip(
        self,
        *,
        reference="PS-2025-001",
        employee_matricule="1990010112345",
        snapshot_matricule=None,
        family_name="Doe",
        given_names="Jane Alice",
        residence_country="LU",
        date_from="2025-01-01",
        date_to="2025-01-31",
    ):
        employee = self.env["hr.employee"].create(
            {
                "name": "%s, %s" % (family_name, given_names),
                "company_id": self.company.id,
                "lu_ccss_matricule": employee_matricule,
                "lu_family_name": family_name,
                "lu_given_names": given_names,
                "lu_tax_residence_country_id": self.env.ref(
                    "base.%s" % residence_country.lower()
                ).id,
                "lu_identity_evidence_reference": "Synthetic test identity evidence",
                "lu_identity_evidence_sha256": "e" * 64,
            }
        )
        payslip = self.env["hr.payslip"].create(
            {
                "name": "Synthetic immutable January payroll",
                "employee_id": employee.id,
                "company_id": self.company.id,
                "date_from": date_from,
                "date_to": date_to,
            }
        )
        matricule = (
            employee_matricule
            if snapshot_matricule is None
            else snapshot_matricule
        )
        snapshot = {
            "schema_version": 1,
            "employer": {
                "name": self.company.name,
                "country": "LU",
                "currency": "EUR",
                "ccss_matricule": EMPLOYER_MATRICULE,
                "seculine_id": SECULINE_ID,
            },
            "employee": {
                "name": "%s, %s" % (family_name, given_names),
                "family_name": family_name,
                "given_names": given_names,
                "identification_id": employee_matricule,
                "ccss_matricule": matricule,
                "residence_country": residence_country,
                "identity_evidence_reference": "Synthetic test identity evidence",
                "identity_evidence_sha256": "e" * 64,
            },
            "period": {"from": date_from, "to": date_to},
            "number": reference,
        }
        payslip.with_context(lu_engine_internal=_LU_ENGINE_INTERNAL).write(
            {
                "number": reference,
                "state": "done",
                "lu_statutory_payload": json.dumps(
                    self._statutory_payload(date_to),
                    sort_keys=True,
                    separators=(",", ":"),
                ),
                "lu_statutory_result": json.dumps(
                    self._statutory_result(), sort_keys=True, separators=(",", ":")
                ),
                "lu_snapshot": json.dumps(
                    snapshot, sort_keys=True, separators=(",", ":")
                ),
                "lu_history_locked": True,
            }
        )
        return payslip

    def _export(self, export_type, payslips, **extra):
        values = {
            "company_id": self.company.id,
            "export_type": export_type,
            "date_from": "2025-01-01",
            "date_to": "2025-01-31",
            "payslip_ids": [(6, 0, payslips.ids)],
            "ccss_employer_matricule": EMPLOYER_MATRICULE,
            "seculine_id": SECULINE_ID,
        }
        values.update(extra)
        return self.env["eisledger.lu.payroll.export"].create(values)

    @staticmethod
    def _attachment_bytes(export):
        return base64.b64decode(export.attachment_id.datas or b"")

    def test_decsal_archives_exact_bytes_and_digest(self):
        payslip = self._finalized_slip()
        export = self._export("DECSAL", payslip)

        export.action_prepare()

        expected = (
            b"0;2000000000001;TST001\r\n"
            b"1;2000000000001;1990010112345;202501;350000;173;"
            b"12550;10000;5;25000;0;0;0;;;;;;;PS-2025-001\r\n"
        )
        artifact = self._attachment_bytes(export)
        self.assertEqual(artifact, expected)
        self.assertEqual(export.state, "prepared")
        self.assertEqual(export.source_format, "CCSS DECSAL.dta")
        self.assertEqual(export.source_version, "18.02.2026")
        self.assertEqual(export.included_payslip_count, 1)
        self.assertEqual(export.excluded_payslip_count, 0)
        self.assertFalse(export.exception_details)
        self.assertEqual(export.sha256, hashlib.sha256(expected).hexdigest())

    def test_decsal_excludes_current_month_at_archived_preparation_date(self):
        accepted = self._finalized_slip(reference="ACCEPTED-202501")
        current_month = self._finalized_slip(
            reference="REJECTED-202502",
            employee_matricule="1992020223456",
            date_from="2025-02-01",
            date_to="2025-02-28",
        )
        export = self._export(
            "DECSAL",
            accepted | current_month,
            date_from="2025-01-01",
            date_to="2025-02-28",
        )
        prepared_at = datetime(2025, 2, 15, 12, 0, 0)

        with patch.object(
            type(export), "_preparation_timestamp", return_value=prepared_at
        ):
            action = export.action_prepare()

        artifact = self._attachment_bytes(export)
        self.assertIn(b"ACCEPTED-202501", artifact)
        self.assertNotIn(b"REJECTED-202502", artifact)
        self.assertEqual(export.included_payslip_count, 1)
        self.assertEqual(export.excluded_payslip_count, 1)
        self.assertEqual(export.prepared_at, prepared_at)
        self.assertIn(
            "[REJECTED-202502] DECSAL reference period 202502 is later than "
            "the latest CCSS-accepted period 202501 at preparation date 2025-02-15",
            export.exception_details,
        )
        self.assertEqual(action["params"]["type"], "warning")

    def test_decsal_review_preview_includes_current_month_but_is_not_submittable(self):
        current_month = self._finalized_slip(
            reference="PREVIEW-202502",
            date_from="2025-02-01",
            date_to="2025-02-28",
        )
        export = self._export(
            "DECSAL_REVIEW",
            current_month,
            date_from="2025-02-01",
            date_to="2025-02-28",
        )
        prepared_at = datetime(2025, 2, 15, 12, 0, 0)

        with patch.object(
            type(export), "_preparation_timestamp", return_value=prepared_at
        ):
            export.action_prepare()

        artifact = self._attachment_bytes(export)
        self.assertIn(b"PREVIEW-202502", artifact)
        self.assertEqual(export.included_payslip_count, 1)
        self.assertEqual(export.excluded_payslip_count, 0)
        self.assertFalse(export.exception_details)
        self.assertIn("NOT SUBMISSION-ELIGIBLE", export.source_format)
        self.assertEqual(export.sha256, hashlib.sha256(artifact).hexdigest())

    def test_rpc_context_cannot_bypass_export_or_artifact_immutability(self):
        payslip = self._finalized_slip(reference="FORGED-CONTEXT-001")
        export = self._export("DECSAL", payslip)
        export.action_prepare()

        attempts = (
            (
                "prepared export inputs",
                lambda: export.with_context(
                    lu_payroll_export_internal=True
                ).write({"date_to": "2025-01-30"}),
            ),
            (
                "generated export metadata",
                lambda: export.with_context(
                    lu_payroll_export_internal=True
                ).write({"sha256": "f" * 64}),
            ),
            (
                "prepared artifact",
                lambda: export.attachment_id.with_context(
                    lu_payroll_export_internal=True
                ).write({"datas": base64.b64encode(b"forged artifact")}),
            ),
            (
                "artifact publication",
                lambda: export.attachment_id.with_context(
                    lu_payroll_export_internal=True
                ).write({"public": True}),
            ),
        )
        for label, attempt in attempts:
            with self.subTest(target=label), self.assertRaises(UserError):
                attempt()

        with self.assertRaises(UserError), self.env.cr.savepoint():
            self.env["eisledger.lu.payroll.export"].with_context(
                lu_payroll_export_internal=True
            ).create(
                {
                    "company_id": self.company.id,
                    "export_type": "DECSAL",
                    "date_from": "2025-01-01",
                    "date_to": "2025-01-31",
                    "state": "prepared",
                    "sha256": "f" * 64,
                }
            )

    def test_rts_preparation_cannot_self_attest_review_and_can_be_versioned(self):
        payslip = self._finalized_slip(reference="RTS-2025-001")
        export = self._export(
            "RTS_REVIEW",
            payslip,
            authority_employer_identifier=ACD_EMPLOYER_IDENTIFIER,
        )

        export.action_prepare()
        first_attachment = export.attachment_id
        first_artifact = self._attachment_bytes(export)
        self.assertIn(b"EISLEDGER_LU_RTS_REVIEW", first_artifact)
        self.assertIn(b"NOT AN AUTHORITY SUBMISSION", first_artifact)
        self.assertIn(b"550.00,62.70,487.30", first_artifact)
        self.assertEqual(export.sha256, hashlib.sha256(first_artifact).hexdigest())

        with self.assertRaises(UserError):
            export.action_mark_reviewed()
        self.assertEqual(export.state, "prepared")
        self.assertFalse(export.reviewed_by_id)
        self.assertFalse(export.reviewed_at)
        with self.assertRaises(UserError):
            first_attachment.write({"datas": base64.b64encode(b"tampered")})
        with self.assertRaises(UserError):
            export.write({"date_to": "2025-02-28"})

        action = export.action_new_version()
        successor = self.env["eisledger.lu.payroll.export"].browse(action["res_id"])
        self.assertEqual(successor.state, "draft")
        self.assertEqual(successor.version, 2)
        self.assertEqual(successor.supersedes_id, export)
        self.assertEqual(export.state, "prepared")

        successor.action_prepare()
        self.assertEqual(successor.state, "prepared")
        self.assertEqual(export.state, "superseded")
        self.assertEqual(export.superseded_by_id, successor)
        self.assertNotEqual(successor.attachment_id, first_attachment)
        self.assertEqual(self._attachment_bytes(successor), first_artifact)
        self.assertEqual(successor.sha256, export.sha256)
        with self.assertRaises(UserError):
            first_attachment.unlink()

    def test_failed_draft_successor_is_reused_on_exact_retry(self):
        valid = self._finalized_slip(reference="VERSION-VALID-001")
        invalid = self._finalized_slip(
            reference="VERSION-INVALID-002",
            employee_matricule="1992020223456",
            snapshot_matricule=False,
        )
        predecessor = self._export("DECSAL", valid)
        predecessor.action_prepare()
        first_action = predecessor.action_new_version()
        successor = self.env["eisledger.lu.payroll.export"].browse(
            first_action["res_id"]
        )
        successor.write({"payslip_ids": [(6, 0, invalid.ids)]})

        successor.action_prepare()

        self.assertEqual(successor.state, "draft")
        self.assertFalse(successor.attachment_id)
        self.assertTrue(successor.exception_details)
        retry_action = predecessor.action_new_version()
        self.assertEqual(retry_action["res_id"], successor.id)
        self.assertEqual(
            self.env["eisledger.lu.payroll.export"].search_count(
                [("supersedes_id", "=", predecessor.id)]
            ),
            1,
        )

    def test_ecsp_uses_snapshotted_legal_identity_and_residence(self):
        payslip = self._finalized_slip(
            reference="ECSP-2025-001",
            family_name="Muller",
            given_names="Anna Maria",
            residence_country="LU",
        )
        export = self._export(
            "ECSP_PREPARATION",
            payslip,
            date_from="2025-01-01",
            date_to="2025-12-31",
            authority_employer_identifier=ACD_EMPLOYER_IDENTIFIER,
        )

        export.action_prepare()

        artifact = self._attachment_bytes(export)
        payload = json.loads(artifact.decode("utf-8"))
        self.assertEqual(payload["artifact_status"], "NOT AN AUTHORITY SUBMISSION")
        self.assertFalse(payload["authority_submission"])
        self.assertFalse(payload["annual_salary_certificate"])
        self.assertFalse(payload["schema_valid_authority_xml"])
        self.assertEqual(payload["employer_identifier"], ACD_EMPLOYER_IDENTIFIER)
        self.assertEqual(len(payload["employees"]), 1)
        employee = payload["employees"][0]["preparation"]
        self.assertEqual(employee["employee"]["family_name"], "Muller")
        self.assertEqual(employee["employee"]["given_names"], "Anna Maria")
        self.assertEqual(employee["employee"]["identifier"], "1990010112345")
        segment = employee["residence_segments"][0]
        self.assertEqual(segment["residence_country"], "LU")
        self.assertEqual(segment["gross_remuneration_control_total"], "4025.50")
        self.assertEqual(segment["tax_withheld_before_credits"], "550.00")
        self.assertEqual(
            segment["tax_credits"],
            {
                "CICO2": "15.20",
                "CIM": "0.00",
                "CIS": "47.50",
                "CISSM": "0.00",
                "total": "62.70",
            },
        )
        self.assertEqual(
            segment["social_contributions"],
            {
                "csnd_overtime_nondeductible": "0.00",
                "csto_total_excluding_dependency": "420.00",
                "deductible_after_csnd": "420.00",
                "dependency_contribution_included": False,
            },
        )
        self.assertEqual(export.sha256, hashlib.sha256(artifact).hexdigest())

    def test_invalid_slip_is_excluded_without_losing_valid_employees(self):
        first = self._finalized_slip(
            reference="VALID-001", employee_matricule="1990010112345"
        )
        second = self._finalized_slip(
            reference="VALID-002", employee_matricule="1992020223456"
        )
        invalid = self._finalized_slip(
            reference="INVALID-003",
            employee_matricule="1993030334567",
            snapshot_matricule=False,
        )
        export = self._export("DECSAL", first | second | invalid)

        action = export.action_prepare()

        artifact = self._attachment_bytes(export)
        self.assertEqual(export.state, "prepared")
        self.assertEqual(export.included_payslip_count, 2)
        self.assertEqual(export.excluded_payslip_count, 1)
        self.assertEqual(artifact.count(b"\r\n"), 3)
        self.assertIn(b"VALID-001", artifact)
        self.assertIn(b"VALID-002", artifact)
        self.assertNotIn(b"INVALID-003", artifact)
        self.assertIn("INVALID-003", export.exception_details)
        self.assertIn("employee_matricule", export.exception_details)
        self.assertEqual(action["params"]["type"], "warning")
