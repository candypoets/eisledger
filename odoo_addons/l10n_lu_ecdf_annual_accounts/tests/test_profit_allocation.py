"""Native ORM regression: annual decision, French document and allocation entry."""
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestProfitAllocation(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env['res.company'].create({'name': 'Atelier Test S.à r.l.', 'company_registry': 'B000001',
                                                     'country_id': cls.env.ref('base.lu').id})
        cls.env['account.chart.template'].try_loading('lu', company=cls.company, install_demo=False)
        cls.env = cls.env(context=dict(cls.env.context, allowed_company_ids=[cls.company.id]))
        cls.owner = cls.env['res.partner'].create({'name': 'Marie Test'})

    def _allocation(self, dividend=30000.0, state='locally_validated', **kw):
        accounts = self.env['lu.annual.accounts'].create({'period_start': '2025-01-01', 'period_end': '2025-12-31',
                                                          'company_id': self.company.id})
        lines = [('balance', '303', 12000.0), ('balance', '309', 0.0), ('balance', '319', 0.0),
                 ('balance', '321', 40000.0), ('balance', '323', 0.0)]
        self.env['lu.annual.accounts.line'].create([
            {'annual_accounts_id': accounts.id, 'section': s, 'field_id': f, 'label': f,
             'current_amount': a, 'previous_amount': 0.0} for s, f, a in lines])
        accounts.write({'state': state})
        return self.env['lu.profit.allocation'].create({
            'annual_accounts_id': accounts.id, 'decision_date': '2026-05-12', 'dividend_amount': dividend,
            'manager_names': 'Marie Test',
            'shareholder_ids': [(0, 0, {'name': 'Marie Test', 'partner_id': self.owner.id, 'units': 100})], **kw})

    def test_sole_shareholder_decision_is_computed_documented_and_posted(self):
        record = self._allocation()
        record.action_compute()
        self.assertEqual((record.legal_allocation, record.carried_forward, record.withholding),
                         (1200.0, 8800.0, 4500.0))
        self.assertEqual(record.shareholder_ids.net, 25500.0)

        html = self.env['ir.actions.report']._render_qweb_html(
            'l10n_lu_ecdf_annual_accounts.report_profit_allocation_document', record.ids)[0].decode()
        for text in ("associé unique", '1er janvier 2025', 'Dotation à la réserve légale', '1 200,00 EUR',
                     '30 000,00 EUR', 'Décharge', '12 mai 2026'):
            self.assertIn(text, html)

        record.action_generate_document()
        self.assertEqual(record.state, 'generated')
        self.assertTrue(record.document_sha256)
        with self.assertRaises(UserError):
            record.action_post_allocation()

        record.write({'signed_filename': 'decision-signee.pdf', 'signed_sha256': 'b' * 64,
                      'signed_source': '<signed@example.test>'})
        record.action_record_signed()
        record.action_post_allocation()
        move = record.move_id
        self.assertEqual(move.state, 'posted')
        by_code = {}
        for line in move.line_ids:
            by_code[line.account_id.code[:5]] = by_code.get(line.account_id.code[:5], 0.0) + line.balance
        self.assertAlmostEqual(by_code[next(c for c in by_code if c.startswith('131'))], -1200.0)
        self.assertAlmostEqual(by_code[next(c for c in by_code if c.startswith('4712'))], -25500.0)
        self.assertAlmostEqual(by_code[next(c for c in by_code if c.startswith('46125'))], -4500.0)
        self.assertAlmostEqual(by_code[next(c for c in by_code if c.startswith('1412'))], -8800.0)
        self.assertAlmostEqual(sum(by_code.values()), 0.0)

    def test_unvalidated_accounts_and_excess_dividend_are_refused(self):
        with self.assertRaisesRegex(UserError, 'Validate the annual accounts'):
            self._allocation(state='computed').action_compute()
        record = self._allocation(dividend=38800.01)
        with self.assertRaisesRegex(UserError, 'exceeds the amount available'):
            record.action_compute()

    def test_exemption_requires_evidenced_basis(self):
        record = self._allocation()
        record.shareholder_ids.withholding_exempt = True
        with self.assertRaisesRegex(UserError, 'basis of the withholding exemption'):
            record.action_compute()
