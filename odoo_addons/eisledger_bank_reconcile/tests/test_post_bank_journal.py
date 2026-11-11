from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestPostBankJournal(TransactionCase):
    """The post story creates a bank journal when a statement's account has none
    (src/eisledger/pipeline/stories/post.py _create_journal). It sends only a name,
    the type and the number the bank prints; Odoo must supply the rest."""

    def _create(self, values):
        return self.env['account.journal'].create(values)

    def test_number_that_is_not_an_iban(self):
        journal = self._create({'name': 'Bank SIM-EUR', 'type': 'bank', 'bank_acc_number': 'SIM-EUR'})
        self.env.flush_all()
        self.assertTrue(journal.code)
        self.assertEqual(journal.company_id, self.env.company)
        # Odoo opens the journal's own ledger account, under the chart's bank accounts.
        account = journal.default_account_id
        self.assertTrue(account.exists())
        self.assertEqual(account.account_type, 'asset_cash')
        self.assertTrue(account.code.startswith(self.env.company.bank_account_code_prefix))
        # The printed number is found again the way post looks it up.
        self.assertEqual(journal.bank_account_id.sanitized_acc_number, 'SIMEUR')
        found = self.env['account.journal'].search([
            ('type', '=', 'bank'), ('bank_account_id.sanitized_acc_number', '=', 'SIMEUR')])
        self.assertEqual(found, journal)

    def test_without_a_number(self):
        journal = self._create({'name': 'Bank', 'type': 'bank'})
        self.env.flush_all()
        self.assertTrue(journal.code)
        self.assertTrue(journal.default_account_id.exists())
        self.assertFalse(journal.bank_account_id)

    def test_statement_imports_into_the_new_journal(self):
        journal = self._create({'name': 'Bank SIM-EUR', 'type': 'bank', 'bank_acc_number': 'SIM-EUR'})
        statement = self.env['account.bank.statement'].with_context(eisledger_defer_rules=True).create({
            'name': 'bank.pdf p.1', 'balance_start': '10.00', 'balance_end_real': '3.00',
            'line_ids': [(0, 0, {'journal_id': journal.id, 'date': '2026-03-02', 'payment_ref': 'Card',
                                 'amount': '-7.00', 'eisledger_import_key': 'ab' * 32 + ':p1:l1'})]})
        self.assertEqual(statement.line_ids.journal_id, journal)
        self.assertFalse(statement.line_ids.is_reconciled)
