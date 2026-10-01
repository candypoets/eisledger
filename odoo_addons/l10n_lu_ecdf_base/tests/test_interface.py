from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestEcdfInterfaceDefault(TransactionCase):
    def test_fresh_company_and_existing_blank_override(self):
        company = self.env['res.company'].create({'name': 'Synthetic interface default'})
        self.assertEqual(company.l10n_lu_ecdf_interface, 'ZILFMC')
        self.assertEqual(company.l10n_lu_ecdf_file_prefix, '000000')
        existing = self.env.company
        previous = (existing.l10n_lu_ecdf_file_prefix, existing.l10n_lu_ecdf_matricule)
        for value, expected in [(False, 'ZILFMC'), ('  ', 'ZILFMC'), ('CUSTOM1', 'CUSTOM1')]:
            existing.l10n_lu_ecdf_interface = value
            self.assertEqual(existing._lu_ecdf_interface(), expected)
            self.assertEqual((existing.l10n_lu_ecdf_file_prefix, existing.l10n_lu_ecdf_matricule), previous)

    def test_reference_allocation_and_test_only_version(self):
        import json
        company = self.env.company
        company.l10n_lu_ecdf_file_prefix = False
        self.env['ir.config_parameter'].sudo().set_param('l10n_lu_ecdf.allocator_mode', 'local_test')
        refs = [company._lu_next_ecdf_file_reference(str(i)) for i in range(105)]
        self.assertEqual(len(set(refs)), 105)
        self.assertTrue(all(ref.startswith('000000X') for ref in refs))
        xml = '<eCDFDeclarations><FileReference>%s</FileReference><Interface>ZILFMC</Interface></eCDFDeclarations>' % refs[0]
        version_id = self.env['ecdf.filing.version'].prepare_version(
            'Synthetic configuration test', 'res.company', company.id, {'forms': {}}, xml,
            {'submission_ready': True, 'authority_acceptance': True})
        report = json.loads(self.env['ecdf.filing.version'].browse(version_id).validation_report)
        self.assertFalse(report['submission_ready'])
        self.assertFalse(report['authority_acceptance'])
        self.assertTrue(report['integration_configuration']['test_only'])
        company.l10n_lu_ecdf_file_prefix = 'CUSTOM'
        self.assertTrue(company._lu_next_ecdf_file_reference('override').startswith('CUSTOMX'))

    def test_shared_failure_never_uses_local_allocator(self):
        from unittest.mock import patch
        from odoo.exceptions import UserError
        from odoo.addons.l10n_lu_ecdf_base.services.reference_client import ReferenceAllocationError
        parameters = self.env['ir.config_parameter'].sudo()
        parameters.set_param('l10n_lu_ecdf.allocator_mode', 'shared')
        with patch('odoo.addons.l10n_lu_ecdf_base.models.res_company.allocate_reference',
                   side_effect=ReferenceAllocationError('Allocator unavailable')), patch(
                   'odoo.addons.l10n_lu_ecdf_base.models.res_company.next_file_reference') as local:
            with self.assertRaises(UserError):
                self.env.company._lu_next_ecdf_file_reference('a' * 64)
            local.assert_not_called()

    def test_shared_key_is_stable_and_payload_changes_are_distinct(self):
        company = self.env.company
        one = company._lu_reference_key('lu.vat.declaration', 1, {'fields': {'103': '0'}})
        self.assertEqual(one, company._lu_reference_key('lu.vat.declaration', 1, {'fields': {'103': '0'}}))
        self.assertNotEqual(one, company._lu_reference_key('lu.vat.declaration', 1, {'fields': {'103': '1'}}))
