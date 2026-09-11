"""Owner handoff intake; AI completeness is advisory, not authorization.

Intake never charges, signs, assigns a professional or authorizes submission.
"""
import hashlib
import hmac
import json
from urllib.parse import urlsplit

from lxml import etree

from .contributors import owner_session
from .filing_preparation import MAX_FILE, canonical
from .util import new_id, utcnow


def token(session, purpose, case_id, version):
    return hmac.new(session.encode(), canonical(['filing-handoff-v1', purpose, case_id, version]), hashlib.sha256).hexdigest()


def handoff_reasons(settings, tenant_id, version, payload):
    reasons = []
    if not payload.get('date_from') or not payload.get('date_to') or payload.get('period_basis') == 'unknown':
        reasons.append('period_unknown')
    if not payload.get('scope') or payload.get('state') == 'not_applicable':
        reasons.append('scope_unavailable')
    # Read only orchestrator-frozen artifact bytes. Changed/missing workspace
    # evidence is an attention item, not grounds to deny human help.
    useful = False
    for artifact in payload.get('artifacts', []):
        path = settings.data_root / 'control/filing-packages' / tenant_id / version / artifact['sha256']
        try:
            if path.is_symlink() or path.stat().st_size > MAX_FILE:
                continue
            data = path.read_bytes()
            if not data or hashlib.sha256(data).hexdigest() != artifact['sha256']:
                continue
            if artifact['content_type'] == 'application/pdf' and not data.startswith(b'%PDF-'):
                continue
            if artifact['content_type'] == 'application/xml':
                root = etree.fromstring(data, etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False))
                if root.getroottree().docinfo.doctype:
                    continue
            useful = True
        except (OSError, ValueError, etree.XMLSyntaxError):
            continue
    if not useful:
        reasons.append('package_unavailable')
    return reasons


def request_handoff(vault, session, action, case_id, **values):
    if not isinstance(session, str) or not session or len(session) > 512:
        return {'ok': False, 'error': 'unauthorized'}
    with vault.store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        owner = owner_session(db, hashlib.sha256(session.encode()).hexdigest())
        if not owner:
            return {'ok': False, 'error': 'owner_required'}
        tenant = owner['tenant_id']
        row = db.execute('''SELECT c.version_id,v.payload_json FROM filing_preparation_current c
            JOIN filing_preparation_versions v ON v.tenant_id=c.tenant_id AND v.case_id=c.case_id AND v.version_id=c.version_id
            WHERE c.tenant_id=? AND c.case_id=?''', (tenant, case_id)).fetchone()
        if not row:
            return {'ok': False, 'error': 'not_found'}
        version = row['version_id']
        payload = json.loads(row['payload_json'])
        existing = db.execute('SELECT * FROM filing_handoff_requests WHERE tenant_id=? AND case_id=?', (tenant, case_id)).fetchone()
        if action == 'start':
            expected = values.get('expected_version', '')
            supplied = values.get('idempotency_token', '')
            if not all(isinstance(v, str) for v in (expected, supplied, values.get('csrf_token', ''))):
                return {'ok': False, 'error': 'invalid_input'}
            if not hmac.compare_digest(values.get('csrf_token', '').encode(), token(session, 'csrf', case_id, expected).encode()):
                return {'ok': False, 'error': 'invalid_csrf'}
            if not hmac.compare_digest(supplied.encode(), token(session, 'start', case_id, expected).encode()):
                return {'ok': False, 'error': 'invalid_idempotency_token'}
            key_hash = hashlib.sha256(supplied.encode()).hexdigest()
            # Resolve an ambiguous successful retry before checking latest version.
            if existing and existing['idempotency_hash'] == key_hash:
                return _response(existing, replayed=True)
            if existing:
                return {'ok': False, 'error': 'handoff_already_started'}
            if expected != version:
                return {'ok': False, 'error': 'version_conflict'}
            reasons = handoff_reasons(vault.settings, tenant, version, payload)
            if reasons:
                return {'ok': False, 'error': 'handoff_unavailable', 'reasons': reasons}
            request_id, now = new_id('hreq'), utcnow()
            db.execute('INSERT INTO filing_handoff_requests VALUES (?,?,?,?,?,?,?,?)',
                       (request_id, tenant, case_id, version, 'pending_requirements', key_hash, owner['routing_email'], now))
            db.execute('INSERT INTO audit_events(tenant_id,event_type,details_json,created_at) VALUES (?,?,?,?)',
                       (tenant, 'filing.handoff_started', json.dumps({'request_id': request_id, 'case_id': case_id,
                         'version_id': version, 'actor_email': owner['routing_email'], 'simulation': payload.get('simulation'),
                         'ai_findings_advisory': True}), now))
            return _response(db.execute('SELECT * FROM filing_handoff_requests WHERE id=?', (request_id,)).fetchone())
        if action != 'context':
            return {'ok': False, 'error': 'invalid_input'}
        reasons = handoff_reasons(vault.settings, tenant, version, payload)
        if existing:
            reasons.append('handoff_already_started')
        url = urlsplit(vault.settings.vault_base_url or '')
        return {**(_response(existing) if existing else {}),
                'ok': True, 'schema_version': 1, 'case_id': case_id, 'expected_version': version,
                'review_request_available': not reasons, 'handoff_unavailable_reasons': reasons,
                'csrf_token': token(session, 'csrf', case_id, version),
                'idempotency_token': token(session, 'start', case_id, version),
                'origin': f'{url.scheme}://{url.netloc}' if url.scheme in {'http', 'https'} and url.netloc else None,
                'handoff': _response(existing)['handoff'] if existing else None,
                'package_changed_since_start': bool(existing and existing['version_id'] != version)}


def _response(row, replayed=False):
    return {'ok': True, 'schema_version': 1, 'replayed': replayed,
            'handoff': {key: row[key] for key in ('id', 'case_id', 'version_id', 'state', 'created_at')},
            'requirements': {'mandate': 'not_verified', 'service_entitlement': 'not_verified',
                             'payment': 'not_evaluated'},
            'completion_available': False, 'completion_unavailable_reasons': ['mandate_and_commercial_adapters_not_enabled'],
            'review_state': 'not_requested', 'submission_state': 'not_tracked'}
