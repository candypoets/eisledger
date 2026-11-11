"""Bank lines that pay no invoice: fees/interest, liability settlements, own transfers.

The pipeline calls eisledger_book_counterpart, eisledger_reconcile_selected with
account_ids, and eisledger_reconcile_transfer over RPC. Odoo/OCA keeps every
amount; the fixture amounts are inputs only and the assertions read Odoo's
own journal items back.
"""
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.tests import tagged


@tagged('post_install', '-at_install')
class TestLineNatures(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls, chart_template_ref=None):
        super().setUpClass(chart_template_ref=chart_template_ref)
        cls.company = cls.company_data['company']
        cls.bank = cls.company_data['default_journal_bank']
        cls.savings = cls.env['account.journal'].create({
            'name': 'Savings', 'type': 'bank', 'code': 'SAV', 'company_id': cls.company.id})
        cls.expense = cls.company_data['default_account_expense']
        cls.income = cls.company_data['default_account_revenue']
        cls.liability = cls.env['account.account'].create({
            'name': 'Social security payable', 'code': '461999',
            'account_type': 'liability_current', 'reconcile': True,
            'company_id': cls.company.id})
        cls.other_liability = cls.liability.copy({'name': 'Wage tax payable', 'code': '461998'})
        cls.key = 0

    def statement_line(self, label, amount, journal=None, **values):
        type(self).key += 1
        return self.env['account.bank.statement.line'].with_context(eisledger_defer_rules=True).create({
            'journal_id': (journal or self.bank).id, 'date': '2026-03-14', 'payment_ref': label,
            'amount': amount, 'eisledger_import_key': f'test-natures:p1:l{self.key}', **values})

    def liability_item(self, amount, account=None):
        account = account or self.liability
        move = self.env['account.move'].create({
            'move_type': 'entry', 'date': '2026-02-28', 'ref': 'CCSS 02/2026',
            'journal_id': self.company_data['default_journal_misc'].id,
            'line_ids': [
                (0, 0, {'name': 'Social charges', 'account_id': self.expense.id, 'debit': amount}),
                (0, 0, {'name': 'Social charges due', 'account_id': account.id, 'credit': amount}),
            ]})
        move.action_post()
        return move.line_ids.filtered(lambda l: l.account_id == account)

    def counterpart(self, line):
        liquidity, suspense, other = line._seek_for_lines()
        self.assertFalse(suspense)
        return liquidity, other

    # --- fee / interest -----------------------------------------------------

    def test_fee_line_booked_to_expense_account(self):
        line = self.statement_line('FRAIS DE TENUE DE COMPTE', -12.5)
        result = line.eisledger_book_counterpart(self.expense.id)
        line.invalidate_recordset()
        self.assertEqual(result, {'status': 'booked_counterpart', 'is_reconciled': True,
                                  'account_id': self.expense.id, 'move_id': line.move_id.id})
        self.assertTrue(line.is_reconciled)
        liquidity, other = self.counterpart(line)
        self.assertEqual(len(other), 1)
        self.assertEqual(other.account_id, self.expense)
        self.assertEqual(other.name, 'FRAIS DE TENUE DE COMPTE')
        # The counterpart mirrors Odoo's own liquidity item.
        self.assertEqual(other.debit, liquidity.credit)
        self.assertEqual(other.credit, liquidity.debit)
        self.assertEqual(line.move_id.state, 'posted')
        again = line.eisledger_book_counterpart(self.expense.id)
        self.assertEqual(again, {'status': 'already_reconciled', 'is_reconciled': True})

    def test_interest_line_booked_to_income_account_with_label(self):
        line = self.statement_line('INTERETS CREDITEURS', 3.1)
        result = line.eisledger_book_counterpart(self.income.id, label='Bank interest Q1')
        line.invalidate_recordset()
        self.assertEqual(result['status'], 'booked_counterpart')
        self.assertTrue(line.is_reconciled)
        liquidity, other = self.counterpart(line)
        self.assertEqual(other.account_id, self.income)
        self.assertEqual(other.name, 'Bank interest Q1')
        self.assertEqual(other.credit, liquidity.debit)

    def test_income_account_refused_for_money_out(self):
        line = self.statement_line('FRAIS', -5)
        for account_id in (self.income.id, self.liability.id, 0,
                           self.company_data_2['default_account_expense'].id):
            result = line.eisledger_book_counterpart(account_id)
            self.assertEqual(result, {'status': 'unresolved',
                                      'reason': 'counterpart_account_incompatible'})
        line.invalidate_recordset()
        self.assertFalse(line.is_reconciled)

    def test_expense_account_refused_for_money_in(self):
        line = self.statement_line('INTERETS', 5)
        result = line.eisledger_book_counterpart(self.expense.id)
        self.assertEqual(result['reason'], 'counterpart_account_incompatible')
        self.assertFalse(line.is_reconciled)

    # --- liability settlement -------------------------------------------------

    def test_liability_item_reconciled_via_account_ids(self):
        item = self.liability_item(840)
        line = self.statement_line('CCSS COTISATIONS 02/2026', -840)
        result = line.eisledger_reconcile_selected(item.ids, account_ids=[self.liability.id])
        line.invalidate_recordset()
        item.invalidate_recordset()
        self.assertEqual(result['status'], 'reconciled_native')
        self.assertTrue(result['is_reconciled'])
        self.assertEqual(result['item_ids'], item.ids)
        self.assertFalse(result['partial'])
        self.assertTrue(line.is_reconciled)
        self.assertTrue(item.reconciled)
        _liquidity, other = self.counterpart(line)
        self.assertEqual(other.account_id, self.liability)

    def test_liability_item_refused_when_account_not_listed(self):
        item = self.liability_item(840)
        line = self.statement_line('CCSS COTISATIONS 02/2026', -840)
        for account_ids in ([self.other_liability.id], []):
            result = line.eisledger_reconcile_selected(item.ids, account_ids=account_ids)
            self.assertEqual(result['status'], 'unresolved')
            self.assertEqual(result['reason'], 'selected_item_no_longer_eligible')
        # Without account_ids the default receivable/payable rule still refuses it.
        result = line.eisledger_reconcile_selected(item.ids)
        self.assertEqual(result['reason'], 'selected_item_no_longer_eligible')
        line.invalidate_recordset()
        self.assertFalse(line.is_reconciled)
        self.assertFalse(item.reconciled)

    def test_non_reconcilable_liability_account_refused(self):
        self.other_liability.reconcile = False
        item = self.liability_item(100, account=self.other_liability)
        line = self.statement_line('IMPOT', -100)
        result = line.eisledger_reconcile_selected(item.ids, account_ids=[self.other_liability.id])
        self.assertEqual(result['reason'], 'selected_item_no_longer_eligible')
        self.assertFalse(line.is_reconciled)

    def test_two_items_refused_in_account_ids_mode(self):
        items = self.liability_item(400) | self.liability_item(440)
        line = self.statement_line('CCSS', -840)
        result = line.eisledger_reconcile_selected(items.ids, account_ids=[self.liability.id])
        self.assertEqual(result, {'status': 'unresolved', 'reason': 'invalid_selected_items'})
        self.assertFalse(line.is_reconciled)

    def test_settlement_fee_refused_in_account_ids_mode(self):
        item = self.liability_item(840)
        line = self.statement_line('CCSS', -845)
        result = line.eisledger_reconcile_selected(
            item.ids, settlement_fee={'full_settlement': True}, account_ids=[self.liability.id])
        self.assertEqual(result, {'status': 'unresolved', 'reason': 'fee_settlement_scope_unsupported'})
        self.assertFalse(line.is_reconciled)

    # --- own transfers ----------------------------------------------------------

    def test_transfer_between_bank_journals_reconciled(self):
        out = self.statement_line('VIREMENT VERS EPARGNE', -2000)
        into = self.statement_line('VIREMENT DU COMPTE COURANT', 2000, journal=self.savings)
        result = out.eisledger_reconcile_transfer(into.id)
        (out | into).invalidate_recordset()
        self.assertEqual(result, {'status': 'reconciled_transfer', 'is_reconciled': True,
                                  'other_line_id': into.id})
        self.assertTrue(out.is_reconciled)
        self.assertTrue(into.is_reconciled)
        transfer = self.company.transfer_account_id
        items = (out.move_id | into.move_id).line_ids.filtered(lambda l: l.account_id == transfer)
        self.assertEqual(len(items), 2)
        self.assertTrue(all(items.mapped('reconciled')))
        self.assertEqual(items[0].full_reconcile_id, items[1].full_reconcile_id)
        again = out.eisledger_reconcile_transfer(into.id)
        self.assertEqual(again, {'status': 'unresolved', 'reason': 'transfer_line_no_longer_open'})

    def test_transfer_with_different_amounts_left_unresolved(self):
        out = self.statement_line('VIREMENT VERS EPARGNE', -2000)
        into = self.statement_line('VIREMENT DU COMPTE COURANT', 1990, journal=self.savings)
        result = out.eisledger_reconcile_transfer(into.id)
        (out | into).invalidate_recordset()
        self.assertEqual(result, {'status': 'unresolved', 'reason': 'transfer_amounts_differ'})
        for line in (out, into):
            self.assertFalse(line.is_reconciled)
            _liquidity, suspense, other = line._seek_for_lines()
            self.assertEqual(len(suspense), 1)
            self.assertFalse(other)

    def test_transfer_incompatible_lines_refused(self):
        out = self.statement_line('VIREMENT', -100)
        same_journal = self.statement_line('VIREMENT', 100)
        same_direction = self.statement_line('VIREMENT', -100, journal=self.savings)
        for other in (same_journal, same_direction, out):
            result = out.eisledger_reconcile_transfer(other.id)
            self.assertEqual(result, {'status': 'unresolved', 'reason': 'transfer_lines_incompatible'})
        self.assertFalse(out.is_reconciled)

    def test_transfer_account_missing(self):
        out = self.statement_line('VIREMENT', -100)
        into = self.statement_line('VIREMENT', 100, journal=self.savings)
        self.company.transfer_account_id = False
        result = out.eisledger_reconcile_transfer(into.id)
        self.assertEqual(result, {'status': 'unresolved', 'reason': 'transfer_account_missing'})
        self.assertFalse(out.is_reconciled)
