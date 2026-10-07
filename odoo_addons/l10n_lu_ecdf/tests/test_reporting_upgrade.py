"""Actual ORM lifecycle for manual inputs and retired mapping data."""
import importlib.util
import json
from pathlib import Path
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestReportingUpgrade(TransactionCase):
    def declaration(self):
        return self.env['lu.annual.vat.declaration'].create({
            'name': 'Synthetic evidenced manual declaration', 'year': 2025,
            'source_mode': 'manual', 'filing_regime': 'annual_only',
            'field_values_json': '{"002":"0"}',
            'source_evidence_json': json.dumps([{'reference': 'synthetic source input', 'sha256': 'a' * 64}]),
        })

    def test_manual_refresh_preserves_inputs_and_native_provenance(self):
        record = self.declaration()
        original = record.field_values_json
        self.assertTrue(record.action_compute())
        self.assertEqual(record.field_values_json, original)
        draft = record.working_draft_values()
        self.assertEqual(draft['input_provenance']['base']['kind'], 'evidenced_external_input')
        self.assertFalse(draft['input_provenance']['base']['literal_copy_proven'])
        self.assertEqual(draft['input_provenance']['calculation_owner'], 'Odoo')
        record.source_evidence_json = '[]'
        with self.assertRaisesRegex(ValueError, 'source references'):
            record.action_compute()

    def test_retired_mapping_is_archived_without_becoming_account_configuration(self):
        record = self.declaration()
        mapping = '{"accounts":{"12":{"fields":["004"],"reason":"historical only"}}}'
        path = Path(__file__).parents[1] / 'migrations/17.0.10.0.8/pre-migration.py'
        spec = importlib.util.spec_from_file_location('annual_mapping_migration', path)
        migration = importlib.util.module_from_spec(spec); spec.loader.exec_module(migration)
        self.env.flush_all()
        self.cr.execute("ALTER TABLE lu_annual_vat_declaration ADD COLUMN IF NOT EXISTS annual_mapping_json text DEFAULT '{}' NOT NULL")
        self.cr.execute('UPDATE lu_annual_vat_declaration SET annual_mapping_json=%s WHERE id=%s', (mapping, record.id))
        before = self.env['account.account'].search([]).read(['lu_annual_vat_fields', 'lu_annual_vat_override_set'])
        migration.migrate(self.cr, '17.0.10.0.7')
        self.env.invalidate_all()
        self.assertEqual(record.legacy_annual_mapping_json, mapping)
        self.assertNotIn('annual_mapping_json', record._fields)
        self.assertEqual(before, self.env['account.account'].search([]).read(['lu_annual_vat_fields', 'lu_annual_vat_override_set']))
