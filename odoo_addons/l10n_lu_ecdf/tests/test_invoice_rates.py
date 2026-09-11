from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from .invoice_rate_fixture import ordinary_invoice_case


@tagged('post_install', '-at_install')
class TestOrdinaryInvoiceRates(TransactionCase):
    def test_2023_domestic_16_percent_invoice_credit_bill(self):
        ordinary_invoice_case(self.env, 2023)

    def test_2024_domestic_17_percent_control(self):
        ordinary_invoice_case(self.env, 2024)
