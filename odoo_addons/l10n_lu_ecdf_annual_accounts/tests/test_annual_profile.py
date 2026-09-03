from decimal import Decimal

from odoo.tests.common import TransactionCase

from odoo.addons.l10n_lu_ecdf_annual_accounts.services.annual_profile import prepare_annual_profile


class TestAnnualProfile(TransactionCase):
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
