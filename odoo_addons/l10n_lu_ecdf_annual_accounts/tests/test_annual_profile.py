from odoo.tests.common import TransactionCase



class TestAnnualProfile(TransactionCase):
    def setUp(self):
        super().setUp()
        self.env['ir.config_parameter'].sudo().set_param('l10n_lu_ecdf.allocator_mode', 'local_test')

    def test_xml_package_uses_immutable_official_mapping_snapshot(self):
        import json
        from unittest.mock import patch
        self.env.company.write({'l10n_lu_ecdf_matricule':'20210000000','l10n_lu_ecdf_file_prefix':'ABCDEF','l10n_lu_ecdf_interface':'ABCDEF'})
        record=self.env['lu.annual.accounts'].create({'period_start':'2024-01-01','period_end':'2024-12-31','small_entity_confirmed':True,'average_staff':0,'average_staff_confirmed':True,'xml_source_evidence_json':json.dumps([{'reference':'synthetic','sha256':'a'*64}])})
        accounts=[{'code':'101','current':'-100','previous':'-50'},{'code':'5131','current':'100','previous':'50'}]
        with patch.object(type(record),'_profile_inputs',return_value=(accounts,False,False)):
            version=record.action_prepare_xml_package()
        self.assertEqual(version,record.filing_version_id.id)
        self.assertIn('MappingTable',record.filing_version_id.xml_content)
        self.assertIn('CA_COMPPABR',record.filing_version_id.xml_content)
        html,_=self.env.ref('l10n_lu_ecdf_base.action_report_filing_version')._render_qweb_html('l10n_lu_ecdf_base.filing_version_review',[version])
        self.assertIn(record.filing_version_id.snapshot_sha256.encode(),html)
        self.assertIn(b'100.00',html)
        record.average_staff=1
        self.assertFalse(record.filing_version_id)

    def test_provisional_calculation_does_not_allocate_filing_reference(self):
        import json
        from unittest.mock import patch
        record = self.env['lu.annual.accounts'].create({'period_start': '2026-01-01', 'period_end': '2026-12-31'})
        accounts = [{'code': '101', 'current': '-100', 'previous': '-50'},
                    {'code': '5131', 'current': '100', 'previous': '50'}]
        with patch.object(type(record), '_profile_inputs', return_value=(accounts, False, False)), \
                patch.object(type(record.company_id), '_lu_reference_for', side_effect=AssertionError('Draft must not allocate a filing reference')):
            record.action_compute()
        self.assertFalse(record.filing_version_id)
        snapshot = json.loads(record.working_snapshot_json)
        self.assertEqual(snapshot['forms']['CA_BILANABR']['201'], '100.00')
        self.assertEqual(snapshot['forms']['CA_BILANABR']['202'], '50.00')
        self.assertNotIn('2939', snapshot['forms']['CA_PLANCOMPTA'])
        self.assertTrue(record.working_draft_values()['rows'])
        self.assertIn('average_staff_unconfirmed', [issue['kind'] for issue in snapshot['issues']])
        record.write({'period_end': '2026-11-30'})
        self.assertFalse(record.working_snapshot_json)
