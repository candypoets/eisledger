"""Native isolated ORM regression: current ledger plus retained comparatives."""
import base64
import hashlib
import json
from unittest.mock import patch

from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from odoo.exceptions import UserError


@tagged('post_install', '-at_install')
class TestTakeoverComparatives(TransactionCase):
    def setUp(self):
        super().setUp()
        self.env['ir.config_parameter'].sudo().set_param('l10n_lu_ecdf.allocator_mode', 'local_test')
        self.env.company.l10n_lu_ecdf_matricule = '20250000000'
        self.record = self.env['lu.annual.accounts'].create({
            'period_start': '2025-01-01', 'period_end': '2025-12-31',
            'source_mode': 'ledger_comparative', 'small_entity_confirmed': True,
            'average_staff_confirmed': True,
            'xml_source_evidence_json': json.dumps([{'reference': 'synthetic management balances', 'sha256': 'a' * 64}]),
        })
        self.raw = b'account_code,account_name,debit_balance_eur,credit_balance_eur\n5131,Bank,50,0\n101,Capital,0,50\n'
        self.record.write({'previous_snapshot_csv': base64.b64encode(self.raw),
                           'previous_snapshot_filename': 'comparative-2024.csv',
                           'pcn_account_mapping_json': json.dumps({'513001': '5131'})})
        self.current = [{'code': '513001', 'name': 'Bank', 'current': '100', 'previous': '900'},
                        {'code': '101', 'name': 'Capital', 'current': '-100', 'previous': '-900'}]

    def test_comparative_replaces_only_presentation_and_is_hashed(self):
        count = self.env['account.move'].search_count([])
        with patch.object(type(self.record), '_ledger_profile_inputs', return_value=self.current):
            self.record.action_prepare_xml_package()
        snap = json.loads(self.record.filing_version_id.snapshot_json)
        self.assertEqual(snap['forms']['CA_BILANABR']['201'], '100.00')
        self.assertEqual(snap['forms']['CA_BILANABR']['202'], '50.00')
        self.assertEqual(snap['previous_source_sha256'], hashlib.sha256(self.raw).hexdigest())
        self.assertEqual(snap['source_mode'], 'ledger_comparative')
        self.assertEqual(snap['previous_period_end'], '2024-12-31')
        self.assertFalse(snap['current_source_sha256'])
        self.assertEqual(self.env['account.move'].search_count([]), count)
        self.assertEqual(self.current[0]['previous'], '900')  # no mutation of caller data
        version = self.record.filing_version_id
        original = version.snapshot_json
        self.record.previous_snapshot_csv = base64.b64encode(self.raw.replace(b'50', b'60'))
        self.assertFalse(self.record.filing_version_id)
        self.assertEqual(version.snapshot_json, original)

    def test_missing_and_empty_comparative_refused(self):
        for raw in (False, base64.b64encode(self.raw.split(b'\n')[0] + b'\n')):
            self.record.previous_snapshot_csv = raw
            with self.assertRaisesRegex(UserError, 'required|complete evidenced'):
                self.record._profile_inputs()

    def test_inspection_reports_all_mappings_without_generation(self):
        self.record.write({'pcn_account_mapping_json': '{}', 'small_entity_confirmed': False,
                           'average_staff_confirmed': False})
        current = self.current + [{'code': '703001', 'name': 'Services', 'current': '-1', 'previous': '0'}]
        with patch.object(type(self.record), '_ledger_profile_inputs', return_value=current):
            report = self.record.inspect_preparation()
        self.assertEqual({x['source_code'] for x in report['unmapped_accounts']}, {'513001', '703001'})
        self.assertEqual({x['input'] for x in report['blockers']}, {'small_entity_confirmed', 'average_staff_confirmed'})
        self.assertFalse(self.record.filing_version_id)
        self.assertFalse(report['artifact_generation_attempted'])
