"""Native tax calculation/grouping and report refresh on synthetic LU records."""
import base64
import json
from datetime import date
from unittest.mock import patch

from odoo import fields
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestPurchaseReporting(TransactionCase):
    def setUp(self):
        super().setUp()
        company = self.env.company
        company.write({'country_id': self.env.ref('base.lu').id,
                       'l10n_lu_vat_filing_regime': 'quarterly'})
        self.env['account.chart.template'].try_loading('lu', company, install_demo=False)
        self.tax = self.env.ref(f'account.{company.id}_lu_2015_tax_AB-PA-17')
        self.partner = self.env['res.partner'].create({'name': 'SYNTHETIC supplier'})
        def account(code, kind):
            return self.env['account.account'].search([('company_id', '=', company.id), ('code', '=', code)], limit=1) or self.env['account.account'].create({
                'company_id': company.id, 'code': code, 'account_type': kind, 'name': 'SYNTHETIC ' + code})
        self.stocks = account('606100', 'expense')
        self.fixed = account('221100', 'asset_fixed')
        self.operating = account('611100', 'expense')
        # Refresh stored defaults in the disposable DB after code-only upgrades.
        # PCN numeric account tags must never be interpreted as annual VAT tags.
        self.env['account.account'].search([('company_id', '=', company.id)])._compute_lu_annual_fields()

    def bill(self, move_type='in_invoice'):
        bill = self.env['account.move'].create({'move_type': move_type, 'partner_id': self.partner.id,
            'invoice_date': '2025-02-10', 'date': '2025-02-10', 'invoice_line_ids': [
                (0, 0, {'name': 'Source merchandise', 'quantity': 1, 'price_unit': 18500,
                        'account_id': self.stocks.id, 'tax_ids': [(6, 0, self.tax.ids)]}),
                (0, 0, {'name': 'Source capital expenditure', 'quantity': 1, 'price_unit': 4200,
                        'account_id': self.fixed.id, 'tax_ids': [(6, 0, self.tax.ids)]})]})
        bill.action_post()
        return bill

    def test_mixed_bill_native_amounts_and_annual_categories(self):
        self.assertEqual(self.stocks.lu_vat_purchase_category, 'stocks')
        self.assertEqual(self.stocks.lu_annual_vat_fields, '155')
        self.assertEqual(self.fixed.lu_vat_purchase_category, 'fixed_assets')
        self.assertEqual(self.operating.lu_vat_purchase_category, 'operating')
        bill = self.bill()
        self.assertEqual(bill.amount_tax, 3859)
        lines = bill.line_ids.filtered('tax_line_id')
        self.assertEqual(len(lines), 2)
        self.assertEqual({line.lu_vat_purchase_category: line.balance for line in lines},
                         {'stocks': 3145, 'fixed_assets': 714})
        annual = self.env['lu.annual.vat.declaration'].create({'name': 'SYNTHETIC annual VAT', 'year': 2025, 'filing_regime': 'quarterly'})
        annual.action_compute()
        values = annual.working_draft_values()['fields']
        self.assertEqual({key: values[key] for key in ('077', '081', '155', '771')},
                         {'077': '3145.00', '081': '714.00', '155': '18500.00', '771': '18500.00'})
        self.assertFalse(annual.version_id)
        # Legacy mixed-purpose postings must stay unresolved, without a VAT split.
        lines.write({'lu_vat_purchase_category': False})
        self.assertTrue(all(not line._lu_purchase_category() for line in lines))

    def test_refund_and_cash_basis_metadata_preserve_native_outputs(self):
        credit = self.bill('in_refund')
        self.assertEqual({line.lu_vat_purchase_category: line.balance for line in credit.line_ids.filtered('tax_line_id')},
                         {'stocks': -3145, 'fixed_assets': -714})
        # Native CABA preparation remains the amount authority; our override only
        # carries the original posting classification into the returned values.
        line = credit.line_ids.filtered('tax_line_id')[0]
        partial = self.env['account.partial.reconcile']
        values = partial._prepare_cash_basis_tax_line_vals(line, -10, -10)
        self.assertEqual(values['credit'], 10)
        self.assertEqual(values['debit'], 0)
        self.assertEqual(values['lu_vat_purchase_category'], line.lu_vat_purchase_category)
        annual = self.env['lu.annual.vat.declaration'].create({'name': 'SYNTHETIC refund VAT',
            'year': 2025, 'filing_regime': 'quarterly'})
        annual.action_compute()
        self.assertEqual(annual.working_draft_values()['fields']['077'], '-3145.00')
        self.assertEqual(annual.working_draft_values()['fields']['081'], '-714.00')

    def test_purchase_purpose_does_not_change_native_global_rounding(self):
        self.env.company.tax_calculation_rounding_method = 'round_globally'
        bill = self.env['account.move'].create({'move_type': 'in_invoice', 'partner_id': self.partner.id,
            'invoice_date': '2025-02-10', 'invoice_line_ids': [(0, 0, {
                'name': 'SYNTHETIC rounding control', 'quantity': 1, 'price_unit': 0.03,
                'account_id': self.stocks.id, 'tax_ids': [(6, 0, self.tax.ids)]}) for _ in range(2)]})
        native = (bill.amount_tax, bill.amount_total)
        bill.invoice_line_ids[-1].account_id = self.fixed
        self.assertEqual((bill.amount_tax, bill.amount_total), native)
        bill.action_post()
        self.assertEqual((bill.amount_tax, bill.amount_total), native)
        self.assertTrue(all(not line._lu_purchase_category() for line in bill.line_ids.filtered('tax_line_id')))

    def test_runtime_settlement_generates_drafts_without_filing_and_reuses_exact_checkpoint(self):
        self.bill()
        workbench = self.env['eisledger.accounting.workbench']
        existing = self.env['lu.vat.declaration'].create({'name': 'SYNTHETIC prior scope',
            'period_start': '2025-01-01', 'period_end': '2025-03-31', 'filing_frequency': 'quarterly'})
        older_checkpoint = self.env['eisledger.accounting.draft'].create({'company_id': self.env.company.id,
            'key': 'SYNTHETIC older checkpoint', 'report_model': existing._name, 'report_id': existing.id})
        # Rendered bytes are mocked here; all ledger calculations are native.
        with patch.object(fields.Date, 'context_today', return_value=date(2025, 10, 6)), \
                patch.object(type(self.env['ir.actions.report']), '_render_qweb_pdf', return_value=(b'%PDF-native draft', 'pdf')):
            outcome = workbench.settle(include_current=True)
            self.assertEqual({report['kind'] for report in outcome['reports']}, {'vat', 'annual_vat', 'year_end'})
            self.assertFalse(outcome['blockers'])
            periodic = [report for report in outcome['reports'] if report['kind'] == 'vat']
            self.assertEqual(sorted(report['scope']['period_start'] for report in periodic),
                             ['2025-01-01', '2025-04-01', '2025-07-01', '2025-10-01'])
            for report in outcome['reports']:
                self.assertTrue(report['working_calculation_succeeded'])
                self.assertNotIn('version_id', report)
                self.assertIn('pdf_attachment_id', report['working_draft'])
                tracker = self.env['eisledger.accounting.draft'].browse(report['checkpoint_id'])
                self.assertEqual(tracker.id, report['working_draft']['tracker_id'])
                raw = base64.b64decode(self.env['ir.attachment'].browse(report['working_draft']['snapshot_attachment_id']).datas)
                snapshot = json.loads(raw)
                self.assertTrue(snapshot['rows'])
                if report['kind'] == 'year_end':
                    self.assertIn('forms', snapshot['native_calculation'])
                if report['kind'] == 'vat' and report['scope']['period_start'] == '2025-07-01':
                    self.assertEqual(snapshot['posted_move_count'], 0)
                    self.assertEqual(snapshot['completeness'], 'unassessed')
                    self.assertFalse(snapshot['filing_ready'])
                    native = self.env[report['model']].browse(report['record_id'])
                    self.assertTrue(all(value.amount == 0 for value in native.ecdf_field_values))
                    html, _ = self.env['ir.actions.report']._render_qweb_html(
                        'l10n_lu_ecdf_base.report_working_draft_document', tracker.ids)
                    self.assertIn(b'Zero figures do not confirm no activity', html)
            self.assertEqual(older_checkpoint.result_json, '{}')
            again = workbench.settle(include_current=True)
            self.assertTrue(all(not report['recomputed'] for report in again['reports']))
            self.assertEqual([r['working_draft'] for r in outcome['reports']], [r['working_draft'] for r in again['reports']])
