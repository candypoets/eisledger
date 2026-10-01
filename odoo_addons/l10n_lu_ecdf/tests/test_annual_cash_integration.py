"""Annual adapter selection against native Odoo cash-basis recognition.

No independent tax-rate calculation, injected tags or mocked ledger extraction.
All records belong to a new synthetic company and roll back with TransactionCase.
"""
import json
from decimal import Decimal
from uuid import uuid4

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestAnnualCashIntegration(TransactionCase):
    def setUp(self):
        super().setUp()
        self.env['ir.config_parameter'].sudo().set_param('l10n_lu_ecdf.allocator_mode', 'local_test')

    def test_partial_payment_native_exigibility_and_unpaid_exclusion(self):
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
        tax = env.ref(f'account.{company.id}_lu_2015_tax_VB-PA-17')
        tax.write({'active': True, 'tax_exigibility': 'on_payment',
                   'cash_basis_transition_account_id': transition.id})
        revenue = env['account.account'].search([
            ('company_id', '=', company.id), ('account_type', '=', 'income'),
            ('id', '!=', base_account.id), ('deprecated', '=', False)], limit=1)
        self.assertTrue(revenue)
        partner = env['res.partner'].create({'name': 'SYNTHETIC cash customer',
                                             'country_id': env.ref('base.lu').id})

        def invoice(label, amount):
            move = env['account.move'].create({
                'move_type': 'out_invoice', 'partner_id': partner.id,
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
        method = bank.inbound_payment_method_line_ids.filtered(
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

        annual = env['lu.annual.vat.declaration'].create({
            'name': 'SYNTHETIC annual cash adapter only', 'year': 2024,
            'source_mode': 'ledger', 'filing_regime': 'annual_only',
            'choice_fields_json': '{"205":1,"999":1}',
            'annual_mapping_json': json.dumps({'accounts': {
                str(revenue.id): {'fields': ['002'], 'sign': -1,
                    'reason': 'Synthetic goods activity; cash allocation requires supplementary facts'},
                str(base_account.id): {'fields': [],
                    'reason': 'Native cash-basis balancing account, not additional turnover'},
            }, 'tags': {}}),
        })

        def assert_adapter():
            # Missing cash activity classification must not discard supported tags.
            self.assertFalse(annual.action_compute())
            snapshot = json.loads(annual.ledger_snapshot_json)
            lines = env['account.move.line'].search([
                ('company_id', '=', company.id), ('parent_state', '=', 'posted'),
                ('date', '>=', '2024-01-01'), ('date', '<=', '2024-12-31')])
            eligible = env['account.move.line'].search(
                [('id', 'in', lines.ids)] + env['account.move.line']._get_tax_exigible_domain())
            self.assertEqual({row['id'] for row in snapshot['entries']}, set(lines.ids))
            self.assertEqual({row['id'] for row in snapshot['entries']
                              if row['tax_report_eligible']}, set(eligible.ids))
            self.assertEqual(snapshot['recognition_provider'],
                             'odoo.account.move.line._get_tax_exigible_domain')
            self.assertTrue(snapshot['cash_basis'])
            for row in snapshot['entries']:
                if row['id'] not in eligible.ids:
                    self.assertEqual(row['tags'], [])
            issues = json.loads(annual.exceptions_json)
            self.assertIn('cash_account_classification', {issue['kind'] for issue in issues})
            values = json.loads(annual.field_values_json)
            # Adapter-only expected values: native tagged posted balances/signs.
            # Never derive a tax amount from the configured rate or payment ratio.
            for field in ('701', '702'):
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
        self.assertEqual(Decimal(before.get('702', '0')), 0)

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
        self.assertGreater(Decimal(after.get('702', '0')), 0)
        self.assertLess(Decimal(after['702']), Decimal(str(partial.amount_tax)))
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
