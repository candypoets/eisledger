from copy import deepcopy

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestJournalRetry(TransactionCase):
    def test_rollback_does_not_contaminate_reused_rpc_values(self):
        # Odoo's transaction retry invokes the original RPC with the same
        # Python arguments. Native account IDs from a rolled-back attempt must
        # never escape into those arguments.
        values = [{'name': 'Retry bank', 'code': 'RTBNK', 'type': 'bank',
                   'company_id': self.env.company.id}]
        original = deepcopy(values)
        class RollbackAttempt(Exception):
            pass
        with self.assertRaises(RollbackAttempt), self.env.cr.savepoint():
            journal = self.env['account.journal'].create(values)
            self.env.flush_all()
            rolled_back_account = journal.default_account_id.id
            raise RollbackAttempt()
        self.assertEqual(values, original)
        self.assertFalse(self.env['account.account'].browse(rolled_back_account).exists())
        recovered = self.env['account.journal'].create(values)
        self.env.flush_all()
        self.assertTrue(recovered.default_account_id.exists())
        self.assertNotEqual(recovered.default_account_id.id, rolled_back_account)
        self.assertEqual(values, original)
        self.assertEqual(self.env['account.journal'].search_count([
            ('company_id', '=', self.env.company.id), ('code', '=', 'RTBNK')]), 1)
