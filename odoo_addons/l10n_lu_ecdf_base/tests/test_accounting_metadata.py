"""Native account setup and evidenced invoice deadlines in a disposable ledger."""
import json
from datetime import date

from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from odoo.exceptions import ValidationError


@tagged('post_install', '-at_install')
class TestAccountingMetadata(TransactionCase):
    def setUp(self):
        super().setUp()
        self.env.company.country_id = self.env.ref('base.lu')
        self.env['account.chart.template'].try_loading('lu', self.env.company, install_demo=False)
        self.partner = self.env['res.partner'].create({'name': 'SYNTHETIC deadline supplier'})
        self.source = json.dumps([{'reference': 'synthetic/source.pdf', 'sha256': 'a' * 64}])

    def bill(self, **values):
        account = self.env['account.account'].search([('company_id', '=', self.env.company.id),
            ('account_type', '=', 'expense')], limit=1)
        return self.env['account.move'].create({'move_type': 'in_invoice', 'partner_id': self.partner.id,
            'invoice_date': '2026-04-18', 'date': '2026-04-18', 'invoice_line_ids': [(0, 0, {
                'name': 'SYNTHETIC source line', 'quantity': 1, 'price_unit': 100,
                'account_id': account.id, 'tax_ids': [(6, 0, [])]})], **values})

    def test_default_bank_mapping_requires_native_journal_role(self):
        journal = self.env['account.journal'].create({'name': 'SYNTHETIC bank', 'code': 'SBK', 'type': 'bank'})
        bank = journal.default_account_id
        self.assertRegex(bank.code, r'^5130\d{2}$')
        self.assertEqual(bank.lu_default_pcn_code, '5131')
        bank.lu_pcn_code = '5132'
        bank._compute_lu_default_pcn_code()
        self.assertEqual(bank.lu_pcn_code, '5132')
        self.assertEqual(bank.lu_default_pcn_code, '5131')
        custom = self.env['account.account'].create({'name': 'SYNTHETIC unsupported account',
            'code': '513099', 'account_type': 'asset_cash', 'company_id': self.env.company.id})
        self.assertFalse(custom.lu_pcn_code)
        self.assertFalse(custom.lu_default_pcn_code)
        custom.lu_pcn_code = '5131'
        self.assertEqual(custom.lu_pcn_code, '5131')
        cash = self.env['account.journal'].create({'name': 'SYNTHETIC cash', 'code': 'SCS', 'type': 'cash'})
        self.assertEqual(cash.default_account_id.lu_default_pcn_code, '516')

    def test_native_date_fallback_is_not_a_verified_deadline(self):
        bill = self.bill()
        bill.action_post()
        self.assertTrue(bill.invoice_date_due)
        self.assertEqual(bill.lu_due_date_basis, 'unknown')
        self.assertFalse(bill.lu_verified_due_date)
        self.assertEqual(bill.amount_total, 100)

    def test_evidenced_deadline_invalidates_when_native_date_changes(self):
        self.partner.property_supplier_payment_term_id = self.env.ref('account.account_payment_term_30days')
        bill = self.bill(invoice_date_due='2026-05-18', invoice_payment_term_id=False, lu_source_due_date='2026-05-18',
                         lu_due_date_sources_json=self.source)
        self.assertEqual(bill.lu_due_date_basis, 'date')
        self.assertEqual(bill.lu_verified_due_date, date(2026, 5, 18))
        bill.invoice_date_due = '2026-05-19'
        self.assertEqual(bill.lu_due_date_basis, 'unknown')
        self.assertFalse(bill.lu_verified_due_date)

    def test_native_term_calculation_requires_source_evidence(self):
        term = self.env.ref('account.account_payment_term_30days')
        bill = self.bill(invoice_payment_term_id=term.id)
        self.assertEqual(bill.lu_due_date_basis, 'unknown')
        bill.write({'lu_source_payment_term_id': term.id, 'lu_due_date_sources_json': self.source})
        self.assertEqual(bill.lu_due_date_basis, 'payment_term')
        self.assertEqual(bill.lu_verified_due_date, date(2026, 5, 18))
        bill.invoice_date_due = '2026-05-19'
        self.assertEqual(bill.lu_due_date_basis, 'unknown')
        self.assertFalse(bill.lu_verified_due_date)
        bill.write({'invoice_payment_term_id': term.id, 'lu_source_payment_term_id': term.id})
        bill.invoice_payment_term_id = self.env.ref('account.account_payment_term_immediate')
        self.assertEqual(bill.lu_due_date_basis, 'unknown')
        self.assertFalse(bill.lu_verified_due_date)

    def test_unbound_or_conflicting_deadline_evidence_is_rejected(self):
        for values in ({'lu_source_due_date': '2026-05-18'},
                       {'lu_due_date_sources_json': '{"invented":true}'},
                       {'lu_source_due_date': '2026-05-18', 'lu_source_payment_term_id':
                        self.env.ref('account.account_payment_term_30days').id,
                        'lu_due_date_sources_json': self.source}):
            with self.assertRaises(ValidationError), self.cr.savepoint():
                self.bill(**values)

    def test_reporting_override_survives_native_dependency_recomputation(self):
        account = self.env['account.account'].create({'code': '606991', 'name': 'Synthetic reporting lifecycle',
            'account_type': 'expense', 'company_id': self.env.company.id})
        self.assertEqual(account.lu_annual_vat_fields, '155')
        self.assertEqual(account.lu_vat_purchase_category, 'stocks')
        account.write({'lu_annual_vat_fields': '188', 'lu_vat_purchase_category': 'fixed_assets',
                       'lu_reporting_reason': 'Synthetic evidence-backed override', 'lu_reporting_evidence_json': self.source})
        account.write({'code': '609991', 'name': 'Changed purpose', 'account_type': 'expense_direct_cost'})
        tag = self.env['account.account.tag'].create({'name': 'TVA_DECA:155', 'applicability': 'accounts'})
        account.tag_ids = [(4, tag.id)]
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertEqual(account.lu_annual_vat_fields, '188')
        self.assertEqual(account.lu_vat_purchase_category, 'fixed_assets')
        self.assertTrue(account.lu_reporting_review_required)
        self.assertEqual(account.lu_default_annual_vat_fields, '155')
        self.assertEqual(account.lu_reporting_evidence_json, self.source)
        account.write({'lu_annual_vat_fields': False})
        self.assertEqual(account._lu_annual_reporting_fields(2025)[account.id], [])
        account.write({'lu_annual_vat_override_set': False})
        self.assertEqual(account.lu_annual_vat_fields, '155')

    def migration(self, phase):
        import importlib.util
        from pathlib import Path
        path = Path(__file__).parents[1] / f'migrations/17.0.6.0.16/{phase}-migration.py'
        spec = importlib.util.spec_from_file_location(f'reporting_{phase}_migration', path)
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        return module

    def test_upgrade_keeps_defaults_and_flags_only_differing_classifications(self):
        Account = self.env['account.account']
        default = Account.create({'code': '606993', 'name': 'Synthetic legacy default',
            'account_type': 'expense', 'company_id': self.env.company.id})
        explicit = Account.create({'code': '609992', 'name': 'Synthetic legacy explicit',
            'account_type': 'expense', 'company_id': self.env.company.id})
        self.env.flush_all()
        # Pre-upgrade shape: effective values stored, no override bookkeeping.
        self.cr.execute("""UPDATE account_account SET lu_annual_vat_override = NULL,
            lu_annual_vat_override_set = NULL, lu_purchase_category_override = NULL,
            lu_purchase_category_override_set = NULL, lu_reporting_review_required = NULL,
            lu_reporting_reason = NULL WHERE id IN %s""", (tuple([default.id, explicit.id]),))
        self.cr.execute('UPDATE account_account SET lu_annual_vat_fields=%s, lu_vat_purchase_category=%s WHERE id=%s',
                        ('155', 'stocks', default.id))
        self.cr.execute('UPDATE account_account SET lu_annual_vat_fields=%s, lu_vat_purchase_category=%s WHERE id=%s',
                        ('188', 'stocks', explicit.id))
        self.migration('pre').migrate(self.cr, '17.0.6.0.15')
        self.migration('post').migrate(self.cr, '17.0.6.0.15')
        self.env.invalidate_all()
        self.assertFalse(default.lu_annual_vat_override_set)
        self.assertFalse(default.lu_purchase_category_override_set)
        self.assertFalse(default.lu_reporting_review_required)
        self.assertEqual(default.lu_annual_vat_fields, '155')
        self.assertTrue(explicit.lu_annual_vat_override_set)
        self.assertFalse(explicit.lu_purchase_category_override_set)
        self.assertTrue(explicit.lu_reporting_review_required)
        self.assertIn('original override intent unavailable', explicit.lu_reporting_reason)
        # Defaults keep following native changes; explicit values survive them.
        default.write({'code': '606994'})
        explicit.write({'code': '606995'})
        self.env.flush_all(); self.env.invalidate_all()
        self.assertEqual(default.lu_annual_vat_fields, '155')
        self.assertEqual(explicit.lu_annual_vat_fields, '188')
        default.write({'code': '601994'})
        self.env.flush_all(); self.env.invalidate_all()
        self.assertEqual(default.lu_annual_vat_fields, '')
        self.assertFalse(default.lu_reporting_review_required)
        self.cr.execute("SELECT 1 FROM information_schema.columns WHERE table_name='account_account' AND column_name='lu_premigration_staged'")
        self.assertIsNone(self.cr.fetchone())
