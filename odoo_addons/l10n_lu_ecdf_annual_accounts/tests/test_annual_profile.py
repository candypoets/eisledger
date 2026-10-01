from decimal import Decimal

from odoo.tests.common import TransactionCase

from odoo.addons.l10n_lu_ecdf_annual_accounts.services.annual_profile import prepare_annual_profile


class TestAnnualProfile(TransactionCase):
    def setUp(self):
        super().setUp()
        self.env['ir.config_parameter'].sudo().set_param('l10n_lu_ecdf.allocator_mode', 'local_test')

    def _profile(self):
        accounts = [
            {"code": "101000", "name": "Capital", "account_type": "equity", "current": "-1.00"},
            {"code": "141200", "name": "Retained", "account_type": "equity", "current": "-47448.44"},
            {"code": "212130", "name": "Software", "account_type": "asset_fixed", "current": "25000.00"},
            {"code": "224300", "name": "Equipment", "account_type": "asset_fixed", "current": "25066.07"},
            {"code": "421880", "name": "Receivable", "account_type": "asset_current", "current": "61426.40"},
            {"code": "513004", "name": "Bank", "account_type": "asset_cash", "current": "900.04"},
            {"code": "441110", "name": "Creditors", "account_type": "liability_current", "current": "-34949.80"},
            {"code": "603600", "name": "Purchases", "account_type": "expense", "current": "105.85"},
            {"code": "606100", "name": "Purchases", "account_type": "expense", "current": "1920.86"},
            {"code": "613420", "name": "Services", "account_type": "expense", "current": "9759.91"},
            {"code": "633300", "name": "Depreciation", "account_type": "expense", "current": "13117.21"},
            {"code": "646200", "name": "Other operating", "account_type": "expense", "current": "199.87"},
            {"code": "672100", "name": "Tax", "account_type": "expense", "current": "901.13"},
            {"code": "749200", "name": "Operating income", "account_type": "income", "current": "-55000.00"},
            {"code": "755210", "name": "Interest", "account_type": "income", "current": "-998.10"},
        ]
        return prepare_annual_profile(accounts)

    def test_2024_balance_controls(self):
        profile = self._profile()
        balance = {line["field_id"]: line["current"] for line in profile["balance"]}
        self.assertEqual(balance["201"], Decimal("112392.51"))
        self.assertEqual(balance["405"], Decimal("112392.51"))

    def test_2024_result(self):
        profile = self._profile()
        pnl = {line["field_id"]: line["current"] for line in profile["pnl"]}
        self.assertEqual(pnl["651"], Decimal("43213.38"))
        self.assertEqual(pnl["669"], Decimal("29993.27"))

    def test_profile_is_locally_balanced(self):
        self.assertEqual(self._profile()["errors"], [])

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
