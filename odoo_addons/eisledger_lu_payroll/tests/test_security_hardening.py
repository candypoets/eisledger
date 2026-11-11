from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase, new_test_user


class TestLuxembourgPayrollSecurityHardening(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.country_id = cls.env.ref("base.lu")
        cls.journal = cls.env["account.journal"].create(
            {
                "name": "Payroll security journal",
                "code": "LUSJ",
                "type": "general",
                "company_id": cls.company.id,
            }
        )
        cls.category = cls.env["hr.salary.rule.category"].create(
            {
                "name": "Security test gross",
                "code": "SEC_GROSS",
                "company_id": cls.company.id,
            }
        )
        cls.rule = cls.env["hr.salary.rule"].create(
            {
                "name": "Security test wage",
                "code": "SEC_WAGE",
                "sequence": 10,
                "category_id": cls.category.id,
                "condition_select": "none",
                "amount_select": "code",
                "amount_python_compute": "result = contract.wage",
                "company_id": cls.company.id,
            }
        )
        cls.structure = cls.env["hr.payroll.structure"].create(
            {
                "name": "Security test structure",
                "code": "LU_SECURITY_TEST",
                "company_id": cls.company.id,
                "rule_ids": [(6, 0, cls.rule.ids)],
            }
        )
        cls.employee = cls.env["hr.employee"].create(
            {"name": "Payroll security employee", "company_id": cls.company.id}
        )
        cls.contract = cls.env["hr.contract"].create(
            {
                "name": "Payroll security contract",
                "employee_id": cls.employee.id,
                "company_id": cls.company.id,
                "date_start": fields.Date.to_date("2026-01-01"),
                "wage": 3000.0,
                "lu_standard_monthly_hours": 173.0,
                "struct_id": cls.structure.id,
            }
        )
        cls.ruleset = cls.env["eisledger.lu.payroll.ruleset"].create(
            {
                "name": "Referenced draft knowledge",
                "code": "LU-SECURITY-TEST",
                "version": "1",
                "company_id": cls.company.id,
                "structure_id": cls.structure.id,
                "valid_from": "2026-01-01",
                "valid_to": "2026-12-31",
            }
        )
        cls.payslip = cls.env["hr.payslip"].create(
            {
                "name": "Security test January payroll",
                "employee_id": cls.employee.id,
                "contract_id": cls.contract.id,
                "struct_id": cls.structure.id,
                "date_from": "2026-01-01",
                "date_to": "2026-01-31",
                "company_id": cls.company.id,
                "lu_ruleset_id": cls.ruleset.id,
                "lu_source_message_id": "<security-test@example.invalid>",
                "lu_request_key": "security-test#employee#2026-01",
            }
        )

    def test_officer_can_calculate_but_cannot_mutate_configuration(self):
        officer = new_test_user(
            self.env,
            login="lu_payroll_security_officer",
            groups="payroll.group_payroll_user",
            context={
                "mail_create_nosubscribe": True,
                "mail_notrack": True,
                "no_reset_password": True,
            },
            company_id=self.company.id,
            company_ids=[(6, 0, self.company.ids)],
        )

        self.assertEqual(
            self.structure.with_user(officer).read(["name"])[0]["name"],
            self.structure.name,
        )
        with self.assertRaises(AccessError):
            self.structure.with_user(officer).write({"note": "tampered"})
        with self.assertRaises(AccessError):
            self.category.with_user(officer).write({"code": "TAMPERED"})

        self.ruleset.action_record_version()
        slip = self.payslip.with_user(officer)
        slip.compute_sheet()
        self.assertEqual(slip.state, "verify")
        self.assertTrue(slip.line_ids)

    def test_payroll_accounting_configuration_rejects_wrong_types(self):
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.company.write({"lu_occupational_health_applicable": False})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.company.write({"lu_family_benefit_rate": 1.7})

        wrong_expense = self.env["account.account"].create(
            {
                "name": "Not a payroll expense",
                "code": "449989",
                "account_type": "liability_current",
                "company_id": self.company.id,
            }
        )
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.company.write({"lu_salary_expense_account_id": wrong_expense.id})

        wrong_journal = self.env["account.journal"].create(
            {
                "name": "Not a payroll journal",
                "code": "LUSEC",
                "type": "sale",
                "company_id": self.company.id,
            }
        )
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.company.write({"lu_payroll_journal_id": wrong_journal.id})

        other_company = self.env["res.company"].create(
            {
                "name": "Other Luxembourg payroll company",
                "country_id": self.env.ref("base.lu").id,
                "currency_id": self.env.ref("base.EUR").id,
            }
        )
        foreign_journal = (
            self.env["account.journal"]
            .with_company(other_company)
            .create(
                {
                    "name": "Other company payroll journal",
                    "code": "LUSX",
                    "type": "general",
                    "company_id": other_company.id,
                }
            )
        )
        foreign_account = (
            self.env["account.account"]
            .with_company(other_company)
            .create(
                {
                    "name": "Other company salary expense",
                    "code": "699989",
                    "account_type": "expense",
                    "company_id": other_company.id,
                }
            )
        )
        allowed_companies = self.company.ids + other_company.ids
        target_company = self.company.with_context(allowed_company_ids=allowed_companies)
        with self.assertRaises(UserError), self.env.cr.savepoint():
            target_company.write({"lu_payroll_journal_id": foreign_journal.id})
        with self.assertRaises(UserError), self.env.cr.savepoint():
            target_company.write({"lu_salary_expense_account_id": foreign_account.id})

    def test_referenced_payroll_evidence_cannot_be_deleted(self):
        run = self.env["hr.payslip.run"].create(
            {
                "name": "Security test batch",
                "date_start": "2026-01-01",
                "date_end": "2026-01-31",
                "company_id": self.company.id,
                "journal_id": self.journal.id,
            }
        )
        self.payslip.write({"payslip_run_id": run.id})

        with self.assertRaises(UserError):
            self.ruleset.unlink()
        with self.assertRaises(UserError):
            self.contract.unlink()
        with self.assertRaises(UserError):
            self.structure.unlink()
        with self.assertRaises(UserError):
            run.unlink()
