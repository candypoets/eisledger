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

    def test_completion_uses_same_report_scoped_comparative_mapping_without_ledger_activity(self):
        workbench = self.env['eisledger.accounting.workbench']
        with patch.object(type(self.record), '_ledger_profile_inputs', return_value=self.current):
            result = workbench.completion_check()
        issues = [row for row in result['issues'] if row['capability'] == 'year_end']
        self.assertFalse(issues)
        self.record.pcn_account_mapping_json = '{}'
        with patch.object(type(self.record), '_ledger_profile_inputs', return_value=self.current):
            result = workbench.completion_check()
        gap = next(row for row in result['issues'] if row.get('source_code') == '513001')
        self.assertEqual(gap['model'], 'lu.annual.accounts')
        self.assertEqual(gap['ids'], self.record.ids)
        self.assertEqual(gap['field'], 'pcn_account_mapping_json')
        self.assertFalse(self.record.filing_version_id)

    def test_native_renderer_recovery_preserves_snapshot_and_never_recalculates(self):
        workbench = self.env['eisledger.accounting.workbench']
        with patch.object(type(self.record), '_ledger_profile_inputs', return_value=self.current):
            self.record.action_compute()
        tracker = self.env['eisledger.accounting.draft'].create({
            'company_id': self.env.company.id, 'key': 'synthetic-render-recovery',
            'report_model': self.record._name, 'report_id': self.record.id})
        outcome = {'kind': 'year_end', 'model': self.record._name, 'record_id': self.record.id,
            'checkpoint_id': tracker.id, 'scope': {'period_start': '2025-01-01', 'period_end': '2025-12-31'},
            'blockers': [], 'working_calculation_succeeded': True}
        with patch.object(type(self.env['ir.actions.report']), '_render_qweb_pdf', side_effect=ValueError('Transient renderer')):
            workbench._retain_working_draft(outcome)
        original = dict(outcome['working_draft'])
        self.assertIn('render_blocker', original)
        with patch.object(type(self.record), 'action_compute', side_effect=AssertionError('No calculation replay')):
            recovered, = workbench.with_context(force_report_rendering=True).retry_working_pdf([tracker.id])
        draft = recovered['working_draft']
        self.assertNotIn('render_blocker', draft)
        self.assertEqual(draft['snapshot_attachment_id'], original['snapshot_attachment_id'])
        self.assertEqual(draft['snapshot_sha256'], original['snapshot_sha256'])
        self.assertTrue(draft['pdf_attachment_id'])
        same, = workbench.retry_working_pdf([tracker.id])
        self.assertEqual(same['working_draft'], draft)
