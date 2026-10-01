"""Periodic adapter selection against native Odoo cash-basis recognition.

No independent tax-rate calculation, injected tags or mocked ledger extraction.
All records belong to a new synthetic company and roll back with TransactionCase.
"""
import json
from decimal import Decimal
from uuid import uuid4

from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from odoo.exceptions import UserError


@tagged('post_install', '-at_install')
class TestPeriodicAlignment(TransactionCase):
    def setUp(self):
        super().setUp()
        self.env['ir.config_parameter'].sudo().set_param('l10n_lu_ecdf.allocator_mode', 'local_test')
        self.env.company.currency_id = self.env.ref('base.EUR')

    def test_partial_payment_native_exigibility_and_unpaid_exclusion(self):
        self._exercise_cash(purchase=False)

    def test_purchase_cash_exigibility_does_not_force_receipts_regime(self):
        self._exercise_cash(purchase=True)

    def _exercise_cash(self, purchase):
        company = self.env['res.company'].create({
            'name': f'SYNTHETIC annual cash adapter {uuid4().hex}',
            'country_id': self.env.ref('base.lu').id,
            'currency_id': self.env.ref('base.EUR').id,
        })
        env = self.env(context={**self.env.context, 'allowed_company_ids': company.ids})
        env['account.chart.template'].try_loading('lu', company, install_demo=False)

        def account(code, kind, reconcile=False):
            return env['account.account'].create({
                'name': 'SYNTHETIC ' + code, 'code': code,
                'account_type': kind, 'reconcile': reconcile, 'company_id': company.id,
            })

        base_account = account('SYN.CABA.BASE', 'income')
        transition = account('SYN.CABA.TRANSIT', 'liability_current', True)
        cash_journal = env['account.journal'].create({
            'name': 'SYNTHETIC cash basis', 'code': 'SCAB', 'type': 'general',
            'company_id': company.id,
        })
        company.write({'tax_exigibility': True,
                       'tax_cash_basis_journal_id': cash_journal.id,
                       'account_cash_basis_base_account_id': base_account.id})
        # Explicit synthetic cash-basis configuration of the native LU tax.
        # Keep Odoo's rate, repartition accounts and tags entirely unchanged.
        tax = env.ref(f"account.{company.id}_lu_2015_tax_{'AB' if purchase else 'VB'}-PA-17")
        tax.write({'active': True, 'tax_exigibility': 'on_payment',
                   'cash_basis_transition_account_id': transition.id})
        revenue = env['account.account'].search([
            ('company_id', '=', company.id), ('account_type', '=', 'expense' if purchase else 'income'),
            ('id', '!=', base_account.id), ('deprecated', '=', False)], limit=1)
        self.assertTrue(revenue)
        partner = env['res.partner'].create({'name': 'SYNTHETIC cash customer',
                                             'country_id': env.ref('base.lu').id})

        def invoice(label, amount):
            move = env['account.move'].create({
                'move_type': 'in_invoice' if purchase else 'out_invoice', 'partner_id': partner.id,
                'invoice_date': '2024-02-10', 'date': '2024-02-10',
                'invoice_line_ids': [(0, 0, {'name': label, 'quantity': 1,
                    'price_unit': amount, 'account_id': revenue.id,
                    'tax_ids': [(6, 0, tax.ids)]})],
            })
            move.action_post()
            return move

        partial = invoice('SYNTHETIC partially paid goods', 100)
        unpaid = invoice('SYNTHETIC unpaid goods', 200)
        bank = env['account.journal'].create({
            'name': 'SYNTHETIC payment bank', 'code': 'SPAY', 'type': 'bank',
            'company_id': company.id,
        })
        outstanding = account('SYN.PAY.OUTSTANDING', 'asset_current', True)
        methods = bank.outbound_payment_method_line_ids if purchase else bank.inbound_payment_method_line_ids
        method = methods.filtered(
            lambda item: item.code == 'manual')[:1]
        self.assertTrue(method)
        method.payment_account_id = outstanding

        def pay(amount, day):
            wizard = env['account.payment.register'].with_context(
                active_model='account.move', active_ids=partial.ids).create({
                    'journal_id': bank.id, 'payment_method_line_id': method.id,
                    'payment_date': day, 'amount': amount,
                })
            payments = wizard._create_payments()
            self.assertTrue(payments)
            self.assertTrue(all(payment.state == 'posted' for payment in payments))
            return payments

        annual = env['lu.vat.declaration'].create({
            'name': 'SYNTHETIC periodic cash adapter only',
            'filing_frequency': 'monthly', 'period_start': '2024-02-01',
            'period_end': '2024-02-29',
        })
        tax_field = '458' if purchase else '702'
        if not purchase:
            with self.assertRaisesRegex(UserError, 'explicitly select cash'):
                annual.action_compute()
            annual.accounting_regime = 'cash'
        else:
            self.assertTrue(annual.action_compute())
            self.assertEqual(annual.accounting_regime, 'accrual')

        def assert_adapter():
            self.assertTrue(annual.action_compute())
            snapshot = json.loads(annual.calculation_trace_json)
            lines = env['account.move.line'].search([
                ('company_id', '=', company.id), ('parent_state', '=', 'posted'),
                ('date', '>=', annual.period_start), ('date', '<=', annual.period_end)])
            eligible = env['account.move.line'].search(
                [('id', 'in', lines.ids)] + env['account.move.line']._get_tax_exigible_domain())
            self.assertEqual(set(snapshot['tax_report_eligible_ids']), set(eligible.ids))
            self.assertEqual(snapshot['recognition_provider'],
                             'odoo.account.move.line._get_tax_exigible_domain')
            self.assertFalse(snapshot['tax_recalculated'])
            self.assertEqual(snapshot['choices'], {'204':'1','205':'0'} if purchase else {'204':'0','205':'1'})
            values = snapshot['fields']
            # Adapter-only expected values: native tagged posted balances/signs.
            # Never derive a tax amount from the configured rate or payment ratio.
            for field in (('458',) if purchase else ('701', '702')):
                amount = Decimal('0')
                for line in eligible:
                    for tag in line.with_context(lang='en_US').tax_tag_ids:
                        if tag.name in ('+' + field, '-' + field):
                            amount += (Decimal(str(line.balance))
                                       * (1 if tag.name.startswith('+') else -1)
                                       * (-1 if line.tax_tag_invert else 1))
                self.assertEqual(Decimal(values.get(field, '0')), amount)
            return eligible, values

        eligible, before = assert_adapter()
        taxed_originals = (partial | unpaid).line_ids.filtered(
            lambda line: line.tax_ids or line.tax_line_id)
        self.assertFalse(taxed_originals & eligible)
        self.assertEqual(Decimal(before.get(tax_field, '0')), 0)

        pay(partial.amount_total / 2, '2024-02-20')
        self.assertGreater(partial.amount_residual, 0)
        self.assertLess(partial.amount_residual, partial.amount_total)
        self.assertEqual(unpaid.amount_residual, unpaid.amount_total)
        caba = env['account.move'].search([
            ('tax_cash_basis_origin_move_id', '=', partial.id), ('state', '=', 'posted')])
        self.assertTrue(caba, 'Native reconciliation must create cash-basis entries')
        eligible, after = assert_adapter()
        self.assertTrue(caba.line_ids & eligible)
        self.assertFalse(taxed_originals & eligible)
        self.assertGreater(Decimal(after.get(tax_field, '0')), 0)
        self.assertLess(Decimal(after[tax_field]), Decimal(str(partial.amount_tax)))
        self.assertFalse(env['account.move'].search([
            ('tax_cash_basis_origin_move_id', '=', unpaid.id)]))

        # Recognition outside the selected year must not leak into this adapter run.
        pay(partial.amount_residual, '2025-01-10')
        eligible, next_year = assert_adapter()
        self.assertEqual(next_year, after)
        later = env['account.move'].search([
            ('tax_cash_basis_origin_move_id', '=', partial.id), ('date', '>=', '2025-01-01')])
        self.assertTrue(later)
        self.assertFalse(later.line_ids & eligible)
        # Same native selection works for the quarterly adapter; regime changes
        # detach current artifacts without deleting immutable history.
        annual.write({'filing_frequency':'quarterly','period_start':'2024-01-01','period_end':'2024-03-31'})
        _, quarter = assert_adapter()
        self.assertEqual(quarter, after)
        company.write({'l10n_lu_ecdf_matricule':'20210000000',
                       'l10n_lu_ecdf_file_prefix':'ABCDEF','l10n_lu_ecdf_interface':'ABCDEF'})
        annual.action_generate_xml()
        annual.action_validate_xml()
        version = annual.filing_version_id
        self.assertIn('<Choice id="205">0</Choice>' if purchase else '<Choice id="205">1</Choice>', version.xml_content)
        if purchase:
            self.assertEqual(annual.accounting_regime, 'accrual')
            return
        annual.accounting_regime = 'accrual'
        self.assertFalse(annual.filing_version_id)
        self.assertTrue(version.exists())
        with self.assertRaisesRegex(UserError, 'explicitly select cash'):
            annual.action_generate_xml()

    def test_duplicate_report_definitions_fail_closed(self):
        report = self.env.ref('l10n_lu.l10n_lu_tax_report_section_1')
        self.env['account.report.line'].create({
            'name':'SYNTHETIC duplicate', 'code':'LUTAX_701', 'report_id':report.id,
            'expression_ids':[(0,0,{'label':'balance','engine':'tax_tags','formula':'701'})],
        })
        declaration = self.env['lu.vat.declaration'].new({})
        with self.assertRaisesRegex(UserError, 'Duplicate'):
            declaration._report_definitions()

    def test_missing_tax_and_supplied_rounding_difference(self):
        company = self.env.company
        company.write({'l10n_lu_ecdf_matricule':'20210000000',
                       'l10n_lu_ecdf_file_prefix':'ABCDEF','l10n_lu_ecdf_interface':'ABCDEF'})
        for frequency,end in [('monthly','2024-02-29'),('quarterly','2024-03-31')]:
            record = self.env['lu.vat.declaration'].create({
                'filing_frequency':frequency,'period_start':'2024-02-01' if frequency=='monthly' else '2024-01-01', 'period_end':end})
            self.env['lu.vat.declaration.line'].create([
                {'declaration_id':record.id,'field_id':field,'amount':100,'source':'manual'}
                for field in ('472','701')])
            with self.assertRaisesRegex(UserError, 'tax amount 702'):
                record.action_generate_xml()
            self.env['lu.vat.declaration.line'].create({
                'declaration_id':record.id,'field_id':'702','amount':16.99,'source':'manual'})
            record.action_generate_xml()
            record.action_validate_xml()
            self.assertEqual(Decimal(json.loads(record.filing_version_id.snapshot_json)['fields']['702']), Decimal('16.99'))
            self.assertIn('<NumericField id="702">16,99</NumericField>', record.xml_content)
