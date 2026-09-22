from io import BytesIO
import base64
import hashlib
from unittest.mock import patch
from urllib.error import URLError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from ..evidence import ECB_URL


@tagged('post_install', '-at_install')
class TestCurrencyAcquisition(TransactionCase):
    def test_retained_history_covers_a_new_request_without_network(self):
        service = self.env['eisledger.currency.rates']
        raw = b'<gesmes:Envelope xmlns:gesmes="http://www.gesmes.org/xml/2002-08-01" xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref"><Cube><Cube time="2025-01-03"><Cube currency="USD" rate="1.03000"/></Cube><Cube time="2025-01-06"><Cube currency="USD" rate="1.04000"/></Cube></Cube></gesmes:Envelope>'
        frozen = {'source_url': ECB_URL, 'sha256': hashlib.sha256(raw).hexdigest(),
                  'data': base64.b64encode(raw).decode(), 'fetched_at': '2025-01-07 12:00:00'}
        first = service.acquire(self.env.company.id, [{'currency': 'USD', 'date_from': '2025-01-03'}], 'history-first', frozen)
        later = [{'currency': 'USD', 'date_from': '2025-01-06'}]
        self.assertEqual(service.inspect_coverage(self.env.company.id, later)['status'], 'missing')
        with patch('odoo.addons.eisledger_currency_rates.models.currency_rates.urlopen', side_effect=AssertionError('Retained source already covers this date')):
            second = service.acquire(self.env.company.id, later, 'history-second')
        self.assertEqual(second['status'], 'covered')
        self.assertEqual(first['snapshot_id'], second['snapshot_id'])
        self.assertNotEqual(first['acquisition_id'], second['acquisition_id'])
        self.assertEqual(service.inspect_coverage(self.env.company.id, later)['status'], 'covered')

    def test_needed_download_retries_once_then_preserves_retryable_failure(self):
        service = self.env['eisledger.currency.rates']
        requested = [{'currency': 'USD', 'date_from': '2025-02-03'}]
        raw = b'<gesmes:Envelope xmlns:gesmes="http://www.gesmes.org/xml/2002-08-01" xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref"><Cube><Cube time="2025-02-03"><Cube currency="USD" rate="1.03000"/></Cube></Cube></gesmes:Envelope>'
        response = BytesIO(raw)
        response.geturl = lambda: ECB_URL
        with patch('odoo.addons.eisledger_currency_rates.models.currency_rates.urlopen', side_effect=[URLError('transient'), response]) as download:
            recovered = service.acquire(self.env.company.id, requested, 'download-retry')
        self.assertEqual(recovered['status'], 'covered')
        self.assertEqual(download.call_count, 2)
        missing = [{'currency': 'USD', 'date_from': '2025-02-04'}]
        with patch('odoo.addons.eisledger_currency_rates.models.currency_rates.urlopen', side_effect=URLError('unavailable')) as download:
            failed = service.acquire(self.env.company.id, missing, 'download-unavailable')
        self.assertEqual(download.call_count, 2)
        self.assertEqual(failed['status'], 'retryable')
        self.assertEqual(service.acquisition_status(self.env.company.id, missing, 'download-unavailable')['status'], 'not_found')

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
