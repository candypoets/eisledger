"""ORM exporter contract, with the external reference-only boundary stubbed.

The real SQLite/HTTP allocator is exercised separately by host integration tests.
No network, client database or accounting job is involved in this suite.
"""
import json
from unittest.mock import patch

from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from odoo.exceptions import UserError
from odoo.addons.l10n_lu_ecdf_base.services.reference_client import ReferenceAllocationError


@tagged('post_install', '-at_install')
class TestSharedReferenceExporters(TransactionCase):
    def test_all_exporters_use_shared_reservations_and_retry_identity(self):
        if 'lu.annual.vat.declaration' not in self.env:
            self.skipTest('Combined exporter check requires the TVA addon installed')
        company = self.env.company
        company.write({'country_id': self.env.ref('base.lu').id,
                       'currency_id': self.env.ref('base.EUR').id,
                       'l10n_lu_ecdf_matricule': '20210000000',
                       'l10n_lu_ecdf_file_prefix': False, 'l10n_lu_ecdf_interface': False})
        params = self.env['ir.config_parameter'].sudo()
        params.set_param('l10n_lu_ecdf.allocator_mode', 'shared')
        params.set_param('l10n_lu_ecdf.allocator_url', 'http://synthetic-allocator')
        params.set_param('l10n_lu_ecdf.allocator_token', 'synthetic-token-not-a-secret')
        reservations = {}

        def reserve(url, token, prefix, request_key):
            self.assertEqual(url, 'http://synthetic-allocator')
            self.assertEqual(prefix, '000000')
            self.assertRegex(request_key, r'^[a-f0-9]{64}$')
            if request_key not in reservations:
                reservations[request_key] = '000000X20260915T120000%02d' % (len(reservations) + 1)
            return reservations[request_key]

        boundary = 'odoo.addons.l10n_lu_ecdf_base.models.res_company.allocate_reference'
        with patch(boundary, side_effect=reserve):
            for frequency, end in [('monthly', '2024-01-31'), ('quarterly', '2024-03-31')]:
                record = self.env['lu.vat.declaration'].create({
                    'filing_frequency': frequency, 'period_start': '2024-01-01', 'period_end': end})
                record.action_generate_xml()
                first, reference = record.filing_version_id, record.file_reference
                record.action_generate_xml()
                self.assertEqual(record.file_reference, reference)
                self.assertEqual(record.filing_version_id, first)
                self.assertIn('<FileReference>' + reference + '</FileReference>', first.xml_content)
                record.language = 'EN'
                record.action_generate_xml()
                self.assertNotEqual(record.file_reference, reference)
                self.assertIn(reference, first.xml_content)
            annual = self.env['lu.annual.vat.declaration'].create({
                'name': 'SYNTHETIC shared annual', 'year': 2024, 'filing_regime': 'annual_only',
                'choice_fields_json': '{"999":1}',
                'source_evidence_json': json.dumps([{'reference': 'synthetic', 'sha256': 'a' * 64}])})
            annual.action_prepare()
            self.assertTrue(annual.version_id)
            first, reference = annual.version_id, annual.file_reference
            annual.action_prepare()
            self.assertEqual(annual.version_id, first)
            self.assertEqual(annual.file_reference, reference)
            self.assertIn(reference, first.xml_content)
            accounts = self.env['lu.annual.accounts'].create({
                'period_start': '2024-01-01', 'period_end': '2024-12-31',
                'small_entity_confirmed': True, 'average_staff': 0, 'average_staff_confirmed': True,
                'xml_source_evidence_json': json.dumps([{'reference': 'synthetic', 'sha256': 'a' * 64}])})
            rows = [{'code': '101', 'current': '-100', 'previous': '-50'},
                    {'code': '5131', 'current': '100', 'previous': '50'}]
            with patch.object(type(accounts), '_profile_inputs', return_value=(rows, False, False)):
                accounts.action_prepare_xml_package()
                first, reference = accounts.filing_version_id, accounts.xml_file_reference
                accounts.action_prepare_xml_package()
            self.assertEqual(accounts.filing_version_id, first)
            self.assertEqual(accounts.xml_file_reference, reference)
            self.assertIn(reference, first.xml_content)
            self.assertEqual(len(reservations), 6)
        report = json.loads(first.validation_report)
        self.assertTrue(report['integration_configuration']['test_only'])
        self.assertFalse(report['submission_ready'])
        self.assertFalse(report['integration_configuration']['ctie_activation_verified'])
        params.set_param('l10n_lu_ecdf.allocator_mode', 'shared')
        failed = self.env['lu.vat.declaration'].create({
            'filing_frequency': 'monthly', 'period_start': '2024-02-01', 'period_end': '2024-02-29'})
        with patch(boundary, side_effect=ReferenceAllocationError('Shared allocator unavailable')):
            with self.assertRaises(UserError):
                failed.action_generate_xml()
        self.assertFalse(failed.file_reference)
        self.assertFalse(failed.filing_version_id)
