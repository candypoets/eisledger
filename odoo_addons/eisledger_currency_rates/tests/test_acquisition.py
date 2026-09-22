from io import BytesIO
from unittest.mock import patch
from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from ..evidence import ECB_URL


@tagged('post_install', '-at_install')
class TestCurrencyAcquisition(TransactionCase):
    def test_download_precedes_company_lock_and_committed_receipt_is_reused(self):
        service = self.env['eisledger.currency.rates']
        requested = [{'currency': 'USD', 'date_from': '2025-01-03'}]
        raw = b'<gesmes:Envelope xmlns:gesmes="http://www.gesmes.org/xml/2002-08-01" xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref"><Cube><Cube time="2025-01-03"><Cube currency="USD" rate="1.03000"/></Cube></Cube></gesmes:Envelope>'
        cursor_class = type(self.env.cr)
        execute = cursor_class.execute
        locks = []
        def traced(cursor, query, *args, **kwargs):
            if isinstance(query, str) and 'res_company' in query and 'FOR ' in query:
                locks.append(query)
            return execute(cursor, query, *args, **kwargs)
        def download(url, **kwargs):
            self.assertEqual(url, ECB_URL)
            self.assertEqual(locks, [], 'Network I/O must not hold the company lock')
            response = BytesIO(raw)
            response.geturl = lambda: ECB_URL
            return response
        with patch.object(cursor_class, 'execute', traced), patch('odoo.addons.eisledger_currency_rates.models.currency_rates.urlopen', download):
            first = service.acquire(self.env.company.id, requested, 'native-fx-recovery')
        self.assertEqual(first['status'], 'covered')
        self.assertTrue(any('FOR NO KEY UPDATE' in query for query in locks))
        count = self.env['res.currency.rate'].search_count([])
        with patch('odoo.addons.eisledger_currency_rates.models.currency_rates.urlopen', side_effect=AssertionError('Receipt recovery must not download again')):
            second = service.acquire(self.env.company.id, requested, 'native-fx-recovery')
        self.assertEqual(second['acquisition_id'], first['acquisition_id'])
        self.assertEqual(self.env['res.currency.rate'].search_count([]), count)
