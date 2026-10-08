from psycopg2 import IntegrityError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestImportIdentity(TransactionCase):
    def test_native_import_identity_is_unique_per_journal(self):
        journals = self.env['account.journal'].create([
            {'name': 'Import identity A', 'code': 'ITA', 'type': 'bank', 'company_id': self.env.company.id},
            {'name': 'Import identity B', 'code': 'ITB', 'type': 'bank', 'company_id': self.env.company.id},
        ])
        lines = self.env['account.bank.statement.line'].with_context(eisledger_defer_rules=True)
        values = {'journal_id': journals[0].id, 'date': '2025-01-03', 'payment_ref': 'Synthetic recovery test', 'amount': 10, 'eisledger_import_key': 'same-source-movement'}
        original = lines.create(values)
        self.env.flush_all()
        self.assertEqual(original.eisledger_import_journal_id, journals[0])
        with self.assertRaises(IntegrityError), self.env.cr.savepoint():
            lines.create(values)
            self.env.flush_all()
        other = lines.create({**values, 'journal_id': journals[1].id})
        self.assertNotEqual(original.id, other.id)
        unkeyed = lines.create([{**values, 'eisledger_import_key': False}, {**values, 'eisledger_import_key': False}])
        self.assertEqual(len(unkeyed), 2)
        self.env.cr.execute("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conrelid='account_bank_statement_line'::regclass AND conname='account_bank_statement_line_eisledger_bank_import_unique'")
        self.assertEqual(self.env.cr.fetchone()[0], 'UNIQUE (eisledger_import_journal_id, eisledger_import_key)')
