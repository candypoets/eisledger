from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase


class TestLuxembourgPayrollKnowledge(TransactionCase):
    def setUp(self):
        super().setUp()
        self.company = self.env.company
        self.company.country_id = self.env.ref("base.lu")
        self.category = self.env["hr.salary.rule.category"].create(
            {"name": "Test gross", "code": "TEST_GROSS", "company_id": self.company.id}
        )
        self.rule = self.env["hr.salary.rule"].create(
            {
                "name": "Test fixed wage",
                "code": "TEST_WAGE",
                "sequence": 10,
                "category_id": self.category.id,
                "condition_select": "none",
                "amount_select": "code",
                "amount_python_compute": "result = contract.wage",
                "company_id": self.company.id,
            }
        )
        self.structure = self.env["hr.payroll.structure"].create(
            {
                "name": "Test LU monthly structure",
                "code": "TEST_LU_MONTHLY",
                "company_id": self.company.id,
                "rule_ids": [(6, 0, [self.rule.id])],
            }
        )
        self.ruleset = self.env["eisledger.lu.payroll.ruleset"].create(
            {
                "name": "Synthetic payroll knowledge",
                "code": "LU-SYNTHETIC",
                "version": "test-1",
                "company_id": self.company.id,
                "structure_id": self.structure.id,
                "valid_from": "2026-01-01",
                "valid_to": "2026-12-31",
                "source_references": "Synthetic test source only",
                "source_bundle_sha256": "1" * 64,
                "review_notes": "Synthetic prior review note",
            }
        )

    def _payslip(self, request_key, ruleset=None):
        employee = self.env["hr.employee"].create({"name": "Synthetic Employee"})
        contract = self.env["hr.contract"].create(
            {
                "name": "Synthetic contract",
                "employee_id": employee.id,
                "date_start": fields.Date.to_date("2026-01-01"),
                "wage": 3000.0,
                "lu_standard_monthly_hours": 173.0,
                "struct_id": self.structure.id,
            }
        )
        values = {
            "name": "Synthetic January payroll",
            "employee_id": employee.id,
            "contract_id": contract.id,
            "struct_id": self.structure.id,
            "date_from": "2026-01-01",
            "date_to": "2026-01-31",
            "lu_source_message_id": f"<{request_key}@example.invalid>",
            "lu_request_key": request_key,
        }
        if ruleset:
            values["lu_ruleset_id"] = ruleset.id
        return self.env["hr.payslip"].create(values)

    def _contract(self, **hours):
        employee = self.env["hr.employee"].create({"name": "Hours Employee"})
        return self.env["hr.contract"].create(
            {
                "name": "Hours contract",
                "employee_id": employee.id,
                "date_start": fields.Date.to_date("2026-01-01"),
                "wage": 3000.0,
                "struct_id": self.structure.id,
                **hours,
            }
        )

    def test_contract_hours_are_stated_per_week_or_per_month_never_assumed(self):
        with self.assertRaises(ValidationError):
            self._contract()
        weekly = self._contract(lu_standard_weekly_hours=20)
        self.assertEqual(weekly.lu_standard_monthly_hours, 86.5)
        monthly = self._contract(lu_standard_monthly_hours=173)
        self.assertEqual(monthly.lu_standard_weekly_hours, 40)
        self.assertFalse(weekly.lu_hours_disagree or monthly.lu_hours_disagree)
        monthly.write({"lu_standard_weekly_hours": 20})
        self.assertEqual(monthly.lu_standard_monthly_hours, 86.5)

    def test_contract_printing_both_hours_that_disagree_is_flagged_not_changed(self):
        contract = self._contract(lu_standard_weekly_hours=20, lu_standard_monthly_hours=173)
        self.assertEqual(
            (contract.lu_standard_weekly_hours, contract.lu_standard_monthly_hours), (20, 173)
        )
        self.assertTrue(contract.lu_hours_disagree)

    def test_knowledge_version_records_optional_source_snapshot(self):
        with self.assertRaises(UserError):
            self.ruleset.write({"state": "recorded"})
        self.ruleset.action_record_version()
        self.assertEqual(self.ruleset.state, "recorded")
        self.assertEqual(len(self.ruleset.rules_digest), 64)
        with self.assertRaises(UserError):
            self.ruleset.write({"version": "silently-changed"})

    def test_rule_change_after_snapshot_does_not_block_calculation(self):
        self.ruleset.action_record_version()
        recorded_digest = self.ruleset.rules_digest
        self.rule.amount_python_compute = "result = contract.wage + 1"
        slip = self._payslip("changed-rule#employee#2026-01", self.ruleset)
        slip.compute_sheet()
        self.assertNotEqual(slip.lu_salary_rules_digest, recorded_digest)
        self.assertTrue(slip.lu_output_digest)

    def test_payslip_without_knowledge_version_is_deterministically_fingerprinted(self):
        slip = self._payslip("synthetic-payroll#employee#2026-01")
        slip.compute_sheet()
        first_input = slip.lu_input_digest
        first_output = slip.lu_output_digest
        first_trace = slip.lu_calculation_trace
        slip.compute_sheet()
        self.assertEqual(slip.lu_input_digest, first_input)
        self.assertEqual(slip.lu_output_digest, first_output)
        self.assertEqual(slip.lu_calculation_trace, first_trace)

        slip.action_payslip_done()
        self.assertEqual(slip.state, "done")
        with self.assertRaises(UserError):
            slip.write({"date_to": "2026-02-28"})
        with self.assertRaises(UserError):
            self.env["hr.payslip.line"].create({"slip_id": slip.id})
        with self.assertRaises(UserError):
            slip.unlink()

    def test_draft_knowledge_version_does_not_block_calculation(self):
        slip = self._payslip("draft-knowledge#employee#2026-01", self.ruleset)
        slip.compute_sheet()
        self.assertTrue(slip.lu_input_digest)
        self.assertTrue(slip.lu_output_digest)

    def test_salary_rule_change_requires_recalculation_not_prevalidation(self):
        slip = self._payslip("recalculate#employee#2026-01")
        slip.compute_sheet()
        self.rule.amount_python_compute = "result = contract.wage + 1"
        with self.assertRaises(UserError):
            slip.action_payslip_done()
        slip.compute_sheet()
        slip.action_payslip_done()
        self.assertEqual(slip.state, "done")
