"""The reconcile story's four bank-line shapes, against native Odoo/OCA (repair plan step 3).

Jev is stubbed: where the story would ask Jev, the test supplies the selection Jev
would return and makes the same RPC-level calls the story makes
(src/eisledger/pipeline/stories/reconcile.py): eisledger_apply_reconcile_rules
first, then eisledger_reconcile_selected with the selected items together, then
a read-back of is_reconciled. Odoo computes every partial and residual; the
fixture amounts are inputs only.
"""
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.tests import tagged


@tagged('post_install', '-at_install')
class TestReconcileStoryCases(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls, chart_template_ref=None):
        super().setUpClass(chart_template_ref=chart_template_ref)
        cls.company = cls.company_data['company']
        cls.bank = cls.company_data['default_journal_bank']
        # Loading the test company's chart gave it the shipped default rule.
        assert cls.env['ir.model.data'].search_count([
            ('module', '=', 'eisledger_bank_reconcile'),
            ('name', '=', f'unique_reference_match_{cls.company.id}')]) == 1
        cls.partner_bank = cls.env['res.partner.bank'].create({
            'acc_number': 'LU28 0019 4006 4475 0000', 'partner_id': cls.partner_a.id})
        cls.key = 0

    def bill(self, ref, price, partner=None):
        move = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': (partner or self.partner_a).id, 'ref': ref,
            'invoice_date': '2026-03-01', 'date': '2026-03-01',
            'invoice_line_ids': [(0, 0, {'name': ref, 'quantity': 1, 'price_unit': price,
                                         'account_id': self.company_data['default_account_expense'].id,
                                         'tax_ids': [(6, 0, [])]})]})
        move.action_post()
        return move

    def open_item(self, move):
        return move.line_ids.filtered(lambda l: l.account_id.account_type == 'liability_payable' and not l.reconciled)

    def statement_line(self, label, amount, **values):
        type(self).key += 1
        return self.env['account.bank.statement.line'].with_context(eisledger_defer_rules=True).create({
            'journal_id': self.bank.id, 'date': '2026-03-14', 'payment_ref': label, 'amount': amount,
            'eisledger_import_key': f'test-source:p1:l{self.key}', **values})

    def jev_stub_apply(self, line, moves):
        """What the story does after Jev selected `moves`: apply their open items together."""
        items = self.env['account.move.line']
        for move in moves:
            items |= self.open_item(move)
        result = line.eisledger_reconcile_selected(items.ids)
        line.invalidate_recordset()
        return result

    # 1 line -> 1 invoice, reference in the label: Odoo's rule alone reconciles it.
    def test_one_line_one_invoice_reference_in_label(self):
        bill = self.bill('INV-2026-114', 1171)
        line = self.statement_line('VIR GARAGE WEBER FACT INV-2026-114', -1171)
        [outcome] = line.eisledger_apply_reconcile_rules()
        line.invalidate_recordset()
        self.assertEqual(outcome['status'], 'reconciled_native')
        self.assertTrue(line.is_reconciled)
        self.assertTrue(self.open_item(bill) == self.env['account.move.line'])
        self.assertIn(bill.payment_state, ('paid', 'in_payment'))

    # A reference inside a longer identifier is not a match; the line stays for step 2.
    def test_reference_suffix_is_not_matched(self):
        self.bill('INV-2026-115', 50)
        line = self.statement_line('FACT INV-2026-1150', -50)
        [outcome] = line.eisledger_apply_reconcile_rules()
        self.assertEqual(outcome['status'], 'unresolved')
        self.assertFalse(line.is_reconciled)

    # N lines -> 1 invoice (instalments): each line alone; partial, then full.
    def test_instalments_partial_then_full(self):
        bill = self.bill('INV-2026-200', 1000)
        item = self.open_item(bill)
        first = self.statement_line('ACOMPTE 1 GARAGE WEBER', -400, partner_id=self.partner_a.id)
        second = self.statement_line('SOLDE GARAGE WEBER', -600, partner_id=self.partner_a.id)
        for line in (first, second):
            [outcome] = line.eisledger_apply_reconcile_rules()
            self.assertEqual(outcome['status'], 'unresolved')
        result = self.jev_stub_apply(first, bill)
        self.assertTrue(first.is_reconciled)
        self.assertTrue(result['partial'])
        self.assertFalse(item.reconciled)
        self.assertTrue(item.amount_residual)          # Odoo's residual, still open
        result = self.jev_stub_apply(second, bill)
        self.assertTrue(second.is_reconciled)
        self.assertFalse(result['partial'])
        self.assertTrue(item.reconciled)

    # 1 line -> N invoices: Odoo's rule refuses several references; yes/no per
    # candidate selects both, applied in one call.
    def test_one_line_several_invoices_one_apply(self):
        first, second = self.bill('A-101', 300), self.bill('A-102', 200)
        items = self.open_item(first) | self.open_item(second)
        line = self.statement_line('FACTURES A-101 A-102', -500)
        [outcome] = line.eisledger_apply_reconcile_rules()
        self.assertEqual(outcome['status'], 'unresolved')
        self.assertEqual(outcome['reason'], 'ambiguous_business_reference')
        self.assertEqual(set(outcome['reference_candidate_ids']), set(items.ids))
        result = self.jev_stub_apply(line, first | second)
        self.assertEqual(result['status'], 'reconciled_native')
        self.assertTrue(line.is_reconciled)
        self.assertTrue(all(items.mapped('reconciled')))

    # No reference: the partner comes from the line's IBAN; Jev picks among that
    # partner's open invoices.
    def test_no_reference_partner_from_iban(self):
        bill = self.bill('INV-2026-300', 250)
        self.bill('INV-2026-301', 90, partner=self.partner_b)
        line = self.statement_line('VIREMENT', -250, account_number='LU280019400644750000')
        [outcome] = line.eisledger_apply_reconcile_rules()
        self.assertEqual(outcome['status'], 'unresolved')
        self.assertEqual(line._retrieve_partner(), self.partner_a)
        self.jev_stub_apply(line, bill)
        self.assertTrue(line.is_reconciled)
        self.assertTrue(self.open_item(bill) == self.env['account.move.line'])

    # No reference and no partner: nothing to select; the line stays open (the
    # story blocks it and asks the client which invoice it pays).
    def test_no_reference_no_partner_stays_open(self):
        self.bill('INV-2026-400', 75)
        line = self.statement_line('VIREMENT', -75)
        [outcome] = line.eisledger_apply_reconcile_rules()
        self.assertEqual(outcome['status'], 'unresolved')
        self.assertFalse(outcome['candidate_ids'])
        self.assertFalse(line.is_reconciled)

    # A selection Odoo no longer accepts is refused, never forced.
    def test_selected_item_of_opposite_direction_is_refused(self):
        bill = self.bill('INV-2026-500', 60)
        line = self.statement_line('REMBOURSEMENT INV-2026-500', 60)
        result = self.jev_stub_apply(line, bill)
        self.assertEqual(result['reason'], 'selected_item_no_longer_eligible')
        self.assertFalse(line.is_reconciled)
