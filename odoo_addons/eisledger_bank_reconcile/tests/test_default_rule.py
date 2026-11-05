from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestDefaultReferenceRule(TransactionCase):

    def rules(self, company):
        data = self.env['ir.model.data'].search([
            ('module', '=', 'eisledger_bank_reconcile'), ('model', '=', 'account.reconcile.model')])
        return self.env['account.reconcile.model'].search([
            ('id', 'in', data.mapped('res_id')), ('company_id', '=', company.id)])

    def assert_reference_rule(self, company):
        rule = self.rules(company)
        self.assertEqual(len(rule), 1, company.name)
        self.assertEqual(rule.rule_type, 'invoice_matching')
        self.assertTrue(rule.auto_reconcile)
        self.assertTrue(rule.unique_matching)
        self.assertTrue(rule.match_text_location_reference)
        self.assertTrue(rule.match_same_currency)
        self.assertFalse(rule.allow_payment_tolerance)
        return rule

    def test_installed_companies_with_a_chart_have_the_rule(self):
        # The chart install that follows module install deletes reconcile models;
        # the rule must survive it for the tenant company.
        companies = self.env['res.company'].search([('chart_template', '!=', False)])
        self.assertTrue(companies)
        for company in companies:
            self.assert_reference_rule(company)

    def test_first_chart_load_recreates_the_rule(self):
        company = self.env['res.company'].create({
            'name': 'Second LU company', 'country_id': self.env.ref('base.lu').id,
            'currency_id': self.env.ref('base.EUR').id})
        self.env['account.reconcile.model']._eisledger_ensure_reference_rule(company)
        self.env['account.chart.template'].try_loading('lu', company, install_demo=False)
        rule = self.assert_reference_rule(company)
        # Idempotent: ensuring again (or reloading the chart) adds no duplicate.
        self.assertEqual(self.env['account.reconcile.model']._eisledger_ensure_reference_rule(company), rule)
        self.env['account.chart.template'].try_loading('lu', company, install_demo=False)
        self.assertEqual(self.assert_reference_rule(company), rule)
