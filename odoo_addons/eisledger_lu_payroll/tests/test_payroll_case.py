import base64
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from unittest.mock import patch
from decimal import Decimal
from decimal import Decimal

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from ..models.lu_engine import _LU_ENGINE_INTERNAL


@tagged("post_install", "-at_install")
class TestLuxembourgPayrollPreparationCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write(
            {
                "country_id": cls.env.ref("base.lu").id,
                "currency_id": cls.env.ref("base.EUR").id,
            }
        )
        ccss_document_id = cls.env[
            "eisledger.authority.document"
        ].ingest_document(
            {
                "name": "CCSS payroll registration test notice",
                "company_id": cls.company.id,
                "authority": "ccss",
                "document_type": "ccss_payroll_configuration_notice",
                "accounting_domain": "payroll_social",
                "source_message_id": "<ccss-company@tests.eisledger.invalid>",
                "archive_path": "archive/payroll_social/2025/ccss-company.pdf",
                "source_sha256": "1" * 64,
                "source_filename": "ccss-company.pdf",
                "source_mimetype": "application/pdf",
                "received_at": "2025-01-02 08:00:00",
                "effective_from": "2025-01-01",
                "facts": [
                    {
                        "fact_key": "ccss_employer_matricule",
                        "value_type": "text",
                        "value_text": "2000000000001",
                    },
                    {
                        "fact_key": "seculine_id",
                        "value_type": "text",
                        "value_text": "CAS001",
                    },
                    {
                        "fact_key": "mde_class",
                        "value_type": "text",
                        "value_text": "1",
                    },
                ],
            }
        )
        aaa_document_id = cls.env[
            "eisledger.authority.document"
        ].ingest_document(
            {
                "name": "AAA factor test notice",
                "company_id": cls.company.id,
                "authority": "aaa",
                "document_type": "aaa_bonus_malus_notice",
                "accounting_domain": "payroll_social",
                "source_message_id": "<aaa-company@tests.eisledger.invalid>",
                "archive_path": "archive/payroll_social/2025/aaa-company.pdf",
                "source_sha256": "2" * 64,
                "source_filename": "aaa-company.pdf",
                "source_mimetype": "application/pdf",
                "received_at": "2025-01-02 08:01:00",
                "effective_from": "2025-01-01",
                "facts": [
                    {
                        "fact_key": "accident_factor",
                        "value_type": "decimal",
                        "value_decimal": "1.0",
                    }
                ],
            }
        )
        acd_document_id = cls.env[
            "eisledger.authority.document"
        ].ingest_document(
            {
                "name": "ACD employer identifier test notice",
                "company_id": cls.company.id,
                "authority": "acd",
                "document_type": "acd_employer_identifier_notice",
                "accounting_domain": "direct_tax",
                "source_message_id": "<acd-company@tests.eisledger.invalid>",
                "archive_path": "archive/direct_tax/2025/acd-company.pdf",
                "source_sha256": "3" * 64,
                "source_filename": "acd-company.pdf",
                "source_mimetype": "application/pdf",
                "received_at": "2025-01-02 08:02:00",
                "effective_from": "2025-01-01",
                "facts": [
                    {
                        "fact_key": "acd_employer_identifier",
                        "value_type": "text",
                        "value_text": "ACD-CASE-001",
                    }
                ],
            }
        )
        ccss_document = cls.env["eisledger.authority.document"].browse(
            ccss_document_id
        )
        aaa_document = cls.env["eisledger.authority.document"].browse(
            aaa_document_id
        )
        acd_document = cls.env["eisledger.authority.document"].browse(
            acd_document_id
        )
        (ccss_document | aaa_document | acd_document).action_record()
        cls.salary_expense = cls._account("Case gross expense", "698981", "expense")
        cls.employer_expense = cls._account(
            "Case employer expense", "698982", "expense"
        )
        cls.net_payable = cls._account(
            "Case net payable", "448981", "liability_payable", reconcile=True
        )
        cls.withholding_payable = cls._account(
            "Case tax payable", "448982", "liability_current"
        )
        cls.social_payable = cls._account(
            "Case social payable", "448983", "liability_current"
        )
        cls.benefit_clearing = cls._account(
            "Case benefit clearing", "448984", "liability_current"
        )
        cls.journal = cls.env["account.journal"].create(
            {
                "name": "LU payroll case test",
                "code": "LUCAS",
                "type": "general",
                "company_id": cls.company.id,
            }
        )
        cls.company.write(
            {
                "lu_ccss_employer_matricule": "2000000000001",
                "lu_seculine_id": "CAS001",
                "lu_acd_employer_identifier": "ACD-CASE-001",
                "lu_ccss_registration_document_id": ccss_document.id,
                "lu_acd_registration_document_id": acd_document.id,
                "lu_accident_factor_document_id": aaa_document.id,
                "lu_mde_class_document_id": ccss_document.id,
                "lu_accident_factor": 1.0,
                "lu_mde_class": "1",
                "lu_occupational_health_applicable": True,
                "lu_payroll_journal_id": cls.journal.id,
                "lu_salary_expense_account_id": cls.salary_expense.id,
                "lu_employer_contribution_expense_account_id": cls.employer_expense.id,
                "lu_net_salary_payable_account_id": cls.net_payable.id,
                "lu_withholding_payable_account_id": cls.withholding_payable.id,
                "lu_social_security_payable_account_id": cls.social_payable.id,
                "lu_benefit_clearing_account_id": cls.benefit_clearing.id,
            }
        )
        cls.structure = cls.env.ref("eisledger_lu_payroll.structure_lu_monthly")

    @classmethod
    def _account(cls, name, code, account_type, reconcile=False):
        return cls.env["account.account"].create(
            {
                "name": name,
                "code": code,
                "account_type": account_type,
                "reconcile": reconcile,
                "company_id": cls.company.id,
            }
        )

    def _employee(self, suffix, *, contract=True, wage=3500.0):
        employee = self.env["hr.employee"].create(
            {
                "name": "Payroll Case %s" % suffix,
                "company_id": self.company.id,
                "lu_ccss_matricule": ("19900101%05d" % (employee_number(suffix))),
                "lu_family_name": "Case%s" % suffix,
                "lu_given_names": "Test",
                "lu_tax_residence_country_id": self.env.ref("base.lu").id,
                "lu_identity_evidence_reference": "Archived identity fixture %s" % suffix,
                "lu_identity_evidence_sha256": hashlib.sha256(
                    ("identity:" + suffix).encode()
                ).hexdigest(),
            }
        )
        if not contract:
            return employee, self.env["hr.contract"]
        employment_contract = self.env["hr.contract"].create(
            {
                "name": "Employment %s" % suffix,
                "employee_id": employee.id,
                "company_id": self.company.id,
                "date_start": "2025-01-01",
                "wage": wage,
                "state": "open",
                "kanban_state": "done",
                "struct_id": self.structure.id,
                "resource_calendar_id": self.company.resource_calendar_id.id,
                "journal_id": self.journal.id,
                "lu_employment_scheme": "standard",
                "lu_minimum_wage_status": "adult_unqualified",
                "lu_minimum_wage_status_confirmed": True,
                "lu_standard_monthly_hours": 173.0,
                "lu_payroll_evidence_reference": "Archived contract fixture %s" % suffix,
                "lu_payroll_evidence_sha256": hashlib.sha256(
                    ("contract:" + suffix).encode()
                ).hexdigest(),
            }
        )
        card_digest = hashlib.sha256(("card:" + suffix).encode()).hexdigest()
        card_document_id = self.env[
            "eisledger.authority.document"
        ].ingest_document(
            {
                "name": "Electronic tax card %s" % suffix,
                "company_id": self.company.id,
                "authority": "acd",
                "document_type": "electronic_tax_card",
                "accounting_domain": "direct_tax",
                "source_message_id": "<tax-card-%s@tests.eisledger.invalid>" % suffix,
                "archive_path": "archive/direct_tax/2025/%s-tax-card.pdf" % suffix,
                "source_sha256": card_digest,
                "source_filename": "%s-tax-card.pdf" % suffix,
                "source_mimetype": "application/pdf",
                "received_at": "2025-01-02 09:00:00",
                "effective_from": "2025-01-01",
                "effective_to": "2025-12-31",
                "employee_ids": [employee.id],
            }
        )
        card_document = self.env["eisledger.authority.document"].browse(
            card_document_id
        )
        card_document.action_record()
        card = self.env["eisledger.lu.tax.card"].create(
            {
                "employee_id": employee.id,
                "company_id": self.company.id,
                "mode": "main",
                "tax_class": "2",
                "monthly_deduction": 115.0,
                "cis_eligible": True,
                "co2_credit_eligible": True,
                "cissm_eligible": True,
                "valid_from": "2025-01-01",
                "valid_to": "2025-12-31",
                "source_reference": card_document.archive_path,
                "source_sha256": card_digest,
                "authority_document_id": card_document.id,
            }
        )
        card.action_record()
        return employee, employment_contract

    def _run(self, suffix, date_from="2025-01-01", date_to="2025-01-31"):
        message_id = "<payroll-case-%s@tests.eisledger.invalid>" % suffix
        run = self.env["hr.payslip.run"].create(
            {
                "name": "Payroll case run %s" % suffix,
                "company_id": self.company.id,
                "date_start": date_from,
                "date_end": date_to,
                "struct_id": self.structure.id,
                "journal_id": self.journal.id,
                "lu_source_message_id": message_id,
            }
        )
        return run, message_id

    def _case(
        self,
        suffix,
        employee,
        *,
        date_from="2025-01-01",
        date_to="2025-01-31",
        run=True,
        payslip_run=None,
    ):
        message_id = None
        if payslip_run:
            message_id = payslip_run.lu_source_message_id
        elif run:
            payslip_run, message_id = self._run(suffix, date_from, date_to)
        else:
            message_id = "<payroll-case-%s@tests.eisledger.invalid>" % suffix
        return self.env["eisledger.lu.payroll.case"].create(
            {
                "company_id": self.company.id,
                "employee_id": employee.id,
                "date_from": date_from,
                "date_to": date_to,
                "source_message_id": message_id,
                "request_key": "payroll-case:%s" % suffix,
                "payslip_run_id": payslip_run.id if payslip_run else False,
                "structure_id": self.structure.id,
                "journal_id": self.journal.id,
            }
        )

    def test_batch_uses_captured_active_contract_roster_not_wizard_subset(self):
        first, _first_contract = self._employee("roster-first")
        second, _second_contract = self._employee("roster-second")
        run, _message_id = self._run("roster")
        self.assertEqual(
            set(run.lu_expected_employee_ids.ids), {first.id, second.id}
        )
        self.assertEqual(
            hashlib.sha256(run.lu_expected_roster_json.encode()).hexdigest(),
            run.lu_expected_roster_sha256,
        )

        wizard = self.env["hr.payslip.employees"].with_context(
            active_id=run.id,
            active_model="hr.payslip.run",
        ).create({"employee_ids": [Command.set(first.ids)]})
        wizard.compute_sheet()

        self.assertEqual(set(run.slip_ids.employee_id.ids), {first.id, second.id})
        attempted_ids = json.loads(
            run.lu_last_batch_attempt_id.employee_ids_snapshot
        )
        self.assertEqual(set(attempted_ids), {first.id, second.id})

        first_case = self._case(
            "roster-first", first, payslip_run=run
        )
        first_case.prepare_maximally()
        self.assertIn(
            "payroll_batch_roster_incomplete",
            first_case.latest_attempt_id.issue_ids.mapped("code"),
        )
        self.assertEqual(first_case.expert_review_readiness, "not_ready")
        self.assertEqual(
            first_case.build_review_package()["packages"][0]["status"],
            "not_ready",
        )

        second_case = self._case(
            "roster-second", second, payslip_run=run
        )
        (first_case | second_case).prepare_maximally()

        self.assertEqual(first_case.expert_review_readiness, "ready")
        self.assertEqual(second_case.expert_review_readiness, "ready")
        for case in first_case | second_case:
            package = case.build_review_package()["packages"][0]
            self.assertEqual(package["status"], "ready_for_expert_review")
            package_payload = json.loads(case.latest_review_package_id.payload_json)
            roster = package_payload["payslip"]["declaration_artifacts"]
            self.assertEqual(
                {artifact["type"] for artifact in roster},
                {"DECSAL", "RTS_REVIEW"},
            )

    def _authority_document(
        self,
        suffix,
        *,
        employee=None,
        state="recorded",
        authority="ccss",
        accounting_domain="payroll_social",
        document_type="ccss_contribution_notice",
        effective_from="2025-01-01",
        effective_to="2025-12-31",
        supersedes=None,
        supersession_reason=None,
    ):
        payload = {
            "name": "Payroll authority evidence %s" % suffix,
            "company_id": self.company.id,
            "authority": authority,
            "document_type": document_type,
            "accounting_domain": accounting_domain,
            "source_message_id": "<authority-%s@tests.eisledger.invalid>" % suffix,
            "archive_path": "archive/payroll_social/2025/%s.pdf" % suffix,
            "source_sha256": hashlib.sha256(("authority:" + suffix).encode()).hexdigest(),
            "source_filename": "%s.pdf" % suffix,
            "source_mimetype": "application/pdf",
            "received_at": "2025-01-02 09:00:00",
            "effective_from": effective_from,
            "effective_to": effective_to,
            "employee_ids": [employee.id] if employee else [],
        }
        if supersedes:
            payload.update(
                {
                    "supersedes_id": supersedes.id,
                    "supersession_reason": supersession_reason,
                }
            )
        document_id = self.env["eisledger.authority.document"].ingest_document(payload)
        document = self.env["eisledger.authority.document"].browse(document_id)
        if state == "recorded":
            document.action_record()
        return document

    def test_post_finalization_ccss_reconciliation_is_versioned_and_packaged(self):
        employee, contract = self._employee("ccss-late", wage=20000.0)
        january_case = self._case("ccss-late-january", employee)
        january_case.prepare_maximally()
        self.assertEqual(january_case.payslip_id.state, "done")

        contract.write({"wage": 7000.0})
        february_run, _message_id = self._run(
            "ccss-late-february", "2025-02-01", "2025-02-28"
        )
        wizard = self.env["hr.payslip.employees"].create(
            {"employee_ids": [Command.set(employee.ids)]}
        )
        february, _outcome = wizard._lu_prepare_employee(february_run, employee)
        self.assertIn(
            "cumulative CCSS ceiling catch-up",
            february.lu_finalization_blockers,
        )
        february.write(
            {
                "lu_ccss_reconciliation_status": "prepared_pending_statement",
                "lu_ccss_reconciliation_note": (
                    "The later CCSS statement had not yet been issued; the "
                    "cumulative calculation was retained for expert review."
                ),
            }
        )
        february.compute_sheet()
        february_case = self._case(
            "ccss-late-february",
            employee,
            date_from="2025-02-01",
            date_to="2025-02-28",
            payslip_run=february_run,
        )
        february_case.prepare_maximally()
        self.assertEqual(february.state, "done")
        self.assertEqual(
            february.lu_ccss_reconciliation_status,
            "prepared_pending_statement",
        )

        immutable_before = {
            "input": february.lu_input_digest,
            "output": february.lu_output_digest,
            "snapshot": february.lu_snapshot,
            "status": february.lu_ccss_reconciliation_status,
            "document_id": february.lu_ccss_reconciliation_document_id.id,
            "note": february.lu_ccss_reconciliation_note,
        }
        statement = self._authority_document(
            "ccss-late-statement",
            employee=employee,
            document_type="ccss_calculation_statement",
            effective_from="2025-02-01",
            effective_to="2025-02-28",
        )
        note = (
            "The retained cumulative contribution bases and amounts agree to "
            "the later archived CCSS calculation statement."
        )
        first_id = february.record_lu_ccss_reconciliation(statement.id, note)
        self.assertEqual(
            february.record_lu_ccss_reconciliation(statement.id, note),
            first_id,
        )
        first = self.env["eisledger.lu.ccss.reconciliation"].browse(first_id)
        self.assertEqual(first.version, 1)
        self.assertTrue(first._assert_integrity())
        self.assertEqual(
            immutable_before,
            {
                "input": february.lu_input_digest,
                "output": february.lu_output_digest,
                "snapshot": february.lu_snapshot,
                "status": february.lu_ccss_reconciliation_status,
                "document_id": february.lu_ccss_reconciliation_document_id.id,
                "note": february.lu_ccss_reconciliation_note,
            },
        )

        february_case.prepare_maximally()
        issue_codes = february_case.latest_attempt_id.issue_ids.mapped("code")
        self.assertIn(
            "ccss_cumulative_catchup_reconciled_post_finalization", issue_codes
        )
        self.assertNotIn("ccss_cumulative_catchup_statement_pending", issue_codes)
        package_result = february_case.build_review_package()["packages"][0]
        self.assertEqual(package_result["status"], "ready_for_expert_review")
        package_payload = json.loads(
            february_case.latest_review_package_id.payload_json
        )
        snapshots = package_payload["payslip"][
            "post_finalization_ccss_reconciliations"
        ]
        self.assertEqual([item["id"] for item in snapshots], [first.id])
        self.assertEqual(snapshots[0]["payload_sha256"], first.payload_sha256)

        corrected_statement = self._authority_document(
            "ccss-late-statement-corrected",
            employee=employee,
            document_type="ccss_calculation_statement",
            effective_from="2025-02-01",
            effective_to="2025-02-28",
            supersedes=statement,
            supersession_reason=(
                "CCSS issued a corrected calculation statement for the period."
            ),
        )
        february_case.prepare_maximally()
        self.assertIn(
            "ccss_post_finalization_reconciliation_update_required",
            february_case.latest_attempt_id.issue_ids.mapped("code"),
        )
        second_id = february.record_lu_ccss_reconciliation(
            corrected_statement.id,
            (
                "The corrected statement agrees to the retained cumulative "
                "bases and replaces the first reconciliation evidence."
            ),
            supersession_reason=(
                "The authority replaced its first statement with a corrected version."
            ),
        )
        second = self.env["eisledger.lu.ccss.reconciliation"].browse(second_id)
        self.assertEqual(second.version, 2)
        self.assertEqual(second.supersedes_id, first)
        self.assertEqual(first.superseded_by_ids, second)
        self.assertTrue(second._assert_integrity())

        february_case.prepare_maximally()
        february_case.build_review_package()
        package_payload = json.loads(
            february_case.latest_review_package_id.payload_json
        )
        snapshots = package_payload["payslip"][
            "post_finalization_ccss_reconciliations"
        ]
        self.assertEqual([item["version"] for item in snapshots], [1, 2])
        self.assertFalse(snapshots[0]["active"])
        self.assertTrue(snapshots[1]["active"])
        self.assertFalse(snapshots[0]["statement_is_active_for_period"])
        self.assertTrue(snapshots[1]["statement_is_active_for_period"])

        for operation in (
            lambda: first.write({"note": "tampered reconciliation"}),
            first.unlink,
            first.copy,
        ):
            with self.assertRaises(UserError):
                operation()
        with self.assertRaises(UserError):
            self.env["eisledger.lu.ccss.reconciliation"].with_context(
                lu_ccss_reconciliation_internal=True
            ).create({})

        reversal_action = february.refund_sheet()
        reversal = self.env["hr.payslip"].browse(reversal_action["res_id"])
        self.assertEqual(reversal.lu_ccss_reconciliation_status, "pending")
        self.assertFalse(reversal.lu_ccss_reconciliation_record_ids)

    def test_negative_net_ccss_catchup_stays_draft_for_agent_recovery(self):
        employee, contract = self._employee("negative-net", wage=20000.0)
        january_case = self._case("negative-net-january", employee)
        january_case.prepare_maximally()
        self.assertEqual(january_case.payslip_id.state, "done")

        contract.write({"wage": 1000.0})
        february_run, _message_id = self._run(
            "negative-net-february", "2025-02-01", "2025-02-28"
        )
        wizard = self.env["hr.payslip.employees"].create(
            {"employee_ids": [Command.set(employee.ids)]}
        )
        february, _outcome = wizard._lu_prepare_employee(
            february_run, employee
        )
        february.write(
            {
                "lu_ccss_reconciliation_status": "prepared_pending_statement",
                "lu_ccss_reconciliation_note": (
                    "The later CCSS statement had not yet been issued; the "
                    "cumulative calculation was retained for expert review."
                ),
            }
        )
        february.compute_sheet()

        statutory_result = json.loads(february.lu_statutory_result)
        self.assertLess(Decimal(statutory_result["amounts"]["NET"]), 0)
        exception_payload = json.loads(february.lu_exception_payload)
        structured_issue = next(
            issue
            for issue in exception_payload["issues"]
            if issue["code"] == "negative_net_pay_recovery_required"
        )
        self.assertEqual(structured_issue["category"], "agent_action")
        self.assertEqual(
            structured_issue["affected_output"],
            "payslip_finalization_and_payment",
        )
        self.assertTrue(structured_issue["blocks_finalization"])
        self.assertIsNone(structured_issue["required_document_type"])
        self.assertIn("employee receivable", february.lu_finalization_blockers)

        with self.assertRaisesRegex(
            UserError, "employee receivable"
        ), self.env.cr.savepoint():
            february.action_payslip_done()
        self.assertIn(february.state, {"draft", "verify"})
        self.assertFalse(february.move_id)
        self.assertFalse(february.lu_history_locked)

        february_case = self._case(
            "negative-net-february",
            employee,
            date_from="2025-02-01",
            date_to="2025-02-28",
            payslip_run=february_run,
        )
        result = february_case.prepare_maximally()["cases"][0]
        issue_by_code = {
            issue.code: issue
            for issue in february_case.latest_attempt_id.issue_ids
        }

        self.assertNotEqual(result["outcome"], "failed")
        self.assertEqual(february_case.payslip_id, february)
        self.assertIn(february.state, {"draft", "verify"})
        self.assertTrue(february.lu_statutory_result)
        self.assertFalse(february.move_id)
        self.assertIn("negative_net_pay_recovery_required", issue_by_code)
        recovery_issue = issue_by_code["negative_net_pay_recovery_required"]
        self.assertEqual(recovery_issue.category, "agent_action")
        self.assertTrue(recovery_issue.blocks_finalization)
        self.assertFalse(recovery_issue.required_document_type)
        self.assertFalse(recovery_issue.client_safe_request)
        self.assertNotIn("payslip_finalization_failed", issue_by_code)
        self.assertEqual(february_case.client_input_state, "not_needed")
        self.assertEqual(february_case.expert_review_readiness, "not_ready")
        self.assertEqual(
            february_case.build_review_package()["packages"][0]["status"],
            "not_ready",
        )

    def test_ordinary_case_prepares_and_package_is_idempotent(self):
        employee, _contract = self._employee("ordinary")
        case = self._case("ordinary", employee)

        result = case.prepare_maximally()

        self.assertEqual(result["cases"][0]["outcome"], "finalized")
        self.assertEqual(case.preparation_state, "prepared")
        self.assertEqual(case.client_input_state, "not_needed")
        self.assertEqual(case.expert_review_readiness, "ready")
        self.assertTrue(case.payslip_id)
        self.assertTrue(case.payslip_id.lu_statutory_result)
        self.assertEqual(case.payslip_id.state, "done")
        self.assertTrue(case.payslip_id.lu_history_locked)
        self.assertEqual(case.payslip_id.move_id.state, "posted")
        self.assertTrue(case.payslip_id.lu_payslip_pdf_attachment_id)
        self.assertTrue(case.payslip_id.lu_payslip_pdf_sha256)
        self.assertEqual(len(case.attempt_ids), 1)

        first = case.build_review_package()
        second = case.build_review_package()
        self.assertEqual(first["packages"][0]["status"], "ready_for_expert_review")
        self.assertEqual(
            first["packages"][0]["package_id"],
            second["packages"][0]["package_id"],
        )
        self.assertEqual(len(case.review_package_ids), 1)
        package = case.latest_review_package_id
        self.assertEqual(package.state, "ready_for_expert_review")
        self.assertNotIn("expert_reviewed", dict(package._fields["state"].selection))
        self.assertNotIn("submitted", dict(package._fields["state"].selection))
        package_payload = json.loads(package.payload_json)
        payslip_snapshot = package_payload["payslip"]
        self.assertTrue(payslip_snapshot["statutory_input"]["payload"])
        self.assertTrue(payslip_snapshot["statutory_result"]["payload"]["amounts"])
        self.assertTrue(payslip_snapshot["calculation_trace"]["payload"])
        self.assertTrue(payslip_snapshot["salary_lines"])
        self.assertTrue(payslip_snapshot["accounting"]["balanced"])
        self.assertTrue(payslip_snapshot["payslip_pdf"]["digest_matches"])
        self.assertEqual(
            {item["type"] for item in payslip_snapshot["declaration_artifacts"]},
            {"DECSAL", "RTS_REVIEW"},
        )

        inspected = case.inspect()["cases"][0]
        self.assertEqual(inspected["payslip"]["id"], case.payslip_id.id)
        self.assertEqual(
            inspected["latest_review_package"]["payload_sha256"],
            package.payload_sha256,
        )

    def test_cached_payslip_pdf_prints_employer_without_header_configuration(self):
        # A skip is NOT a native rendering pass; deployment validation requires
        # pdftotext + wkhtmltopdf and this exact test on a synthetic database.
        if not shutil.which("pdftotext"):
            self.skipTest("Real payslip rendering verification requires pdftotext")
        employer = "Employer Rendering Fixture SARL"
        self.company.write({"name": employer, "report_header": False, "report_footer": False})
        employee, _contract = self._employee("employer-render")
        case = self._case("employer-render", employee)
        result = case.with_context(force_report_rendering=True, lang="en_US").prepare_maximally()
        self.assertEqual(result["cases"][0]["outcome"], "finalized")
        slip = case.payslip_id
        pdf = base64.b64decode(slip.lu_payslip_pdf_attachment_id.datas)
        self.assertTrue(pdf.startswith(b"%PDF-"), "Expected PDF, not Odoo test-mode HTML")
        self.assertEqual(hashlib.sha256(pdf).hexdigest(), slip.lu_payslip_pdf_sha256)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "payslip.pdf"
            path.write_bytes(pdf)
            extraction = subprocess.run(["pdftotext", str(path), "-"],
                                        capture_output=True, text=True, timeout=30)
            self.assertEqual(extraction.returncode, 0, extraction.stderr)
        self.assertIn("Employer: " + employer, " ".join(extraction.stdout.split()))
        # No TEST/SIMULATION watermark requirement: provenance is retained
        # outside the immutable generated document by the test runtime.

    def test_recorded_email_evidence_matching_is_exact_and_snapshotted(self):
        employee, _contract = self._employee("evidence")
        other_employee, _other_contract = self._employee(
            "evidence-other", contract=False
        )
        case = self._case("evidence", employee)
        baseline_ids = set(case._matching_authority_documents().ids)
        matching = self._authority_document("matching", employee=employee)
        company_wide = self._authority_document("company-wide")
        self._authority_document("other-employee", employee=other_employee)
        self._authority_document(
            "wrong-period",
            employee=employee,
            effective_from="2024-01-01",
            effective_to="2024-12-31",
        )
        self._authority_document(
            "wrong-domain", employee=employee, accounting_domain="direct_tax"
        )
        self._authority_document("still-draft", employee=employee, state="draft")

        case.prepare_maximally()

        expected_ids = baseline_ids | {matching.id, company_wide.id}
        self.assertEqual(set(case.authority_document_ids.ids), expected_ids)
        self.assertEqual(
            set(case.latest_attempt_id.authority_document_ids.ids), expected_ids
        )
        snapshot = json.loads(case.latest_attempt_id.payload_json)[
            "authority_documents"
        ]
        matching_snapshot = next(item for item in snapshot if item["id"] == matching.id)
        self.assertEqual(matching_snapshot["source_message_id"], matching.source_message_id)
        self.assertEqual(matching_snapshot["archive_path"], matching.archive_path)
        self.assertEqual(matching_snapshot["source_key"], matching.source_key)
        self.assertEqual(matching_snapshot["source_sha256"], matching.source_sha256)
        self.assertEqual(matching_snapshot["document_digest"], matching.document_digest)
        case.build_review_package()
        self.assertEqual(
            set(case.latest_review_package_id.authority_document_ids.ids), expected_ids
        )
        package_snapshot = json.loads(case.latest_review_package_id.payload_json)[
            "authority_documents"
        ]
        self.assertEqual(
            {
                (item["source_message_id"], item["archive_path"], item["source_sha256"])
                for item in package_snapshot
            },
            {
                (
                    document.source_message_id,
                    document.archive_path,
                    document.source_sha256,
                )
                for document in self.env["eisledger.authority.document"].browse(
                    sorted(expected_ids)
                )
            },
        )

    def test_superseded_a1_classification_does_not_satisfy_current_case(self):
        employee, contract = self._employee("corrected-a1")
        case = self._case("corrected-a1", employee)
        original = self._authority_document(
            "corrected-a1-original",
            employee=employee,
            document_type="a1_certificate",
        )
        correction = self._authority_document(
            "corrected-a1-successor",
            employee=employee,
            document_type="ccss_contribution_notice",
            supersedes=original,
            supersession_reason=(
                "CCSS corrected the classification; this is not an A1 decision."
            ),
        )

        matching = case._matching_authority_documents()

        self.assertNotIn(original, matching)
        self.assertIn(correction, matching)
        self.assertFalse(
            matching.filtered(
                lambda document: case._authority_document_type_matches(
                    document, "a1_decision"
                )
            )
        )
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            contract.write({"lu_social_authority_document_id": original.id})

    def test_partial_period_failure_is_retained_as_agent_work(self):
        employee, _contract = self._employee("partial")
        case = self._case(
            "partial",
            employee,
            date_from="2025-01-15",
            date_to="2025-01-31",
        )

        result = case.prepare_maximally()

        self.assertEqual(result["cases"][0]["outcome"], "failed")
        self.assertEqual(case.preparation_state, "failed")
        self.assertFalse(case.payslip_id)
        self.assertEqual(len(case.attempt_ids), 1)
        issue = case.latest_attempt_id.issue_ids
        self.assertEqual(issue.category, "agent_action")
        self.assertEqual(issue.code, "unsupported_partial_period")
        self.assertEqual(case.expert_review_readiness, "not_ready")
        package_result = case.build_review_package()["packages"][0]
        self.assertEqual(package_result["status"], "not_ready")
        self.assertFalse(case.review_package_ids)

    def test_cancelled_payslip_cannot_be_reused_or_packaged_for_review(self):
        employee, _contract = self._employee("cancelled")
        case = self._case("cancelled", employee)
        payslip, _outcome = case._prepare_current_payslip()
        payslip.action_payslip_cancel()
        self.assertEqual(payslip.state, "cancel")
        self.assertFalse(case.payslip_id)

        for label, mutation in (
            ("reopen", payslip.action_payslip_draft),
            ("edit", lambda: payslip.write({"name": "tampered cancelled payroll"})),
            ("delete", payslip.unlink),
        ):
            with self.subTest(mutation=label), self.assertRaises(UserError):
                mutation()
        self.assertTrue(payslip.exists())

        result = case.prepare_maximally()["cases"][0]

        self.assertEqual(result["outcome"], "failed")
        self.assertEqual(payslip.state, "cancel")
        self.assertEqual(case.preparation_state, "failed")
        self.assertEqual(case.expert_review_readiness, "not_ready")
        self.assertFalse(case.payslip_id)
        self.assertEqual(case.latest_attempt_id.issue_ids.category, "agent_action")
        self.assertTrue(case.latest_attempt_id.issue_ids.blocks_finalization)
        package_result = case.build_review_package()["packages"][0]
        self.assertEqual(package_result["status"], "not_ready")
        self.assertFalse(case.review_package_ids)

    def test_invalid_or_empty_structured_exception_payload_fails_closed(self):
        samples = (
            ("malformed", "{not-json", "invalid_structured_exception_payload"),
            ("empty", "{}", "empty_structured_exception_payload"),
        )
        for suffix, raw_payload, expected_code in samples:
            with self.subTest(payload=suffix):
                employee, _contract = self._employee("payload-%s" % suffix)
                case = self._case("payload-%s" % suffix, employee)
                payslip, _outcome = case._prepare_current_payslip()
                payslip.with_context(lu_engine_internal=_LU_ENGINE_INTERNAL).write(
                    {
                        "lu_exception_state": "needs_agent_action",
                        "lu_exception_payload": raw_payload,
                    }
                )
                documents = case._matching_authority_documents()
                issues = case._structured_payslip_issues(payslip, documents)

                self.assertEqual(len(issues), 1)
                self.assertEqual(issues[0]["category"], "agent_action")
                self.assertEqual(issues[0]["code"], expected_code)
                self.assertTrue(issues[0]["blocks_finalization"])
                self.assertFalse(issues[0]["client_safe_request"])
                attempt = case._create_attempt(
                    "resumed", payslip, documents, issues
                )
                self.assertEqual(attempt.issue_ids.category, "agent_action")
                self.assertEqual(case.expert_review_readiness, "not_ready")
                self.assertEqual(
                    case.build_review_package()["packages"][0]["status"],
                    "not_ready",
                )
                self.assertFalse(case.review_package_ids)

    def test_structured_mixed_issues_preserve_category_code_and_blocking(self):
        employee, _contract = self._employee("mixed-issues")
        case = self._case("mixed-issues", employee)
        case.prepare_maximally()
        tax_card_evidence = self._authority_document(
            "mixed-tax-card", employee=employee, document_type="tax_card"
        )
        payload = {
            "schema_version": 1,
            "state": "needs_client_input",
            "issues": [
                {
                    "category": "client_document",
                    "code": "tax_card_missing",
                    "affected_output": "wage_tax",
                    "required_fact_or_document": "Electronic tax card",
                    "required_document_type": "tax_card",
                    "client_safe_request": "Please provide the electronic tax card.",
                    "technical_details": "Tax card not applied.",
                    "blocks_finalization": False,
                },
                {
                    "category": "client_document",
                    "code": "residence_document_missing",
                    "affected_output": "cross_border_allocation",
                    "required_fact_or_document": "Residence certificate",
                    "required_document_type": "residence_certificate",
                    "client_safe_request": "Please provide the residence certificate.",
                    "technical_details": "Residence evidence absent.",
                    "blocks_finalization": True,
                },
                {
                    "category": "agent_action",
                    "code": "apply_workday_allocation",
                    "affected_output": "wage_tax",
                    "required_fact_or_document": "Run the workday allocator",
                    "required_document_type": None,
                    "client_safe_request": "Payroll preparation remains in progress.",
                    "technical_details": "Allocation is not yet calculated.",
                    "blocks_finalization": True,
                },
                {
                    "category": "professional_review",
                    "code": "minimum_wage_variance_review",
                    "affected_output": "review_packet",
                    "required_fact_or_document": "Review calculated wage variance",
                    "required_document_type": None,
                    "client_safe_request": "The calculation is ready for final review.",
                    "technical_details": "Calculated variance is disclosed.",
                    "blocks_finalization": False,
                },
            ],
        }
        case.payslip_id.with_context(lu_engine_internal=_LU_ENGINE_INTERNAL).write(
            {
                "lu_exception_payload": json.dumps(
                    payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True
                )
            }
        )

        matching_documents = case._matching_authority_documents()
        self.assertIn(tax_card_evidence, matching_documents)
        issues = case._structured_payslip_issues(
            case.payslip_id, matching_documents
        )

        by_code = {issue["code"]: issue for issue in issues}
        applied_code = "tax_card_missing.apply_recorded_evidence"
        self.assertEqual(by_code[applied_code]["category"], "agent_action")
        self.assertEqual(by_code[applied_code]["required_document_type"], "tax_card")
        self.assertEqual(
            by_code["residence_document_missing"]["category"], "client_document"
        )
        self.assertTrue(
            by_code["residence_document_missing"]["blocks_finalization"]
        )
        self.assertEqual(
            by_code["apply_workday_allocation"]["category"], "agent_action"
        )
        self.assertEqual(
            by_code["minimum_wage_variance_review"]["category"],
            "professional_review",
        )
        attempt = case._create_attempt(
            "resumed", case.payslip_id, matching_documents, issues
        )
        self.assertEqual(
            set(attempt.issue_ids.mapped("category")),
            {"agent_action", "client_document", "professional_review"},
        )
        self.assertEqual(
            case.build_review_package()["packages"][0]["status"], "not_ready"
        )

    def test_client_document_and_professional_review_remain_separate(self):
        missing_contract_employee, _contract = self._employee(
            "missing-contract", contract=False
        )
        client_case = self._case("missing-contract", missing_contract_employee)
        underpaid_employee, _underpaid_contract = self._employee(
            "underpaid", wage=2000.0
        )
        review_case = self._case("underpaid", underpaid_employee)

        client_case.prepare_maximally()
        client_case.record_missing_fact(
            'employment_contract_missing', 'Employment contract covering January',
            'Please provide the employment contract covering January.',
            'Inspected retained correspondence/archive and employee records; contract was not supplied.',
            '<contract-investigation@test>', required_document_type='employment_contract',
            replaces_issue_code='employment_contract_configuration')
        (client_case | review_case).prepare_maximally()

        client_issue = client_case.latest_attempt_id.issue_ids
        self.assertEqual(client_issue.category, "client_document")
        self.assertEqual(client_issue.required_document_type, "employment_contract")
        self.assertTrue(client_issue.client_safe_request)
        self.assertEqual(client_case.client_input_state, "needed")
        self.assertEqual(
            client_case.build_review_package()["packages"][0]["status"],
            "not_ready",
        )

        self.assertTrue(review_case.payslip_id)
        self.assertEqual(
            set(review_case.latest_attempt_id.issue_ids.mapped("category")),
            {"professional_review"},
        )
        self.assertEqual(review_case.client_input_state, "not_needed")
        self.assertEqual(
            review_case.expert_review_readiness, "ready_with_exceptions"
        )
        self.assertEqual(
            review_case.build_review_package()["packages"][0]["status"],
            "ready_for_expert_review",
        )

    def test_missing_employee_document_does_not_block_unaffected_review_package(self):
        prepared_employee, _contract = self._employee("batch-ready")
        missing_employee, _missing_contract = self._employee(
            "batch-client", contract=False
        )
        run, _message_id = self._run("batch-separate")
        prepared_case = self._case(
            "batch-ready", prepared_employee, payslip_run=run
        )
        missing_case = self._case(
            "batch-client", missing_employee, payslip_run=run
        )

        missing_case.prepare_maximally()
        missing_case.record_missing_fact(
            'employment_contract_missing', 'Employment contract covering January',
            'Please provide the employment contract covering January.',
            'Inspected retained correspondence/archive and employee records; contract was not supplied.',
            '<batch-contract-investigation@test>', required_document_type='employment_contract',
            replaces_issue_code='employment_contract_configuration')
        (prepared_case | missing_case).prepare_maximally()

        self.assertEqual(prepared_case.payslip_id.state, "done")
        self.assertEqual(
            prepared_case.expert_review_readiness, "ready_with_exceptions"
        )
        disclosure = prepared_case.latest_attempt_id.issue_ids
        self.assertEqual(disclosure.category, "professional_review")
        self.assertEqual(
            disclosure.code,
            "payroll_batch_declarations_deferred_for_client_input",
        )
        self.assertEqual(
            prepared_case.build_review_package()["packages"][0]["status"],
            "ready_for_expert_review",
        )
        self.assertEqual(missing_case.client_input_state, "needed")
        self.assertEqual(missing_case.expert_review_readiness, "not_ready")
        self.assertEqual(
            missing_case.build_review_package()["packages"][0]["status"],
            "not_ready",
        )
        self.assertFalse(
            self.env["eisledger.lu.payroll.export"].search(
                [
                    ("company_id", "=", self.company.id),
                    ("date_from", "=", run.date_start),
                    ("date_to", "=", run.date_end),
                    ("state", "=", "prepared"),
                ]
            )
        )

    def test_foreign_agent_work_waits_for_exact_a1_projection(self):
        employee, contract = self._employee("foreign-a1")
        contract.write({"lu_employment_scheme": "foreign_exempt"})
        case = self._case("foreign-a1", employee)

        case.prepare_maximally()

        first_issue = case.latest_attempt_id.issue_ids.filtered(
            lambda issue: issue.code == "foreign_contributions_calculation_required"
        )
        self.assertTrue(first_issue)
        self.assertEqual(first_issue.category, "client_document")
        self.assertEqual(first_issue.required_document_type, "a1_decision")
        self.assertEqual(case.client_input_state, "needed")

        self._authority_document(
            "foreign-a1",
            employee=employee,
            authority="ccss",
            document_type="a1_certificate",
        )
        case.prepare_maximally()

        second_issue = case.latest_attempt_id.issue_ids.filtered(
            lambda issue: issue.code == "foreign_contributions_calculation_required"
        )
        self.assertTrue(second_issue)
        self.assertEqual(second_issue.category, "agent_action")
        self.assertEqual(case.client_input_state, "not_needed")
        self.assertEqual(case.expert_review_readiness, "not_ready")
        self.assertEqual(
            case.build_review_package()["packages"][0]["status"], "not_ready"
        )

    def test_tax_card_projection_binding_and_attachment_upload_boundary(self):
        employee, _contract = self._employee(
            "tax-card-binding", contract=False
        )
        other_employee, _other_contract = self._employee(
            "tax-card-binding-other", contract=False
        )
        document = self._authority_document(
            "tax-card-binding",
            employee=employee,
            authority="acd",
            accounting_domain="direct_tax",
            document_type="electronic_tax_card",
        )
        valid_card_values = {
            "employee_id": employee.id,
            "company_id": self.company.id,
            "mode": "main",
            "tax_class": "2",
            "valid_from": "2025-01-01",
            "valid_to": "2025-12-31",
            "source_reference": document.archive_path,
            "source_sha256": document.source_sha256,
            "authority_document_id": document.id,
        }

        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.env["eisledger.lu.tax.card"].create(
                {
                    **valid_card_values,
                    "employee_id": other_employee.id,
                }
            )
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.env["eisledger.lu.tax.card"].create(
                {
                    **valid_card_values,
                    "source_sha256": "f" * 64,
                }
            )

        card = self.env["eisledger.lu.tax.card"].create(valid_card_values)
        card.action_record()
        for protected_record in (document, card):
            with self.subTest(model=protected_record._name), self.assertRaises(
                UserError
            ), self.env.cr.savepoint():
                self.env["ir.attachment"].create(
                    {
                        "name": "forbidden-upload.pdf",
                        "type": "binary",
                        "datas": base64.b64encode(b"not email evidence"),
                        "mimetype": "application/pdf",
                        "res_model": protected_record._name,
                        "res_id": protected_record.id,
                    }
                )

        case = self._case("attachment-boundary", employee, run=False)
        unrelated_attachment = self.env["ir.attachment"].create(
            {
                "name": "existing-untrusted-upload.pdf",
                "type": "binary",
                "datas": base64.b64encode(b"not email evidence"),
                "mimetype": "application/pdf",
                "res_model": "res.partner",
                "res_id": self.company.partner_id.id,
            }
        )
        with self.assertRaises(UserError):
            case.message_post(
                body="Attempt to bypass the email/archive projection",
                attachment_ids=[unrelated_attachment.id],
            )
        self.assertFalse(
            self.env["mail.message"].search(
                [
                    ("model", "=", case._name),
                    ("res_id", "=", case.id),
                    ("attachment_ids", "in", unrelated_attachment.id),
                ]
            )
        )

    def test_attempt_issue_and_package_are_immutable_and_context_safe(self):
        ordinary_employee, _contract = self._employee("immutable")
        ordinary_case = self._case("immutable", ordinary_employee)
        ordinary_case.prepare_maximally()
        ordinary_case.build_review_package()
        attempt = ordinary_case.latest_attempt_id
        package = ordinary_case.latest_review_package_id

        partial_employee, _partial_contract = self._employee("immutable-partial")
        partial_case = self._case(
            "immutable-partial",
            partial_employee,
            date_from="2025-01-15",
            date_to="2025-01-31",
        )
        partial_case.prepare_maximally()
        issue = partial_case.latest_attempt_id.issue_ids

        for record in (attempt, package, issue):
            with self.assertRaises(UserError):
                record.write({"payload_sha256": "f" * 64})
            with self.assertRaises(UserError):
                record.unlink()
            with self.assertRaises(UserError):
                record.copy()

        self.assertEqual(
            attempt.payload_sha256,
            hashlib.sha256(attempt.payload_json.encode()).hexdigest(),
        )
        self.assertEqual(
            package.payload_sha256,
            hashlib.sha256(package.payload_json.encode()).hexdigest(),
        )
        self.assertEqual(
            attempt.payload_json,
            json.dumps(
                json.loads(attempt.payload_json),
                ensure_ascii=False,
                separators=(",", ":"),
                sort_keys=True,
            ),
        )

        with self.assertRaises(UserError):
            self.env["eisledger.lu.payroll.case.attempt"].with_context(
                lu_payroll_case_internal=True
            ).create({})
        with self.assertRaises(UserError):
            self.env["eisledger.lu.payroll.review.package"].with_context(
                lu_payroll_case_internal=True
            ).create({})
        with self.assertRaises(UserError):
            self.env["eisledger.lu.payroll.case.issue"].with_context(
                lu_payroll_case_internal=True
            ).create({})
        with self.assertRaises(UserError):
            ordinary_case.with_context(lu_payroll_case_internal=True).write(
                {"preparation_state": "failed"}
            )

    def test_recordset_preparation_isolates_one_employee_failure(self):
        ordinary_employee, _ordinary_contract = self._employee("isolated-good")
        ordinary_case = self._case("isolated-good", ordinary_employee)
        partial_employee, _partial_contract = self._employee("isolated-partial")
        partial_case = self._case(
            "isolated-partial",
            partial_employee,
            date_from="2025-01-15",
            date_to="2025-01-31",
        )

        result = (partial_case | ordinary_case).prepare_maximally()

        self.assertEqual(len(result["cases"]), 2)
        self.assertTrue(ordinary_case.payslip_id)
        self.assertEqual(ordinary_case.preparation_state, "prepared")
        self.assertFalse(partial_case.payslip_id)
        self.assertEqual(partial_case.preparation_state, "failed")
        self.assertEqual(len(ordinary_case.attempt_ids), 1)
        self.assertEqual(len(partial_case.attempt_ids), 1)


    def test_p0_setup_resume_preserves_source_and_does_not_calculate(self):
        employee, _contract = self._employee("p0-setup")
        model = self.env['eisledger.lu.payroll.case']
        first = model.ensure_period_cases('2025-01-01', '2025-01-31', '<first@test>')
        second = model.ensure_period_cases('2025-01-01', '2025-01-31', '<later@test>')
        self.assertEqual(first, second)
        self.assertFalse(first['issues'])
        case = model.browse(first['cases'][0]['case_id'])
        self.assertEqual(case.employee_id, employee)
        self.assertEqual(case.source_message_id, '<first@test>')
        self.assertFalse(case.attempt_ids)
        self.assertFalse(case.payslip_id)
        case.prepare_maximally()
        slip, move = case.payslip_id, case.payslip_id.move_id
        digest = case.latest_attempt_id.payload_sha256
        third = model.ensure_period_cases('2025-01-01', '2025-01-31', '<third@test>')
        self.assertEqual(first, third)
        self.assertEqual(case.latest_attempt_id.payload_sha256, digest)
        case.prepare_maximally()
        self.assertEqual(case.payslip_id, slip)
        self.assertEqual(case.payslip_id.move_id, move)

    def test_p0_setup_reports_conflicting_runs_without_new_case(self):
        self._employee('p0-conflict')
        self._run('p0-a')
        self._run('p0-b')
        result = self.env['eisledger.lu.payroll.case'].ensure_period_cases(
            '2025-01-01', '2025-01-31', '<new@test>')
        self.assertFalse(result['cases'])
        self.assertEqual(result['issues'][0]['code'], 'period_run_conflict')

    def test_p0_contract_journal_diagnostic_precedes_calculation_and_preserves_other_employee(self):
        blocked, contract = self._employee('journal-blocked')
        supported, _ = self._employee('journal-supported')
        contract.journal_id = False
        model = self.env['eisledger.lu.payroll.case']
        result = model.ensure_period_cases('2025-01-01', '2025-01-31', '<journal@test>')
        diagnostic, = result['issues']
        self.assertEqual(diagnostic['code'], 'contract_journal_configuration')
        self.assertEqual(diagnostic['record_id'], contract.id)
        self.assertEqual(diagnostic['expected_id'], self.journal.id)
        self.assertFalse(diagnostic['actual_id'])
        cases = model.browse([row['case_id'] for row in result['cases']])
        blocked_case = cases.filtered(lambda c: c.employee_id == blocked)
        supported_case = cases.filtered(lambda c: c.employee_id == supported)
        with patch.object(type(self.env['hr.payslip']), 'compute_sheet',
                          side_effect=AssertionError('calculation must not start')):
            blocked_case.prepare_maximally()
        self.assertFalse(blocked_case.payslip_id)
        self.assertEqual(blocked_case.latest_attempt_id.issue_ids.code, 'contract_journal_configuration')
        self.assertEqual(blocked_case.client_input_state, 'not_needed')
        supported_case.prepare_maximally()
        self.assertTrue(supported_case.payslip_id.line_ids)
        contract.journal_id = self.journal
        blocked_case.prepare_maximally()
        self.assertTrue(blocked_case.payslip_id.line_ids)
        self.assertEqual(blocked_case.payslip_id.journal_id, self.journal)
        again = model.ensure_period_cases('2025-01-01', '2025-01-31', '<later@test>')
        self.assertFalse(again['issues'])
        self.assertEqual(again['cases'], result['cases'])

    def test_p0_failed_contract_inspection_never_returns_rolled_back_case(self):
        self._employee('inspection-fails')
        model = self.env['eisledger.lu.payroll.case']
        with patch.object(type(model), '_contract_setup_issue',
                          side_effect=UserError('Contract inspection refused')):
            result = model.ensure_period_cases('2025-01-01', '2025-01-31', '<inspection@test>')
        self.assertFalse(result['cases'])
        self.assertEqual(result['issues'][0]['code'], 'case_setup_conflict')
        self.assertFalse(model.search_count([('payslip_run_id', '=', result['run_id'])]))

    def test_p0_missing_configuration_is_not_a_client_request(self):
        employee, _contract = self._employee('p0-no-contract', contract=False)
        model = self.env['eisledger.lu.payroll.case']
        result = model.ensure_period_cases('2025-01-01', '2025-01-31', '<setup@test>',
                                           employee_ids=employee.ids)
        self.assertEqual(result['issues'][0]['category'], 'agent_action')
        case = model.browse(result['cases'][0]['case_id'])
        case.prepare_maximally()
        self.assertEqual(case.latest_attempt_id.issue_ids.code, 'employment_contract_configuration')
        self.assertEqual(case.client_input_state, 'not_needed')
        for detail in ('No payroll contract', 'Missing evidence: record it', 'A1 evidence required'):
            self.assertEqual(case._failure_issue(UserError(detail), self.env['eisledger.authority.document'])['category'], 'agent_action')
        historical = case.latest_attempt_id
        args = ('contract_source_missing', 'Contract covering January', 'Please send the employment contract.',
                'Searched retained inbox/archive and employee records; no contract supplied.', '<investigation@test>')
        case.record_missing_fact(*args)
        count = len(case.attempt_ids)
        case.record_missing_fact(*args)
        self.assertEqual(len(case.attempt_ids), count)
        case.prepare_maximally()
        self.assertEqual(case.client_input_state, 'needed')
        case.resolve_missing_fact('contract_source_missing', '<arrival@test>', 'Contract now retained in archive; configure its terms next.')
        self.assertEqual(case.client_input_state, 'not_needed')
        self.assertEqual(historical.issue_ids.category, 'agent_action')
        self.assertFalse(case.payslip_id)

    def test_p0_setup_does_not_repair_audited_unlinked_case(self):
        employee, _contract = self._employee('p0-unlinked')
        case = self._case('p0-unlinked', employee, run=False)
        case.prepare_maximally()
        old = case.latest_attempt_id.payload_sha256
        result = self.env['eisledger.lu.payroll.case'].ensure_period_cases(
            '2025-01-01', '2025-01-31', '<new@test>')
        self.assertEqual(result['issues'][0]['code'], 'period_history_conflict')
        self.assertFalse(case.payslip_run_id)
        self.assertEqual(old, case.latest_attempt_id.payload_sha256)


    def test_p0_setup_usererror_isolated_per_employee(self):
        first, _ = self._employee('p0-isolate-a')
        second, _ = self._employee('p0-isolate-b')
        model = self.env['eisledger.lu.payroll.case']
        initial = model.ensure_period_cases('2025-01-01', '2025-01-31', '<isolate@test>')
        original = type(model)._validate_linked_run

        def validate(case):
            if case.employee_id == first:
                raise UserError('Existing employee setup requires reconciliation')
            return original(case)

        with patch.object(type(model), '_validate_linked_run', validate):
            result = model.ensure_period_cases('2025-01-01', '2025-01-31', '<retry@test>')
        self.assertEqual(len(initial['cases']), 2)
        self.assertEqual([item['employee_id'] for item in result['cases']], second.ids)
        self.assertEqual(result['issues'][0]['employee_id'], first.id)
        self.assertEqual(result['issues'][0]['category'], 'agent_action')

    def test_p0_carried_source_gap_blocks_finalization_until_resolved(self):
        employee, _ = self._employee('p0-source-gap')
        case = self._case('p0-source-gap', employee)
        case.record_missing_fact('variable_pay_missing', 'January variable pay',
                                 'Please send January variable pay details.',
                                 'Inspected January correspondence and current inputs; variable pay is unresolved.',
                                 '<gap@test>')
        original = case.latest_attempt_id
        case.prepare_maximally()
        self.assertTrue(case.payslip_id)
        self.assertNotEqual(case.payslip_id.state, 'done')
        self.assertFalse(case.payslip_id.move_id)
        self.assertEqual(case.client_input_state, 'needed')
        case.resolve_missing_fact('variable_pay_missing', '<facts@test>',
                                  'Client confirmed no January variable pay; existing zero input is correct.')
        case.prepare_maximally()
        self.assertEqual(case.payslip_id.state, 'done')
        self.assertEqual(case.payslip_id.move_id.state, 'posted')
        self.assertEqual(original.issue_ids.category, 'client_document')

    def test_pipeline_inputs_are_written_before_the_first_calculation(self):
        employee, _contract = self._employee('pipeline-inputs')
        model = self.env['eisledger.lu.payroll.case']
        setup = model.ensure_period_cases('2025-01-01', '2025-01-31', '<pipeline-inputs@test>')
        case = model.browse(setup['cases'][0]['case_id'])
        digest = hashlib.sha256(b'timesheet').hexdigest()

        result = case.record_period_inputs(paid_hours='173', inputs=[
            {'code': 'LU_GRATUITY', 'amount': '100.00', 'name': 'Bonus',
             'evidence_reference': 'inbox/abc/01_timesheet.pdf p.1', 'evidence_sha256': digest},
            {'code': 'LU_NET', 'amount': '1'},
        ])

        slip = self.env['hr.payslip'].browse(result['payslip_id'])
        self.assertEqual(slip.state, 'draft')
        self.assertFalse(slip.lu_statutory_result)
        self.assertFalse(case.attempt_ids)
        self.assertEqual(result['written'], ['LU_GRATUITY'])
        self.assertEqual(result['issues'][0]['code'], 'input_code_unsupported')
        line = slip.input_line_ids.filtered(lambda item: item.code == 'LU_GRATUITY')
        self.assertEqual((line.amount, line.lu_evidence_sha256), (100.0, digest))
        self.assertEqual(slip.lu_paid_hours, 173.0)
        # A rerun rewrites the same line rather than adding a duplicate code.
        case.record_period_inputs(inputs=[{'code': 'LU_GRATUITY', 'amount': '100.00',
                                           'evidence_reference': 'x', 'evidence_sha256': digest}])
        self.assertEqual(len(slip.input_line_ids.filtered(lambda item: item.code == 'LU_GRATUITY')), 1)

        case.prepare_maximally()
        self.assertEqual(case.payslip_id, slip)
        self.assertTrue(slip.lu_statutory_result)

    def test_month_past_confirmed_parameters_is_a_held_draft(self):
        employee, _contract = self._employee('pipeline-2027')
        case = self._case('pipeline-2027', employee, date_from='2027-01-01', date_to='2027-01-31')

        case.prepare_maximally()

        self.assertTrue(case.payslip_id)
        self.assertNotEqual(case.payslip_id.state, 'done')
        self.assertFalse(case.payslip_id.move_id)
        issue = case.latest_attempt_id.issue_ids.filtered(
            lambda item: item.code == 'statutory_parameters_unconfirmed')
        self.assertEqual(issue.category, 'agent_action')
        self.assertTrue(issue.blocks_finalization)
        self.assertIn('2027-01', issue.technical_details)
        self.assertIn('parameters unconfirmed for 2027-01', case.payslip_id.lu_finalization_blockers)

    def test_closed_predecessor_is_sequential_not_concurrent(self):
        employee, contract = self._employee('pipeline-renewal')
        contract.write({'date_end': '2025-01-14'})
        # The renewal carries its own classification evidence (the digest is not copied).
        contract.copy({'name': 'Renewal pipeline', 'date_start': '2025-01-15', 'date_end': False,
                       'state': 'open',
                       'lu_payroll_evidence_reference': 'Archived renewal fixture pipeline-renewal',
                       'lu_payroll_evidence_sha256': hashlib.sha256(
                           b'contract:pipeline-renewal:renewal').hexdigest()})
        case = self._case('pipeline-renewal', employee)

        case.prepare_maximally()

        # The refusal names the missing daily withholding table, not concurrency.
        codes = case.latest_attempt_id.issue_ids.mapped('code')
        self.assertIn('unsupported_partial_period', codes)
        self.assertNotIn('concurrent_employment_aggregation', codes)
        issue = case.latest_attempt_id.issue_ids.filtered(
            lambda item: item.code == 'unsupported_partial_period')
        self.assertIn('ACD daily withholding table', issue.required_fact_or_document)


def employee_number(value):
    """Stable five-digit test suffix without depending on Python hash randomisation."""

    return int(hashlib.sha256(value.encode()).hexdigest()[:8], 16) % 100000

    def test_missing_employer_notice_is_a_named_client_issue(self):
        employee, _contract = self._employee("notice")
        self.company.write(
            {"lu_accident_factor": 0.0, "lu_accident_factor_document_id": False}
        )
        case = self._case("notice", employee)

        result = case.prepare_maximally()

        self.assertEqual(result["cases"][0]["outcome"], "failed")
        issue = case.latest_attempt_id.issue_ids
        self.assertEqual(issue.category, "client_document")
        self.assertEqual(issue.code, "employer_notice_missing")
        self.assertIn("Accident Insurance Association", issue.client_safe_request)
        self.assertNotIn("Mutualité", issue.client_safe_request)

    def test_draft_contract_keeps_the_scheme_unstated_until_it_runs(self):
        employee, _contract = self._employee("draft", contract=False)
        employee.lu_employee_reference = "EMP-C"
        draft = self.env["hr.contract"].create(
            {
                "name": "Draft employment",
                "employee_id": employee.id,
                "company_id": self.company.id,
                "date_start": "2025-05-01",
                "wage": 4200.0,
                "state": "draft",
                "struct_id": self.structure.id,
                "journal_id": self.journal.id,
                "lu_employment_scheme": False,
                "lu_standard_weekly_hours": 40.0,
            }
        )
        self.assertFalse(draft.lu_employment_scheme)
        self.assertEqual(employee.lu_employee_reference, "EMP-C")
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            draft.write({"state": "open"})
        draft.write({"lu_employment_scheme": "standard", "state": "open"})
        self.assertEqual(draft.state, "open")
