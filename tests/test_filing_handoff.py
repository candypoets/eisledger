from concurrent.futures import ThreadPoolExecutor

import pytest

from test_filing_preparation import prepared, publish
from test_vault import verified_tenant, vault_token
from test_vault_ui import browser_client, open_session


def owner_client(service, tenant):
    subject = service.vault._subject(tenant['id'])
    service.vault.projections.publish(tenant, subject)
    service.vault._issue(subject, tenant['email'])
    link, _ = vault_token(service)
    client = browser_client(service)
    open_session(client, link)
    return client


def setup(prepared):
    view, _ = publish(prepared)
    client = owner_client(prepared[0], prepared[1])
    path = '/vault/filings/' + view['cases'][0]['id'] + '/handoff'
    context = client.get(path).json()
    fields = {key: context[key] for key in ('csrf_token', 'idempotency_token', 'expected_version')}
    return client, path, context, fields


@pytest.mark.parametrize('state', ['needs_input', 'preparing', 'unsupported', 'prepared'])
def test_incomplete_packages_can_start_once_without_payment_or_approval(prepared, state):
    if state != 'prepared':
        prepared[-1].update(state=state, checks=[], blockers=[{'code': 'invoice_missing', 'message': 'Please provide invoice.'}])
    client, path, context, fields = setup(prepared)
    assert context['review_request_available']
    headers = {'origin': context['origin']}
    first = client.post(path, json=fields, headers=headers)
    assert first.status_code == 201, first.text
    assert first.json()['handoff']['state'] == 'pending_requirements'
    assert first.json()['completion_available'] is False
    assert first.json()['review_state'] == 'not_requested'
    assert client.get(path).json()['review_request_available'] is False
    retry = client.post(path, data=fields, headers=headers)
    assert retry.status_code == 200 and retry.json()['replayed']
    assert retry.json()['handoff']['id'] == first.json()['handoff']['id']
    with prepared[0].store.connect() as db:
        assert db.execute('SELECT COUNT(*) FROM filing_handoff_requests').fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM audit_events WHERE event_type='filing.handoff_started'").fetchone()[0] == 1


def test_current_version_cas_and_retry_after_source_revision(prepared):
    client, path, context, fields = setup(prepared)
    prepared[-1]['assessment'] = 'Changed assessment'
    publish(prepared)
    headers = {'origin': context['origin']}
    assert client.post(path, json=fields, headers=headers).status_code == 409
    context = client.get(path).json()
    fields = {k: context[k] for k in fields}
    assert client.post(path, json=fields, headers=headers).status_code == 201
    prepared[-1]['assessment'] = 'Another revision'
    publish(prepared)
    assert client.post(path, json=fields, headers=headers).status_code == 200
    current = client.get(path).json()
    assert current['handoff']['version_id'] == fields['expected_version']
    assert current['package_changed_since_start']
    assert current['completion_available'] is False
    new_fields = {k: current[k] for k in fields}
    assert client.post(path, json=new_fields, headers=headers).status_code == 409


def test_owner_isolation_csrf_origin_and_strict_forms(prepared):
    client, path, context, fields = setup(prepared)
    headers = {'origin': context['origin']}
    assert browser_client(prepared[0]).get(path).status_code == 401
    other = verified_tenant(prepared[0], 'another@example.com')
    outsider = owner_client(prepared[0], other)
    assert outsider.get(path).status_code == 404
    assert outsider.post(path, json=fields, headers=headers).status_code == 404
    assert client.post(path, json=fields).status_code == 403
    assert client.post(path, json=fields, headers={'origin':'https://evil.example'}).status_code == 403
    assert client.post(path, json={**fields, 'csrf_token':'wrong'}, headers=headers).status_code == 403
    assert client.post(path, json={**fields, 'idempotency_token':'wrong'}, headers=headers).status_code == 400
    assert client.post(path, json={**fields, 'tenant_id':other['id']}, headers=headers).status_code == 400
    assert client.post(path, content='csrf_token=a&csrf_token=b', headers={**headers,'content-type':'application/x-www-form-urlencoded'}).status_code == 400
    assert client.post(path, content='x'*4097, headers=headers).status_code == 413


@pytest.mark.parametrize('missing', ['period', 'package', 'scope'])
def test_actual_intake_requirements(prepared, missing):
    row = prepared[-1]
    row.update(state='needs_input', checks=[])
    if missing == 'period':
        row.update(date_from=None, date_to=None, period_basis='unknown')
    elif missing == 'package':
        row['artifacts'] = []
    else:
        row['state'] = 'not_applicable'
    client, path, context, fields = setup(prepared)
    assert not context['review_request_available']
    assert client.post(path, json=fields, headers={'origin':context['origin']}).status_code == 409


def test_frozen_draft_survives_workspace_change_but_corrupt_snapshot_blocks(prepared):
    client, path, context, fields = setup(prepared)
    for artifact in prepared[-1]['artifacts']:
        (prepared[2] / artifact['path']).unlink()
    assert client.get(path).json()['review_request_available']
    frozen = prepared[0].settings.data_root / 'control/filing-packages' / prepared[1]['id'] / context['expected_version']
    for artifact in prepared[-1]['artifacts']:
        (frozen / artifact['sha256']).write_bytes(b'corrupted')
    assert client.post(path, json=fields, headers={'origin':context['origin']}).status_code == 409


def test_concurrent_intake_and_revoked_session(prepared):
    client, path, context, fields = setup(prepared)
    from eisledger.vault_control import dispatch
    from eisledger.vault_gateway import SESSION_COOKIE
    session = client.cookies.get(SESSION_COOKIE)
    command = {'operation':'filing_handoff_start', 'session':session,
               'case_id':context['case_id'], **fields}
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: dispatch(prepared[0].vault, command), range(2)))
    assert all(result['ok'] for result in results)
    assert sorted(result['replayed'] for result in results) == [False, True]
    assert results[0]['handoff']['id'] == results[1]['handoff']['id']
    prepared[0].vault.end_session(session)
    assert dispatch(prepared[0].vault, command)['error'] == 'owner_required'
