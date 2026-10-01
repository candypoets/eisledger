import json
from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from odoo.exceptions import UserError


@tagged('post_install', '-at_install')
class TestAnnualDepositStatus(TransactionCase):
    def test_evidenced_status_and_retry_no_unknown_default(self):
        record = self.env['lu.annual.vat.declaration'].create({
            'name':'Synthetic status', 'year':2025, 'filing_regime':'annual_only'})
        self.assertEqual(json.loads(record.choice_fields_json), {})
        with self.assertRaises(UserError):
            record.action_set_rcs_deposit_status(None, 'synthetic', 'a'*64)
        with self.assertRaises(UserError):
            record.action_set_rcs_deposit_status(False, '', 'a'*64)
        result = record.action_set_rcs_deposit_status(False, 'synthetic fixture: no previous 2025 filing', 'a'*64)
        self.assertEqual(result['choices'], {'998':0, '999':1})
        evidence = record.source_evidence_json
        record.action_set_rcs_deposit_status(False, 'synthetic fixture: no previous 2025 filing', 'a'*64)
        self.assertEqual(record.source_evidence_json, evidence)
        record.action_set_rcs_deposit_status(True, 'later supplied RCS deposit receipt', 'b'*64)
        self.assertEqual(json.loads(record.choice_fields_json), {'998':1, '999':0})
        self.assertEqual(len(json.loads(record.source_evidence_json)), 2)
