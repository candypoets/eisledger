import base64
import hashlib
import json
from decimal import Decimal, ROUND_HALF_UP
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def _money(value):
    return Decimal(str(value or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


@tagged("post_install", "-at_install")
class TestLuxembourgStatutoryWorkflow(TransactionCase):
    """Exercise the statutory adapter through real Odoo payroll records.

    The expected amounts are the January 2025 ACD ordinary-remuneration
    example already represented by the pure calculator's authority fixture.
    This class intentionally uses the module's installed ``LU_MONTHLY``
    structure instead of constructing test salary rules.
    """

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
        cls.ccss_company_evidence = cls._record_authority_document(
            "ccss-company",
            authority="ccss",
            document_type="ccss_payroll_configuration_notice",
            facts=[
                ("ccss_employer_matricule", "text", "2000000000001"),
                ("seculine_id", "text", "TST001"),
                ("mde_class", "text", "1"),
            ],
        )
        cls.aaa_company_evidence = cls._record_authority_document(
            "aaa-company",
            authority="aaa",
            document_type="aaa_bonus_malus_notice",
            facts=[("accident_factor", "decimal", "1.0")],
        )
        cls.acd_company_evidence = cls._record_authority_document(
            "acd-company",
            authority="acd",
            document_type="acd_employer_identifier_notice",
            accounting_domain="direct_tax",
            facts=[("acd_employer_identifier", "text", "ACD-TST-001")],
        )

        cls.salary_expense = cls._create_account(
            "LU payroll gross expense", "699991", "expense"
        )
        cls.employer_expense = cls._create_account(
            "LU employer contributions", "699992", "expense"
        )
        cls.net_payable = cls._create_account(
            "LU net salary payable", "449991", "liability_payable", reconcile=True
        )
        cls.withholding_payable = cls._create_account(
            "LU withholding payable", "449992", "liability_current"
        )
        cls.social_payable = cls._create_account(
            "LU social security payable", "449993", "liability_current"
        )
        cls.benefit_clearing = cls._create_account(
            "LU benefit clearing", "449994", "liability_current"
        )
        cls.payroll_journal = cls.env["account.journal"].create(
            {
                "name": "LU statutory payroll test",
                "code": "LUTST",
                "type": "general",
                "company_id": cls.company.id,
            }
        )
        cls.company.write(
            {
                "lu_ccss_employer_matricule": "2000000000001",
                "lu_seculine_id": "TST001",
                "lu_acd_employer_identifier": "ACD-TST-001",
                "lu_ccss_registration_document_id": cls.ccss_company_evidence.id,
                "lu_acd_registration_document_id": cls.acd_company_evidence.id,
                "lu_accident_factor_document_id": cls.aaa_company_evidence.id,
                "lu_mde_class_document_id": cls.ccss_company_evidence.id,
                "lu_accident_factor": 1.0,
                "lu_mde_class": "1",
                "lu_occupational_health_applicable": True,
                "lu_payroll_journal_id": cls.payroll_journal.id,
                "lu_salary_expense_account_id": cls.salary_expense.id,
                "lu_employer_contribution_expense_account_id": cls.employer_expense.id,
                "lu_net_salary_payable_account_id": cls.net_payable.id,
                "lu_withholding_payable_account_id": cls.withholding_payable.id,
                "lu_social_security_payable_account_id": cls.social_payable.id,
                "lu_benefit_clearing_account_id": cls.benefit_clearing.id,
            }
        )

        cls.structure = cls.env.ref(
            "eisledger_lu_payroll.structure_lu_monthly"
        )
        cls.ruleset = cls.env["eisledger.lu.payroll.ruleset"].create(
            {
                "name": "LU statutory test knowledge",
                "code": "LU-STATUTORY-TEST",
                "version": "2025.01",
                "company_id": cls.company.id,
                "structure_id": cls.structure.id,
                "valid_from": "2025-01-01",
                "valid_to": "2025-12-31",
                "source_references": (
                    "https://impotsdirects.public.lu/fr/baremes/"
                    "personnes-physiques.html"
                ),
                "source_bundle_sha256": "a" * 64,
            }
        )
        cls.ruleset.action_record_version()

        cls.employee = cls._create_employee(
            "Alice LU Statutory", "1990010112345"
        )
        cls.contract = cls.env["hr.contract"].create(
            {
                "name": "Alice Luxembourg employment contract",
                "employee_id": cls.employee.id,
                "company_id": cls.company.id,
                "date_start": "2025-01-01",
                "wage": 3500.0,
                "state": "open",
                "kanban_state": "done",
                "struct_id": cls.structure.id,
                "resource_calendar_id": cls.company.resource_calendar_id.id,
                "journal_id": cls.payroll_journal.id,
                "lu_employment_scheme": "standard",
                "lu_minimum_wage_status": "adult_unqualified",
                "lu_minimum_wage_status_confirmed": True,
                "lu_standard_monthly_hours": 173.0,
                "lu_payroll_evidence_reference": "Qualification fixture",
                "lu_payroll_evidence_sha256": "9" * 64,
            }
        )
        cls.tax_card = cls._create_main_tax_card(cls.employee)

    @classmethod
    def _create_account(cls, name, code, account_type, reconcile=False):
        return cls.env["account.account"].create(
            {
                "name": name,
                "code": code,
                "account_type": account_type,
                "reconcile": reconcile,
                "company_id": cls.company.id,
            }
        )

    @classmethod
    def _record_authority_document(
        cls,
        suffix,
        *,
        authority,
        document_type,
        facts,
        accounting_domain="payroll_social",
        effective_from="2025-01-01",
        effective_to=None,
    ):
        fact_payloads = []
        for fact_key, value_type, value in facts:
            fact_payloads.append(
                {
                    "fact_key": fact_key,
                    "value_type": value_type,
                    "value_%s" % value_type: value,
                }
            )
        document_id = cls.env["eisledger.authority.document"].ingest_document(
            {
                "name": "Authority test evidence %s" % suffix,
                "company_id": cls.company.id,
                "authority": authority,
                "document_type": document_type,
                "accounting_domain": accounting_domain,
                "source_message_id": "<%s@tests.eisledger.invalid>" % suffix,
                "archive_path": "archive/%s/2025/%s.pdf"
                % (accounting_domain, suffix),
                "source_sha256": hashlib.sha256(suffix.encode()).hexdigest(),
                "source_filename": "%s.pdf" % suffix,
                "source_mimetype": "application/pdf",
                "received_at": "2025-01-02 08:00:00",
                "effective_from": effective_from,
                "effective_to": effective_to,
                "facts": fact_payloads,
            }
        )
        document = cls.env["eisledger.authority.document"].browse(document_id)
        document.action_record()
        return document

    @classmethod
    def _create_employee(cls, name, matricule=False):
        values = {"name": name, "company_id": cls.company.id}
        if matricule:
            values["lu_ccss_matricule"] = matricule
        return cls.env["hr.employee"].create(values)

    @classmethod
    def _create_main_tax_card(
        cls,
        employee,
        *,
        valid_from="2025-01-01",
        valid_to="2025-12-31",
        source_sha256=None,
        supersedes=None,
    ):
        digest = source_sha256 or "b" * 64
        suffix = "%s-%s-%s" % (
            employee.id,
            valid_from,
            digest[:8],
        )
        document_id = cls.env["eisledger.authority.document"].ingest_document(
            {
                "name": "Electronic tax card %s" % suffix,
                "company_id": cls.company.id,
                "authority": "acd",
                "document_type": "electronic_tax_card",
                "accounting_domain": "direct_tax",
                "source_message_id": "<tax-card-%s@tests.eisledger.invalid>" % suffix,
                "archive_path": "archive/direct_tax/2025/tax-card-%s.pdf" % suffix,
                "source_sha256": digest,
                "source_filename": "tax-card-%s.pdf" % suffix,
                "source_mimetype": "application/pdf",
                "received_at": "%s 09:00:00" % valid_from,
                "effective_from": valid_from,
                "effective_to": valid_to,
                "employee_ids": [employee.id],
            }
        )
        document = cls.env["eisledger.authority.document"].browse(document_id)
        document.action_record()
        card = cls.env["eisledger.lu.tax.card"].create(
            {
                "employee_id": employee.id,
                "company_id": cls.company.id,
                "mode": "main",
                "tax_class": "2",
                "monthly_deduction": 115.0,
                "cis_eligible": True,
                "co2_credit_eligible": True,
                "cissm_eligible": True,
                "valid_from": valid_from,
                "valid_to": valid_to,
                "supersedes_id": supersedes.id if supersedes else False,
                "source_reference": document.archive_path,
                "source_sha256": digest,
                "authority_document_id": document.id,
            }
        )
        card.action_record()
        return card

    def _new_payslip(
        self,
        request_key="golden-2025-01",
        *,
        employee=None,
        contract=None,
        tax_card=None,
        date_from="2025-01-01",
        date_to="2025-01-31",
        paid_hours=173.0,
        theoretical_hours=173.0,
    ):
        employee = employee or self.employee
        contract = contract or self.contract
        tax_card = tax_card or self.tax_card
        return self.env["hr.payslip"].create(
            {
                "name": "%s statutory payroll" % date_to,
                "employee_id": employee.id,
                "contract_id": contract.id,
                "struct_id": self.structure.id,
                "company_id": self.company.id,
                "date_from": date_from,
                "date_to": date_to,
                "lu_paid_hours": paid_hours,
                "lu_theoretical_hours": theoretical_hours,
                "lu_tax_card_id": tax_card.id,
                "lu_ruleset_id": self.ruleset.id,
                "lu_source_message_id": "<%s@tests.eisledger.invalid>" % request_key,
                "lu_request_key": "lu-test:%s" % request_key,
            }
        )

    def _computed_payslip(self, request_key="golden-2025-01"):
        payslip = self._new_payslip(request_key)
        payslip.compute_sheet()
        return payslip

    def _finalize_with_test_pdf(self, payslip):
        """Exercise archival without making wkhtmltopdf call an unstarted test HTTP server."""

        report = self.env.ref("payroll.action_report_payslip")
        html, _content_type = report._render_qweb_html(
            report.report_name, payslip.ids
        )
        self.assertIn(b"Paid base time", html)
        report_model = type(self.env["ir.actions.report"])
        test_pdf = b"%PDF-1.4\n% Eisledger integration fixture\n%%EOF\n"
        with patch.object(
            report_model,
            "_render_qweb_pdf",
            autospec=True,
            return_value=(test_pdf, "pdf"),
        ):
            payslip.action_payslip_done()
        return test_pdf

    def _line_amounts(self, payslip):
        return {line.code: _money(line.total) for line in payslip.line_ids}

    def _account_balance(self, move, account):
        lines = move.line_ids.filtered(lambda line: line.account_id == account)
        return sum(
            (_money(line.debit) - _money(line.credit) for line in lines), ZERO
        ).quantize(CENT)

    def _assert_balanced(self, move):
        debit = sum((_money(line.debit) for line in move.line_ids), ZERO)
        credit = sum((_money(line.credit) for line in move.line_ids), ZERO)
        self.assertEqual(debit, credit)
        self.assertEqual(move.state, "posted")
        self.assertEqual(move.company_id, self.company)

    def test_real_lu_monthly_structure_computes_acd_golden_lines(self):
        self.assertEqual(self.structure.code, "LU_MONTHLY")
        self.assertTrue(self.structure.lu_use_statutory_engine)
        expected_rule_codes = {
            "LU_BASIC",
            "LU_EE_HEALTH_CARE",
            "LU_EE_HEALTH_CASH",
            "LU_EE_PENSION",
            "LU_EE_DEPENDENCY",
            "LU_TAX_PERIODIC",
            "LU_TAX_NONPERIODIC",
            "LU_CIS",
            "LU_CI_CO2",
            "LU_CISSM",
            "LU_CIM",
            "LU_AMVP",
            "LU_NET",
            "LU_ER_HEALTH",
            "LU_ER_PENSION",
            "LU_ER_ACCIDENT",
            "LU_ER_MUTUALITY",
            "LU_ER_OCC_HEALTH",
            "LU_ER_FAMILY",
        }
        installed_codes = set(self.structure.rule_ids.mapped("code"))
        self.assertTrue(expected_rule_codes <= installed_codes)
        self.assertFalse(
            self.structure.rule_ids.filtered(
                lambda rule: rule.account_debit or rule.account_credit
            ),
            "LU_MONTHLY must leave accounting to the statutory posting adapter",
        )

        payslip = self._computed_payslip()
        amounts = self._line_amounts(payslip)
        expected = {
            "LU_BASIC": "3500.00",
            "LU_EE_HEALTH_CARE": "-98.00",
            "LU_EE_HEALTH_CASH": "-8.75",
            "LU_EE_PENSION": "-280.00",
            "LU_EE_DEPENDENCY": "-39.77",
            "LU_TAX_PERIODIC": "-63.80",
            "LU_TAX_NONPERIODIC": "0.00",
            "LU_CIS": "47.50",
            "LU_CI_CO2": "15.20",
            "LU_CISSM": "13.50",
            "LU_CIM": "0.00",
            "LU_AMVP": "0.00",
            "LU_NET": "3085.88",
            "LU_ER_HEALTH": "106.75",
            "LU_ER_PENSION": "280.00",
            "LU_ER_ACCIDENT": "24.50",
            "LU_ER_MUTUALITY": "2.45",
            "LU_ER_OCC_HEALTH": "4.90",
            "LU_ER_FAMILY": "0.00",
        }
        for code, expected_amount in expected.items():
            self.assertIn(code, amounts)
            self.assertEqual(amounts[code], Decimal(expected_amount), code)

        result = json.loads(payslip.lu_statutory_result)
        self.assertEqual(result["amounts"]["GROSS"], "3500.00")
        self.assertEqual(result["amounts"]["TAX_GROSS"], "63.8")
        self.assertEqual(result["amounts"]["TAX_NET"], "-12.40")
        self.assertEqual(result["amounts"]["NET"], "3085.88")
        self.assertEqual(result["amounts"]["EMPLOYER_COST"], "3918.60")
        self.assertEqual(result["warnings"], [])
        self.assertEqual(payslip.lu_exception_state, "none")
        self.assertEqual(payslip.lu_tax_card_id, self.tax_card)
        self.assertTrue(payslip.lu_input_digest)
        self.assertTrue(payslip.lu_output_digest)
        self.assertEqual(len(payslip.lu_input_digest), 64)

    def test_second_month_uses_immutable_ytd_credit_and_ccss_context(self):
        january = self._computed_payslip("ytd-2025-01")
        self._finalize_with_test_pdf(january)
        february = self._new_payslip(
            "ytd-2025-02",
            date_from="2025-02-01",
            date_to="2025-02-28",
            paid_hours=160.0,
            theoretical_hours=160.0,
        )

        february.compute_sheet()

        payload = json.loads(february.lu_statutory_payload)
        result = json.loads(february.lu_statutory_result)
        self.assertEqual(payload["history_context"]["expected_periods"], ["2025-01"])
        self.assertEqual(payload["history_context"]["found_periods"], ["2025-01"])
        self.assertTrue(payload["history_context"]["complete"])
        self.assertEqual(
            payload["credit_context"]["ordinary_gross_ytd_before"], "3500.00"
        )
        self.assertEqual(
            result["social_cumulative"]["pension"]["assessed_ytd"], "7000.00"
        )
        self.assertEqual(result["amounts"]["CIS"], "47.50")
        self.assertEqual(result["amounts"]["CI_CO2"], "15.20")
        self.assertFalse(february.lu_finalization_blockers)

    def test_inactive_social_risk_does_not_create_later_catch_up(self):
        employee = self._create_employee("Risk transition LU", "1994040445678")
        contract = self.env["hr.contract"].create(
            {
                "name": "Risk transition Luxembourg contract",
                "employee_id": employee.id,
                "company_id": self.company.id,
                "date_start": "2025-01-01",
                "wage": 20000.0,
                "state": "open",
                "kanban_state": "done",
                "struct_id": self.structure.id,
                "resource_calendar_id": self.company.resource_calendar_id.id,
                "journal_id": self.payroll_journal.id,
                "lu_employment_scheme": "standard",
                "lu_minimum_wage_status": "adult_unqualified",
                "lu_minimum_wage_status_confirmed": True,
                "lu_standard_monthly_hours": 173.0,
                "lu_pension_applicable": False,
                "lu_social_authority_document_id": self.ccss_company_evidence.id,
                "lu_payroll_evidence_reference": "CCSS risk decision fixture",
                "lu_payroll_evidence_sha256": "8" * 64,
            }
        )
        tax_card = self._create_main_tax_card(
            employee, source_sha256="7" * 64
        )
        january = self._new_payslip(
            "risk-transition-2025-01",
            employee=employee,
            contract=contract,
            tax_card=tax_card,
        )
        january.compute_sheet()
        january_result = json.loads(january.lu_statutory_result)
        self.assertEqual(january_result["bases"]["pension"], "0")
        self.assertEqual(
            january_result["social_cumulative"]["pension"]["current_ceiling"],
            "0",
        )
        self._finalize_with_test_pdf(january)

        contract.write({"wage": 1000.0, "lu_pension_applicable": True})
        february = self._new_payslip(
            "risk-transition-2025-02",
            employee=employee,
            contract=contract,
            tax_card=tax_card,
            date_from="2025-02-01",
            date_to="2025-02-28",
            paid_hours=160.0,
            theoretical_hours=160.0,
        )
        february.compute_sheet()

        result = json.loads(february.lu_statutory_result)
        self.assertEqual(
            result["social_cumulative"]["pension"]["prior_ceiling"], "0"
        )
        self.assertEqual(result["bases"]["pension"], "2637.79")
        self.assertEqual(february.lu_exception_state, "needs_agent_action")
        self.assertIn(
            "cumulative CCSS ceiling catch-up",
            february.lu_finalization_blockers,
        )

        february.write(
            {
                "lu_ccss_reconciliation_status": "prepared_pending_statement",
                "lu_ccss_reconciliation_note": (
                    "CCSS assessment is issued after DECSAL; retained statutory "
                    "cumulative-cap calculation is ready for expert review."
                ),
            }
        )
        february.compute_sheet()

        issue_payload = json.loads(february.lu_exception_payload)
        self.assertIn(
            "ccss_cumulative_catchup_statement_pending",
            {issue["code"] for issue in issue_payload["issues"]},
        )
        self.assertEqual(february.lu_exception_state, "needs_review")
        self.assertFalse(february.lu_finalization_blockers)
        self._finalize_with_test_pdf(february)

    def test_foreign_social_scheme_calculates_draft_but_cannot_finalize(self):
        employee = self._create_employee("Foreign social LU", "1995050556789")
        contract = self.env["hr.contract"].create(
            {
                "name": "Foreign-covered Luxembourg contract",
                "employee_id": employee.id,
                "company_id": self.company.id,
                "date_start": "2025-01-01",
                "wage": 3500.0,
                "state": "open",
                "kanban_state": "done",
                "struct_id": self.structure.id,
                "resource_calendar_id": self.company.resource_calendar_id.id,
                "journal_id": self.payroll_journal.id,
                "lu_employment_scheme": "foreign_exempt",
                "lu_minimum_wage_status": "adult_unqualified",
                "lu_minimum_wage_status_confirmed": True,
                "lu_standard_monthly_hours": 173.0,
                "lu_payroll_evidence_reference": "A1 coverage fixture",
                "lu_payroll_evidence_sha256": "6" * 64,
            }
        )
        tax_card = self._create_main_tax_card(
            employee, source_sha256="5" * 64
        )
        payslip = self._new_payslip(
            "foreign-social-2025-01",
            employee=employee,
            contract=contract,
            tax_card=tax_card,
        )

        payslip.compute_sheet()

        result = json.loads(payslip.lu_statutory_result)
        self.assertEqual(
            Decimal(result["amounts"]["EE_SOCIAL_TOTAL_EXCL_DEPENDENCY"]),
            ZERO,
        )
        exception_payload = json.loads(payslip.lu_exception_payload)
        self.assertIn(
            "agent_action",
            {issue["category"] for issue in exception_payload["issues"]},
        )
        self.assertIn(
            "foreign_contributions_calculation_required",
            {issue["code"] for issue in exception_payload["issues"]},
        )
        self.assertIn("Foreign social contributions", payslip.lu_finalization_blockers)
        with self.assertRaises(UserError):
            payslip.action_payslip_done()

    def test_explicit_full_time_hours_preserve_part_time_contract_calendar(self):
        part_time_calendar = self.env["resource.calendar"].create(
            {
                "name": "LU 20-hour test calendar",
                "tz": "Europe/Luxembourg",
                "company_id": self.company.id,
                "attendance_ids": [
                    (
                        0,
                        0,
                        {
                            "name": "Morning",
                            "dayofweek": str(day),
                            "day_period": "morning",
                            "hour_from": 8.0,
                            "hour_to": 12.0,
                        },
                    )
                    for day in range(5)
                ],
            }
        )
        employee = self._create_employee("Part-time LU", "1993030334567")
        contract = self.env["hr.contract"].create(
            {
                "name": "Part-time Luxembourg employment contract",
                "employee_id": employee.id,
                "company_id": self.company.id,
                "date_start": "2025-01-01",
                "wage": 1000.0,
                "state": "open",
                "kanban_state": "done",
                "struct_id": self.structure.id,
                "resource_calendar_id": part_time_calendar.id,
                "journal_id": self.payroll_journal.id,
                "lu_employment_scheme": "standard",
                "lu_minimum_wage_status": "adult_unqualified",
                "lu_minimum_wage_status_confirmed": True,
                "lu_standard_monthly_hours": 173.0,
                "lu_payroll_evidence_reference": "Qualification fixture",
                "lu_payroll_evidence_sha256": "e" * 64,
            }
        )
        tax_card = self._create_main_tax_card(
            employee, source_sha256="f" * 64
        )
        payslip = self._new_payslip(
            "part-time-2025-01",
            employee=employee,
            contract=contract,
            tax_card=tax_card,
            paid_hours=92.0,
            theoretical_hours=184.0,
        )

        payslip.compute_sheet()

        result = json.loads(payslip.lu_statutory_result)
        self.assertEqual(payslip.lu_effective_scheduled_hours, 92.0)
        self.assertEqual(result["bases"]["minimum_contribution"], "1318.90")
        self.assertEqual(result["bases"]["health_care"], "1318.90")

    def test_unknown_minimum_wage_classification_is_draft_only(self):
        employee = self._create_employee(
            "Unclassified minimum wage LU", "1996060667890"
        )
        contract = self.env["hr.contract"].create(
            {
                "name": "Unclassified Luxembourg contract",
                "employee_id": employee.id,
                "company_id": self.company.id,
                "date_start": "2025-01-01",
                "wage": 3500.0,
                "state": "open",
                "kanban_state": "done",
                "struct_id": self.structure.id,
                "resource_calendar_id": self.company.resource_calendar_id.id,
                "journal_id": self.payroll_journal.id,
                "lu_employment_scheme": "standard",
                "lu_standard_monthly_hours": 173.0,
            }
        )
        tax_card = self._create_main_tax_card(
            employee, source_sha256="c" * 64
        )
        payslip = self._new_payslip(
            "unclassified-minimum-2025-01",
            employee=employee,
            contract=contract,
            tax_card=tax_card,
        )

        payslip.compute_sheet()

        payload = json.loads(payslip.lu_statutory_payload)
        self.assertIsNone(payload["minimum_wage_status"])
        self.assertEqual(
            payload["contract"]["minimum_wage_status"], "unknown"
        )
        self.assertFalse(
            payload["contract"]["minimum_wage_status_confirmed"]
        )
        self.assertEqual(payslip.lu_exception_state, "needs_client_input")
        self.assertIn(
            "Minimum-wage classification is missing",
            payslip.lu_finalization_blockers,
        )
        with self.assertRaises(UserError):
            payslip.action_payslip_done()

    def test_notice_indemnity_calculates_draft_but_blocks_lump_finalization(self):
        payslip = self._new_payslip("notice-allocation-2025-01")
        self.env["hr.payslip.input"].create(
            {
                "name": "Notice indemnity",
                "payslip_id": payslip.id,
                "contract_id": self.contract.id,
                "code": "LU_NOTICE_INDEMNITY",
                "amount": 3500.0,
                "lu_evidence_reference": "Termination settlement fixture",
                "lu_evidence_sha256": "9" * 64,
            }
        )

        payslip.compute_sheet()

        self.assertEqual(payslip.lu_exception_state, "needs_agent_action")
        self.assertIn("Notice indemnity", payslip.lu_finalization_blockers)
        with self.assertRaises(UserError):
            payslip.action_payslip_done()

    def test_reserved_statutory_result_code_cannot_be_used_as_input(self):
        payslip = self._new_payslip("reserved-input-2025-01")
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.env["hr.payslip.input"].create(
                {
                    "name": "Forged base input",
                    "payslip_id": payslip.id,
                    "contract_id": self.contract.id,
                    "code": "LU_BASIC",
                    "amount": 1.0,
                    "lu_treatment_confirmed": True,
                    "lu_decsal_category": "base",
                }
            )

    def test_finalization_posts_exact_balanced_move_and_locks_pdf(self):
        payslip = self._computed_payslip("final-2025-01")
        expected_pdf = self._finalize_with_test_pdf(payslip)

        self.assertEqual(payslip.state, "done")
        self.assertTrue(payslip.lu_history_locked)
        self.assertTrue(payslip.lu_snapshot)
        self.assertEqual(payslip.move_id.ref, payslip.number)
        self._assert_balanced(payslip.move_id)
        self.assertEqual(len(payslip.move_id.line_ids), 5)
        self.assertEqual(
            self._account_balance(payslip.move_id, self.salary_expense),
            Decimal("3500.00"),
        )
        self.assertEqual(
            self._account_balance(payslip.move_id, self.employer_expense),
            Decimal("418.60"),
        )
        self.assertEqual(
            self._account_balance(payslip.move_id, self.social_payable),
            Decimal("-845.12"),
        )
        self.assertEqual(
            self._account_balance(payslip.move_id, self.withholding_payable),
            Decimal("12.40"),
        )
        self.assertEqual(
            self._account_balance(payslip.move_id, self.net_payable),
            Decimal("-3085.88"),
        )
        matching_moves = self.env["account.move"].search(
            [
                ("journal_id", "=", self.payroll_journal.id),
                ("ref", "=", payslip.number),
            ]
        )
        self.assertEqual(matching_moves, payslip.move_id)

        attachment = payslip.lu_payslip_pdf_attachment_id
        self.assertTrue(attachment)
        self.assertEqual(attachment.res_model, "hr.payslip")
        self.assertEqual(attachment.res_id, payslip.id)
        self.assertEqual(attachment.mimetype, "application/pdf")
        pdf = base64.b64decode(attachment.datas or b"")
        self.assertEqual(pdf, expected_pdf)
        self.assertEqual(
            hashlib.sha256(pdf).hexdigest(), payslip.lu_payslip_pdf_sha256
        )

        with self.assertRaises(UserError):
            payslip.write({"lu_paid_hours": 172.0})
        with self.assertRaises(UserError):
            payslip.line_ids[0].write({"amount": 1.0})
        with self.assertRaises(UserError):
            payslip.action_payslip_cancel()
        with self.assertRaises(UserError):
            attachment.write({"name": "tampered.pdf"})
        with self.assertRaises(UserError):
            attachment.unlink()
        with self.assertRaises(UserError):
            payslip.move_id.write({"ref": "tampered-payroll-reference"})
        with self.assertRaises(UserError):
            payslip.move_id.line_ids[0].write({"name": "tampered payroll line"})
        with self.assertRaises(UserError):
            payslip.unlink()

    def test_rpc_context_cannot_bypass_locked_payroll_artifacts(self):
        payslip = self._computed_payslip("forged-engine-context-2025-01")
        self._finalize_with_test_pdf(payslip)

        attempts = (
            (
                "payslip",
                lambda: payslip.with_context(lu_engine_internal=True).write(
                    {"lu_paid_hours": 172.0}
                ),
            ),
            (
                "archived PDF",
                lambda: payslip.lu_payslip_pdf_attachment_id.with_context(
                    lu_engine_internal=True
                ).write({"datas": base64.b64encode(b"forged PDF")}),
            ),
            (
                "archived PDF publication",
                lambda: payslip.lu_payslip_pdf_attachment_id.with_context(
                    lu_engine_internal=True
                ).write({"public": True}),
            ),
            (
                "posted move",
                lambda: payslip.move_id.with_context(lu_engine_internal=True).write(
                    {"ref": "forged-payroll-reference"}
                ),
            ),
            (
                "posted move line",
                lambda: payslip.move_id.line_ids[0].with_context(
                    lu_engine_internal=True
                ).write({"name": "forged payroll line"}),
            ),
        )
        for label, attempt in attempts:
            with self.subTest(target=label), self.assertRaises(UserError):
                attempt()

    def test_rpc_context_cannot_overwrite_generated_calculation_fields(self):
        payslip = self._computed_payslip("forged-calculation-context-2025-01")

        with self.assertRaises(UserError):
            payslip.with_context(lu_engine_internal=True).write(
                {"lu_statutory_result": "{}"}
            )

    def test_tax_card_for_another_employee_is_rejected(self):
        other_employee = self._create_employee(
            "Bob LU Statutory", "1992020223456"
        )
        other_card = self._create_main_tax_card(
            other_employee, source_sha256="c" * 64
        )
        payslip = self._new_payslip("mismatched-tax-card-2025-01")

        with self.assertRaises(UserError), self.env.cr.savepoint():
            payslip.write({"lu_tax_card_id": other_card.id})
            payslip.compute_sheet()

        self.assertEqual(payslip.lu_tax_card_id, self.tax_card)
        self.assertFalse(payslip.lu_statutory_result)

    def test_expired_tax_card_is_rejected(self):
        expired_card = self._create_main_tax_card(
            self.employee,
            valid_from="2024-01-01",
            valid_to="2024-12-31",
            source_sha256="d" * 64,
        )
        payslip = self._new_payslip("expired-tax-card-2025-01")

        with self.assertRaises(UserError), self.env.cr.savepoint():
            payslip.write({"lu_tax_card_id": expired_card.id})
            payslip.compute_sheet()

        self.assertEqual(payslip.lu_tax_card_id, self.tax_card)
        self.assertFalse(payslip.lu_statutory_result)

    def test_future_tax_card_is_rejected(self):
        future_card = self._create_main_tax_card(
            self.employee,
            valid_from="2026-01-01",
            valid_to="2026-12-31",
            source_sha256="e" * 64,
        )
        payslip = self._new_payslip("future-tax-card-2025-01")

        with self.assertRaises(UserError), self.env.cr.savepoint():
            payslip.write({"lu_tax_card_id": future_card.id})
            payslip.compute_sheet()

        self.assertEqual(payslip.lu_tax_card_id, self.tax_card)
        self.assertFalse(payslip.lu_statutory_result)

    def test_expired_company_authority_factor_blocks_finalization(self):
        expired_factor = self._record_authority_document(
            "aaa-expired-factor",
            authority="aaa",
            document_type="aaa_bonus_malus_notice",
            facts=[("accident_factor", "decimal", "1.0")],
            effective_from="2024-01-01",
            effective_to="2024-12-31",
        )
        self.company.write(
            {"lu_accident_factor_document_id": expired_factor.id}
        )
        payslip = self._new_payslip("expired-aaa-factor-2025-01")

        payslip.compute_sheet()

        self.assertEqual(payslip.lu_exception_state, "needs_client_input")
        self.assertIn(
            "accident factor",
            payslip.lu_finalization_blockers.lower(),
        )
        with self.assertRaises(UserError):
            payslip.action_payslip_done()

    def test_retroactive_tax_card_replacement_preserves_both_versions(self):
        replacement_document_id = self.env[
            "eisledger.authority.document"
        ].ingest_document(
            {
                "name": "Replacement electronic tax card fixture",
                "company_id": self.company.id,
                "authority": "acd",
                "document_type": "acd_tax_card",
                "accounting_domain": "direct_tax",
                "source_message_id": "<replacement-tax-card@tests.eisledger.invalid>",
                "archive_path": "archive/direct_tax/2025/replacement-tax-card.pdf",
                "source_sha256": "c" * 64,
                "source_filename": "replacement-tax-card.pdf",
                "source_mimetype": "application/pdf",
                "received_at": "2025-07-01 09:00:00",
                "effective_from": "2025-07-01",
                "effective_to": "2025-12-31",
                "employee_ids": [self.employee.id],
            }
        )
        replacement_document = self.env[
            "eisledger.authority.document"
        ].browse(replacement_document_id)
        replacement_document.action_record()
        replacement = self.env["eisledger.lu.tax.card"].create(
            {
                "employee_id": self.employee.id,
                "company_id": self.company.id,
                "mode": "main",
                "tax_class": "1",
                "valid_from": "2025-07-01",
                "valid_to": "2025-12-31",
                "source_reference": replacement_document.archive_path,
                "source_sha256": "c" * 64,
                "authority_document_id": replacement_document.id,
                "supersedes_id": self.tax_card.id,
            }
        )
        replacement.action_record()

        self.assertEqual(replacement.state, "recorded")
        self.assertEqual(self.tax_card.state, "superseded")
        self.assertEqual(self.tax_card.superseded_by_ids, replacement)
        with self.assertRaises(UserError):
            self.tax_card.write({"monthly_deduction": 1.0})

        january = self._new_payslip("historic-tax-card-2025-01")
        january.lu_tax_card_id = False
        self.assertEqual(january._lu_find_tax_card(), self.tax_card)
        july = january.new(
            {
                "employee_id": self.employee.id,
                "company_id": self.company.id,
                "date_from": fields.Date.to_date("2025-07-01"),
                "date_to": fields.Date.to_date("2025-07-31"),
            }
        )
        self.assertEqual(july._lu_find_tax_card(), replacement)

    def test_reversal_is_explicit_balanced_and_cannot_be_duplicated(self):
        original = self._computed_payslip("original-2025-01")
        self._finalize_with_test_pdf(original)

        action = original.refund_sheet()
        reversal = self.env["hr.payslip"].browse(action["res_id"])
        self.assertTrue(reversal.exists())
        self.assertEqual(reversal.state, "draft")
        self.assertTrue(reversal.credit_note)
        self.assertEqual(reversal.lu_correction_of_id, original)
        self.assertEqual(reversal.lu_correction_kind, "reversal")
        self.assertFalse(reversal.lu_request_key)
        self.assertFalse(reversal.lu_source_message_id)
        self.assertFalse(reversal.lu_history_locked)
        self.assertFalse(reversal.move_id)
        self.assertFalse(reversal.lu_payslip_pdf_attachment_id)

        with self.assertRaises(UserError):
            original.refund_sheet()

        reversal.write(
            {
                "lu_source_message_id": (
                    "<reversal-2025-01@tests.eisledger.invalid>"
                ),
                "lu_request_key": "lu-test:reversal-2025-01",
                "lu_correction_reason": (
                    "Duplicate payroll instruction retained in the test "
                    "evidence bundle."
                ),
            }
        )
        reversal.compute_sheet()
        self.assertEqual(self._line_amounts(reversal)["LU_NET"], Decimal("3085.88"))
        self._finalize_with_test_pdf(reversal)

        self.assertEqual(reversal.state, "done")
        self.assertTrue(reversal.lu_history_locked)
        self.assertNotEqual(reversal.move_id, original.move_id)
        self.assertNotEqual(
            reversal.lu_payslip_pdf_attachment_id,
            original.lu_payslip_pdf_attachment_id,
        )
        self._assert_balanced(reversal.move_id)
        self.assertEqual(
            self._account_balance(reversal.move_id, self.salary_expense),
            Decimal("-3500.00"),
        )
        self.assertEqual(
            self._account_balance(reversal.move_id, self.employer_expense),
            Decimal("-418.60"),
        )
        self.assertEqual(
            self._account_balance(reversal.move_id, self.social_payable),
            Decimal("845.12"),
        )
        self.assertEqual(
            self._account_balance(reversal.move_id, self.withholding_payable),
            Decimal("-12.40"),
        )
        self.assertEqual(
            self._account_balance(reversal.move_id, self.net_payable),
            Decimal("3085.88"),
        )
        with self.assertRaises(UserError):
            reversal.refund_sheet()

    def test_retroactive_correction_requires_later_periods_reversed_first(self):
        january = self._computed_payslip("cascade-2025-01")
        self._finalize_with_test_pdf(january)
        february = self._new_payslip(
            "cascade-2025-02",
            date_from="2025-02-01",
            date_to="2025-02-28",
            paid_hours=160.0,
            theoretical_hours=160.0,
        )
        february.compute_sheet()
        self._finalize_with_test_pdf(february)

        with self.assertRaises(UserError) as caught:
            january.refund_sheet()
        self.assertIn("2025-02", str(caught.exception))

    def test_duplicate_original_for_employee_period_is_rejected(self):
        first = self._new_payslip("first-original-2025-01")
        self.assertTrue(first)

        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self._new_payslip("second-original-2025-01")

        originals = self.env["hr.payslip"].search(
            [
                ("employee_id", "=", self.employee.id),
                ("company_id", "=", self.company.id),
                ("date_from", "=", fields.Date.to_date("2025-01-01")),
                ("date_to", "=", fields.Date.to_date("2025-01-31")),
                ("lu_correction_of_id", "=", False),
            ]
        )
        self.assertEqual(originals, first)

    def test_batch_isolates_missing_contract_and_reuses_request(self):
        invalid_employee = self._create_employee("No Contract Employee")
        run = self.env["hr.payslip.run"].create(
            {
                "name": "January 2025 LU batch",
                "company_id": self.company.id,
                "date_start": "2025-01-01",
                "date_end": "2025-01-31",
                "struct_id": self.structure.id,
                "journal_id": self.payroll_journal.id,
                "lu_source_message_id": "<batch-2025-01@tests.eisledger.invalid>",
            }
        )
        wizard = self.env["hr.payslip.employees"].create(
            {"employee_ids": [(6, 0, [self.employee.id, invalid_employee.id])]}
        )

        result = wizard.with_context(active_id=run.id).compute_sheet()
        self.assertEqual(result["tag"], "display_notification")
        self.assertEqual(result["params"]["type"], "warning")
        self.assertIn("Prepared: 1", run.lu_last_batch_summary)
        self.assertIn("Needs review or client input: 1", run.lu_last_batch_summary)
        self.assertIn(invalid_employee.name, run.lu_last_batch_summary)
        self.assertIn("No payroll contract", run.lu_last_batch_summary)
        first_attempt = run.lu_last_batch_attempt_id
        self.assertEqual(run.lu_batch_attempt_ids, first_attempt)
        self.assertEqual(first_attempt.prepared_count, 1)
        self.assertEqual(first_attempt.failure_count, 1)
        self.assertEqual(len(first_attempt.payload_sha256), 64)
        self.assertEqual(first_attempt.source_message_id, run.lu_source_message_id)
        self.assertEqual(first_attempt.company_id, self.company)
        self.assertEqual(
            first_attempt.date_from, fields.Date.to_date("2025-01-01")
        )
        self.assertEqual(
            first_attempt.date_to, fields.Date.to_date("2025-01-31")
        )
        self.assertEqual(first_attempt.structure_id, self.structure)
        self.assertEqual(first_attempt.journal_id, self.payroll_journal)
        self.assertFalse(first_attempt.credit_note)
        self.assertEqual(first_attempt.exception_ids.employee_id, invalid_employee)
        self.assertIn("No payroll contract", first_attempt.exception_ids.reason)
        with self.assertRaises(UserError):
            run.with_context(lu_batch_internal=True).write(
                {"lu_last_batch_summary": "forged batch result"}
            )
        with self.assertRaises(UserError):
            first_attempt.write({"summary": "forged batch result"})
        with self.assertRaises(UserError):
            first_attempt.exception_ids.unlink()
        with self.assertRaises(UserError):
            run.with_context(lu_batch_internal=True).write(
                {"date_end": "2025-02-28"}
            )

        slips = self.env["hr.payslip"].search([("payslip_run_id", "=", run.id)])
        self.assertEqual(len(slips), 1)
        self.assertEqual(slips.employee_id, self.employee)
        self.assertEqual(slips.state, "verify")
        self.assertEqual(self._line_amounts(slips)["LU_NET"], Decimal("3085.88"))
        self.assertEqual(
            slips.lu_source_message_id,
            "<batch-2025-01@tests.eisledger.invalid>",
        )
        self.assertTrue(slips.lu_request_key.startswith("lu-batch-v1:"))

        first_id = slips.id
        second_result = wizard.with_context(active_id=run.id).compute_sheet()
        rerun_slips = self.env["hr.payslip"].search([("payslip_run_id", "=", run.id)])
        self.assertEqual(second_result["params"]["type"], "warning")
        self.assertEqual(rerun_slips.ids, [first_id])
        self.assertIn("Prepared: 0", run.lu_last_batch_summary)
        self.assertIn("Resumed: 1", run.lu_last_batch_summary)
        self.assertIn("Needs review or client input: 1", run.lu_last_batch_summary)
        self.assertEqual(len(run.lu_batch_attempt_ids), 2)
        self.assertNotEqual(run.lu_last_batch_attempt_id, first_attempt)
        self.assertTrue(first_attempt.exists())
        self.assertEqual(first_attempt.prepared_count, 1)
        self.assertEqual(first_attempt.failure_count, 1)
        self.assertEqual(run.lu_last_batch_attempt_id.resumed_count, 1)
        self.assertEqual(run.lu_last_batch_attempt_id.failure_count, 1)

        with self.assertRaises(UserError):
            run.write(
                {
                    "lu_source_message_id": (
                        "<different-batch-source@tests.eisledger.invalid>"
                    )
                }
            )

    def test_batch_reports_a_calculated_draft_exception(self):
        employee = self._create_employee(
            "Unclassified Batch Employee", "1997070778901"
        )
        self.env["hr.contract"].create(
            {
                "name": "Unclassified batch contract",
                "employee_id": employee.id,
                "company_id": self.company.id,
                "date_start": "2025-01-01",
                "wage": 3500.0,
                "state": "open",
                "kanban_state": "done",
                "struct_id": self.structure.id,
                "resource_calendar_id": self.company.resource_calendar_id.id,
                "journal_id": self.payroll_journal.id,
                "lu_employment_scheme": "standard",
                "lu_standard_monthly_hours": 173.0,
            }
        )
        self._create_main_tax_card(employee, source_sha256="a" * 64)
        run = self.env["hr.payslip.run"].create(
            {
                "name": "January 2025 calculated-draft batch",
                "company_id": self.company.id,
                "date_start": "2025-01-01",
                "date_end": "2025-01-31",
                "struct_id": self.structure.id,
                "journal_id": self.payroll_journal.id,
                "lu_source_message_id": (
                    "<batch-calculated-draft@tests.eisledger.invalid>"
                ),
            }
        )
        wizard = self.env["hr.payslip.employees"].create(
            {"employee_ids": [(6, 0, employee.ids)]}
        )

        result = wizard.with_context(active_id=run.id).compute_sheet()

        self.assertEqual(result["params"]["type"], "warning")
        self.assertIn("Prepared: 2", run.lu_last_batch_summary)
        self.assertIn(
            "Needs review or client input: 1", run.lu_last_batch_summary
        )
        self.assertEqual(len(run.slip_ids), 2)
        slip = run.slip_ids.filtered(lambda item: item.employee_id == employee)
        self.assertEqual(len(slip), 1)
        self.assertEqual(slip.state, "verify")
        self.assertEqual(slip.lu_exception_state, "needs_client_input")
        exception_payload = json.loads(slip.lu_exception_payload)
        minimum_issue = next(
            issue
            for issue in exception_payload["issues"]
            if issue["code"] == "minimum_wage_classification_missing"
        )
        self.assertEqual(minimum_issue["category"], "client_document")
        self.assertEqual(
            minimum_issue["required_document_type"],
            "employment_qualification",
        )
        self.assertTrue(minimum_issue["blocks_finalization"])
        self.assertIn(
            "Minimum-wage classification is missing",
            run.lu_last_batch_attempt_id.exception_ids.reason,
        )

    def test_batch_isolates_different_request_for_existing_period(self):
        preexisting = self._new_payslip("manual-before-batch-2025-01")
        unaffected_employee = self._create_employee(
            "Unaffected Batch Employee", "1992020223456"
        )
        self.env["hr.contract"].create(
            {
                "name": "Unaffected employee contract",
                "employee_id": unaffected_employee.id,
                "company_id": self.company.id,
                "date_start": "2025-01-01",
                "wage": 3500.0,
                "state": "open",
                "kanban_state": "done",
                "struct_id": self.structure.id,
                "resource_calendar_id": self.company.resource_calendar_id.id,
                "journal_id": self.payroll_journal.id,
                "lu_employment_scheme": "standard",
                "lu_minimum_wage_status": "adult_unqualified",
                "lu_minimum_wage_status_confirmed": True,
                "lu_standard_monthly_hours": 173.0,
                "lu_payroll_evidence_reference": "Qualification fixture",
                "lu_payroll_evidence_sha256": "d" * 64,
            }
        )
        self._create_main_tax_card(unaffected_employee)
        run = self.env["hr.payslip.run"].create(
            {
                "name": "January 2025 duplicate-isolation batch",
                "company_id": self.company.id,
                "date_start": "2025-01-01",
                "date_end": "2025-01-31",
                "struct_id": self.structure.id,
                "journal_id": self.payroll_journal.id,
                "lu_source_message_id": (
                    "<batch-duplicate-isolation@tests.eisledger.invalid>"
                ),
            }
        )
        wizard = self.env["hr.payslip.employees"].create(
            {
                "employee_ids": [
                    (6, 0, [self.employee.id, unaffected_employee.id])
                ]
            }
        )

        result = wizard.with_context(active_id=run.id).compute_sheet()

        self.assertEqual(result["params"]["type"], "warning")
        self.assertIn("Prepared: 1", run.lu_last_batch_summary)
        self.assertIn("Needs review or client input: 1", run.lu_last_batch_summary)
        self.assertIn(self.employee.name, run.lu_last_batch_summary)
        self.assertIn("Only one original Luxembourg payslip", run.lu_last_batch_summary)
        batch_slips = self.env["hr.payslip"].search(
            [("payslip_run_id", "=", run.id)]
        )
        self.assertEqual(len(batch_slips), 1)
        self.assertEqual(batch_slips.employee_id, unaffected_employee)
        self.assertEqual(self._line_amounts(batch_slips)["LU_NET"], Decimal("3085.88"))
        blocked_originals = self.env["hr.payslip"].search(
            [
                ("employee_id", "=", self.employee.id),
                ("company_id", "=", self.company.id),
                ("date_from", "=", fields.Date.to_date("2025-01-01")),
                ("date_to", "=", fields.Date.to_date("2025-01-31")),
                ("lu_correction_of_id", "=", False),
            ]
        )
        self.assertEqual(blocked_originals, preexisting)

    def test_multiannual_card_has_no_fabricated_expiry(self):
        card = self._create_main_tax_card(self.employee, valid_from="2026-01-01", valid_to=False, source_sha256="e" * 64)
        slip = self._new_payslip("open-ended-card", tax_card=card, date_from="2027-02-01", date_to="2027-02-28")
        self.assertFalse(card.valid_to)
        self.assertEqual(slip._lu_find_tax_card(), card)
        self.assertFalse(slip._lu_tax_card_validation_message(card))
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self._create_main_tax_card(self.employee, valid_from="2027-01-01", valid_to="2027-12-31", source_sha256="f" * 64)

    def test_multiannual_correction_preserves_historical_selection(self):
        old = self._create_main_tax_card(self.employee, valid_from="2026-01-01", valid_to=False, source_sha256="e" * 64)
        new = self._create_main_tax_card(self.employee, valid_from="2027-01-01", valid_to=False, source_sha256="f" * 64, supersedes=old)
        self.assertEqual(old.state, "superseded")
        before = self._new_payslip("before-open-correction", tax_card=old, date_from="2026-02-01", date_to="2026-02-28")
        after = self._new_payslip("after-open-correction", tax_card=new, date_from="2027-02-01", date_to="2027-02-28")
        self.assertEqual(before._lu_find_tax_card(), old)
        self.assertFalse(before._lu_tax_card_validation_message(old))
        self.assertEqual(after._lu_find_tax_card(), new)
        self.assertTrue(after._lu_tax_card_validation_message(old))

    def test_multiannual_card_cannot_outlive_finite_authority_evidence(self):
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.env["eisledger.lu.tax.card"].create({
                "employee_id": self.employee.id, "company_id": self.company.id,
                "mode": "main", "tax_class": "2", "valid_from": "2025-01-01", "valid_to": False,
                "source_reference": self.tax_card.source_reference,
                "source_sha256": self.tax_card.source_sha256,
                "authority_document_id": self.tax_card.authority_document_id.id,
                "supersedes_id": self.tax_card.id,
            })
