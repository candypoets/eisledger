import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from eisledger.service import EisledgerService
from eisledger.subscription_usage import SubscriptionUsage, budget_nano_usd
from test_service import settings, mail
from test_filing_handoff import owner_client
from test_vault import verified_tenant
from test_vault_ui import browser_client


@pytest.fixture
def service(tmp_path):
    result = EisledgerService(replace(settings(tmp_path), agent_engine='codex', subscription_enforcement=True),
                              runtime=object())
    result.create_client('client@example.com')
    return result


def job(service, name='one', sender='client@example.com'):
    return service.receive_mail(mail(f'<{name}@example>', sender))[0]


def receipt(service, job, *, i=1000, c=500, o=10, thread='A', model='gpt-6.1-sol', failed=False):
    directory = service.workspaces.job_directory(job['id'])
    rows = [{'type': 'thread.started', 'thread_id': thread}, {'type': 'turn.started'},
            {'type': 'turn.completed', 'usage': {'input_tokens': i, 'cached_input_tokens': c, 'output_tokens': o}}]
    if failed:
        rows += [{'type': 'turn.started'}, {'type': 'turn.failed'}]
    (directory / 'codex-events.jsonl').write_text('\n'.join(json.dumps(row) for row in rows))
    (directory / 'codex-model.json').write_text(json.dumps({'requested_model': model}))


def finish(service, j, attempt):
    service.subscription_usage.ingest(attempt)
    service.store.finish_job(j['id'], {})


def test_cached_cost_and_idempotent_cumulative_updates(service):
    j = job(service)
    _, attempt = service.subscription_usage.claim(j['id'])
    receipt(service, j)
    finish(service, j, attempt)
    service.subscription_usage.ingest(attempt)
    state = service.subscription_usage.status(j['tenant_id'])
    assert state['estimated_cost_nano_usd'] == 1_150_000
    assert state['usage_complete']
    receipt(service, j, i=2000, c=1000, o=20)
    service.subscription_usage.ingest(attempt)
    assert service.subscription_usage.status(j['tenant_id'])['estimated_cost_nano_usd'] == 2_300_000
    receipt(service, j)
    service.subscription_usage.ingest(attempt)
    assert service.subscription_usage.status(j['tenant_id'])['input_tokens'] == 2000


def test_threshold_finishes_first_run_then_preserves_blocked_mail_and_resumes(service):
    class Runtime:
        calls = 0
        def run(self, job_path, *args):
            self.calls += 1
            j = service.store.get_job(json.loads(job_path.read_text())['id'])
            receipt(service, j, i=600000, c=0, o=10, thread=j['id'])
            return {'schema_version': 2, 'status': 'needs_client_input', 'filing_preparations': [],
                    'reply': {'subject': 'Update', 'body': 'Please send the missing records.'},
                    'summary': {'actions': [], 'risks': [], 'missing_information': [], 'odoo_records': [], 'payroll_case_ids': [], 'payroll_client_document_issues': [],
                                'payroll_review_packages': [], 'odoo_context': {}}}
    service.runtime = Runtime()
    first = job(service)
    completed = service.process_job(first['id'])
    assert completed['status'] == 'succeeded', completed
    second = job(service, 'second')
    blocked = service.process_job(second['id'])
    assert blocked['status'] == 'queued' and blocked['admission_reason'] == 'subscription_required'
    assert service.runtime.calls == 1
    assert service.store.get_message(second['message_id'])['raw_path']
    service.process_job(second['id'])
    messages = service.store.list_outbound(first['tenant_id'])
    assert len(messages) == 2  # accounting reply + one subscription invitation
    assert '€99/year' in messages[-1]['body']
    queued = service.subscription_usage.record_subscription(first['tenant_id'], provider='mock', reference='verified-event-1',
        valid_until=(datetime.now(timezone.utc) + timedelta(days=365)).isoformat())
    assert queued == [second['id']]
    assert service.process_job(second['id'])['status'] == 'succeeded'
    assert service.runtime.calls == 2


@pytest.mark.parametrize('kind', ['missing', 'malformed', 'failed', 'unpriced', 'native_only'])
def test_unknown_is_not_zero_or_free(service, kind):
    j = job(service)
    _, attempt = service.subscription_usage.claim(j['id'])
    if kind in {'failed', 'unpriced'}:
        receipt(service, j, failed=kind == 'failed', model='unknown-model' if kind == 'unpriced' else 'gpt-6.1-sol')
    elif kind == 'malformed':
        (service.workspaces.job_directory(j['id']) / 'codex-events.jsonl').write_text('{')
    elif kind == 'native_only':
        directory = service.workspaces.job_directory(j['id'])
        (directory / 'codex-rollout-usage.json').write_text(json.dumps({'usage_observed': True,
            'threads': {'A': {'input_tokens': 1, 'cached_input_tokens': 0, 'output_tokens': 1}},
            'tool_calls': 0, 'shell_calls': 0, 'image_views': 0, 'model_tool_calls': 0}))
    finish(service, j, attempt)
    state = service.subscription_usage.status(j['tenant_id'])
    assert not state['usage_complete'] and state['admission_reason'] == 'usage_unknown'
    next_job = job(service, 'next')
    assert service.subscription_usage.claim(next_job['id'])[0] == 'usage_unknown'


def test_disabled_gate_still_meters_and_tenant_isolation(service):
    first = job(service)
    _, attempt = service.subscription_usage.claim(first['id'])
    receipt(service, first, i=600000, c=0)
    finish(service, first, attempt)
    other, _ = service.create_client('other@example.com')
    assert service.subscription_usage.status(other['id'])['estimated_cost_nano_usd'] == 0
    assert service.subscription_usage.claim(job(service, 'other', 'other@example.com')['id'])[0] == 'running'
    disabled = SubscriptionUsage(service.store, service.workspaces, enforce=False)
    assert disabled.claim(job(service, 'next')['id'])[0] == 'running'


def test_cross_process_claim_serializes(service):
    a, b = job(service), job(service, 'two')
    def claim(j):
        meter = SubscriptionUsage(service.store, service.workspaces, enforce=True)
        return meter.claim(j['id'])[0]
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(claim, [a, b])) == ['busy', 'running']


def test_legacy_backfill_and_crash_recovery_are_idempotent(service):
    j = job(service)
    assert service.store.start_job(j['id'])
    receipt(service, j)
    service.store.finish_job(j['id'], {})
    service.subscription_usage.reconcile(j['tenant_id'])
    service.subscription_usage.reconcile(j['tenant_id'])
    assert service.subscription_usage.status(j['tenant_id'])['input_tokens'] == 1000
    next_job = job(service, 'two')
    _, attempt = service.subscription_usage.claim(next_job['id'])
    receipt(service, next_job, thread='B')
    service.store.recoverable_jobs()
    service.subscription_usage.reconcile(j['tenant_id'])
    assert service.subscription_usage.status(j['tenant_id'])['input_tokens'] == 2000
    assert service.subscription_usage.status(j['tenant_id'])['usage_complete']


def test_expired_subscription_does_not_bypass_gate(service):
    tenant = service.store.tenant_by_email('client@example.com')
    service.subscription_usage.record_subscription(tenant['id'], provider='mock', reference='expired',
        valid_until=(datetime.now(timezone.utc) - timedelta(days=1)).isoformat())
    zero = SubscriptionUsage(service.store, service.workspaces, '0', enforce=True)
    assert zero.claim(job(service)['id'])[0] == 'subscription_required'
    with pytest.raises(ValueError):
        zero.record_subscription(tenant['id'], provider='mock', reference='x', valid_until='2027-01-01')


@pytest.mark.parametrize('value', ['-1', 'NaN', 'Infinity', 'bad', '0.0000000001'])
def test_budget_validation(value):
    with pytest.raises(ValueError):
        budget_nano_usd(value)


def test_billing_visible_under_settings_and_owner_scoped(tmp_path):
    config = replace(settings(tmp_path), vault_base_url='https://vault.example.com')
    service = EisledgerService(config)
    tenant = verified_tenant(service, 'owner@example.com')
    owner = owner_client(service, tenant)
    response = owner.get('/vault/app/billing')
    assert response.status_code == 200, response.text
    assert '€99' in response.text and 'review is included in those services' in response.text
    assert 'Online subscription is not open yet' in response.text  # Stripe disabled by default
    assert owner.get('/vault/app/subscription', follow_redirects=False).headers['location'] == '/vault/app/billing'
    assert owner.get('/vault/billing').json()['subscription']['subscription_offer']['available']
    assert browser_client(service).get('/vault/billing').status_code == 401
    other = verified_tenant(service, 'other@example.com')
    service.subscription_usage.record_subscription(other['id'], provider='mock', reference='event',
        valid_until=(datetime.now(timezone.utc) + timedelta(days=365)).isoformat())
    assert not owner.get('/vault/billing').json()['subscription']['subscription_active']
    settings_page = owner.get('/vault/app/company').text
    assert 'href="/vault/app/billing"' in settings_page and 'Subscription · €99/year' not in owner.get('/vault/app').text


def test_thread_rates_are_frozen_and_missing_identity_can_recover(service, monkeypatch):
    from eisledger import subscription_usage
    j = job(service)
    _, attempt = service.subscription_usage.claim(j['id'])
    receipt(service, j)
    directory = service.workspaces.job_directory(j['id'])
    (directory / 'codex-model.json').unlink()
    finish(service, j, attempt)
    assert service.subscription_usage.status(j['tenant_id'])['unpriced_threads'] == 1
    receipt(service, j)
    service.subscription_usage.reconcile(j['tenant_id'])
    assert service.subscription_usage.status(j['tenant_id'])['usage_complete']
    monkeypatch.setitem(subscription_usage.RATES, 'gpt-6.1-sol', (9000, 9000, 9000))
    service.subscription_usage.ingest(attempt)
    assert service.subscription_usage.status(j['tenant_id'])['estimated_cost_nano_usd'] == 1_150_000


def test_capacity_refusal_is_explicitly_zero_and_retry_is_counted_once(service):
    j = job(service)
    _, attempt = service.subscription_usage.claim(j['id'])
    directory = service.workspaces.job_directory(j['id'])
    rows = [{'type': 'thread.started', 'thread_id': '11111111-1111-1111-1111-111111111111'},
            {'type': 'turn.started'}, {'type': 'turn.failed', 'error':
             {'message': 'Selected model is at capacity. Please try a different model.'}}]
    first = directory / 'codex-accounting-events.jsonl'
    first.write_text('\n'.join(json.dumps(row) for row in rows))
    service.subscription_usage.ingest(attempt)
    assert service.subscription_usage.status(j['tenant_id'])['usage_complete']
    receipt(service, j)
    aggregate = directory / 'codex-events.jsonl'
    retry = directory / 'codex-accounting-events-attempt-2.jsonl'
    retry.write_text(aggregate.read_text())
    aggregate.write_text(first.read_text() + '\n' + retry.read_text())
    finish(service, j, attempt)
    state = service.subscription_usage.status(j['tenant_id'])
    assert state['usage_complete'] and state['input_tokens'] == 1000


def test_failed_runtime_retains_known_usage_and_pauses_next_job(service):
    class Runtime:
        def run(self, path, *args):
            j = service.store.get_job(json.loads(path.read_text())['id'])
            receipt(service, j, failed=True)
            raise RuntimeError('Interrupted')
    service.runtime = Runtime()
    j = job(service)
    assert service.process_job(j['id'])['status'] == 'failed'
    state = service.subscription_usage.status(j['tenant_id'])
    assert state['input_tokens'] == 1000 and not state['usage_complete']
    assert service.process_job(job(service, 'next')['id'])['admission_reason'] == 'usage_unknown'


def test_native_counters_raise_cli_totals_without_duplicate_charge(service):
    j = job(service)
    _, attempt = service.subscription_usage.claim(j['id'])
    receipt(service, j)
    directory = service.workspaces.job_directory(j['id'])
    (directory / 'codex-rollout-usage.json').write_text(json.dumps({'usage_observed': True,
        'threads': {'A': {'input_tokens': 2000, 'cached_input_tokens': 1000, 'output_tokens': 20}},
        'tool_calls': 0, 'shell_calls': 0, 'image_views': 0, 'model_tool_calls': 0}))
    finish(service, j, attempt)
    state = service.subscription_usage.status(j['tenant_id'])
    assert state['usage_complete'] and state['estimated_cost_nano_usd'] == 2_300_000


def test_environment_budget_and_enforcement_are_explicit(monkeypatch):
    from eisledger.config import Settings
    monkeypatch.setenv('EISLEDGER_MAIL_MODE', 'mock')
    monkeypatch.setenv('EISLEDGER_FREE_USAGE_BUDGET_USD', '1.25')
    monkeypatch.setenv('EISLEDGER_SUBSCRIPTION_ENFORCEMENT', '1')
    configuration = Settings.from_env()
    assert configuration.free_usage_budget_usd == '1.25' and configuration.subscription_enforcement
