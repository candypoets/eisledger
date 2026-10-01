"""Read-only review-offer/download inspection except test magic-link redemption.

Never starts a handoff or payment. Credentials exist only in process memory.
Explicit cookie forwarding is confined to the loopback HTTP test gateway: its
production-style Secure cookies are intentionally not relaxed in the application.
"""
import hashlib
from email import policy
from email.parser import BytesParser
from pathlib import Path
import re
import sqlite3

import httpx

from replay_company_replacement import http


def inspect_vault(tenant):
    assert re.fullmatch(r'tnt_[a-f0-9]{20}', tenant)
    root = Path('/srv/eisledger-test')
    workspace = root / 'tenants' / tenant / 'workspace'
    try:
        token = None
        for reply in reversed(http('/v1/clients/' + tenant + '/outbox')):
            msg = BytesParser(policy=policy.default).parsebytes((workspace / reply['raw_path']).read_bytes())
            plain = msg.get_body(preferencelist=('plain',))
            matches = re.findall(r'http://(?:localhost|127\.0\.0\.1):18084/v/([A-Za-z0-9_-]+)', plain.get_content() if plain else '')
            if matches:
                token = matches[-1]; break
        assert token, 'No preserved test magic link'
        with httpx.Client(base_url='http://127.0.0.1:18084', timeout=30, follow_redirects=False) as client:
            response = client.get('/v/' + token)
            grant = response.cookies.get('__Host-eisledger_vault_grant')
            assert response.status_code == 303 and grant
            response = client.post('/vault/session', headers={'Cookie': '__Host-eisledger_vault_grant=' + grant})
            session = response.cookies.get('__Host-eisledger_vault')
            assert response.status_code == 303 and session
            cookie = response.headers.get('set-cookie', '').lower()
            assert 'secure' in cookie and 'httponly' in cookie
            with sqlite3.connect(f'file:{root}/control/eisledger.sqlite3?mode=ro', uri=True) as db:
                row = db.execute('SELECT tenant_id,status FROM vault_sessions WHERE session_hash=?',
                                 (hashlib.sha256(session.encode()).hexdigest(),)).fetchone()
                assert row == (tenant, 'active')
            headers = {'Cookie': '__Host-eisledger_vault=' + session}
            response = client.get('/vault/filings', headers=headers)
            assert response.status_code == 200
            cases = response.json()['cases']; checked = []
            for case in cases:
                assert case['simulation'] is True
                assert case['handoff'] is None
                for artifact in case['artifacts']:
                    response = client.get('/vault/downloads/' + artifact['handle'], headers=headers)
                    assert response.status_code == 200
                    assert hashlib.sha256(response.content).hexdigest() == artifact['sha256']
                    checked.append({'kind': case['kind'], 'role': artifact['role'], 'sha256': artifact['sha256']})
            return {'session_tenant': tenant, 'session_security_attributes': 'passed',
                    'transport': 'loopback HTTP test gateway, not public HTTPS',
                    'downloads': checked, 'cases': [{'kind': c['kind'], 'state': c['state'],
                       'review_request_available': c['review_request_available'],
                       'handoff_unavailable_reasons': c['handoff_unavailable_reasons']} for c in cases],
                    'handoff_and_payment': 'not_invoked'}
    except Exception:
        raise RuntimeError('Test vault inspection failed; no token, cookie or request URL exported') from None
