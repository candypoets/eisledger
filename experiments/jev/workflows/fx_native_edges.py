"""Run inside a dedicated Odoo shell. All mutations roll back at the end.

Network and stale-source fault injection; no invented rate values. Truncated
fixtures reuse literals from the retained official download and never persist.
"""
import base64
import hashlib
import importlib
import json
from unittest.mock import patch
from odoo.exceptions import UserError

module = importlib.import_module('odoo.addons.eisledger_currency_rates.models.currency_rates')
service = env['eisledger.currency.rates']
snapshot = env['eisledger.currency.snapshot'].search([], limit=1)
assert snapshot, 'Run the FX acceptance first to retain the official source'
_, source = module.parse_download(base64.b64decode(snapshot.raw), snapshot.sha256)
requested = [{'currency': 'USD', 'date_from': '2025-02-05'}]
checks = []
try:
    before = env['eisledger.currency.acquisition'].search_count([])
    with patch.object(module, 'urlopen', side_effect=TimeoutError('Synthetic network outage')):
        result = service.acquire(1, requested, 'edge-network')
    assert result['status'] == 'retryable' and result['reason'] == 'currency_download_unavailable'
    assert env['eisledger.currency.acquisition'].search_count([]) == before
    checks.append('network failure leaves no success receipt')

    def truncated(days):
        cubes = ''.join('<Cube time="%s"><Cube currency="USD" rate="%s"/></Cube>' % (day, source[day]['USD']) for day in days)
        raw = ('<gesmes:Envelope xmlns:gesmes="http://www.gesmes.org/xml/2002-08-01" xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref"><Cube>' + cubes + '</Cube></gesmes:Envelope>').encode()
        return {'source_url': module.ECB_URL, 'sha256': hashlib.sha256(raw).hexdigest(),
                'fetched_at': str(snapshot.fetched_at), 'data': base64.b64encode(raw).decode()}

    stale = service.acquire(1, requested, 'edge-stale', truncated(['2025-01-02']))
    assert stale['status'] == 'retryable' and stale['reason'] == 'currency_publication_not_available'
    checks.append('stale source does not grant later-day coverage')
    gap = service.acquire(1, [{'currency': 'USD', 'date_from': '2025-01-03'}], 'edge-hole', truncated(['2025-01-02', '2025-01-06']))
    assert gap['status'] == 'unavailable'
    checks.append('interior publication hole is not treated as a holiday')

    # OCA _update catches provider exceptions. Verify our wrapper rejects the
    # apparent success when the required native row did not actually appear.
    assert service.inspect_coverage(1, requested)['status'] == 'missing'
    frozen = {'source_url': module.ECB_URL, 'sha256': snapshot.sha256,
              'fetched_at': str(snapshot.fetched_at), 'data': snapshot.raw.decode()}
    provider_type = type(env['res.currency.rate.provider'])
    try:
        with env.cr.savepoint():
            with patch.object(provider_type, '_obtain_rates', side_effect=RuntimeError('Synthetic provider failure')):
                service.acquire(1, requested, 'edge-swallowed-provider-error', frozen)
    except UserError as exc:
        assert 'currency_provider_update_readback_failed' in str(exc)
    else:
        raise AssertionError('Provider failure must not become a verified acquisition')
    assert service.acquisition_status(1, requested, 'edge-swallowed-provider-error')['status'] == 'not_found'
    checks.append('swallowed OCA failure rejected by native readback; transaction rolled back')
    print('FX_EDGE_RESULT=' + json.dumps({'passed': True, 'checks': checks}))
finally:
    env.cr.rollback()
