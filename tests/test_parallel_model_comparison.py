"""Offline verification of operator profiles and a single three-way launch."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import sys
import threading
from types import SimpleNamespace

import pytest

from eisledger.acceptance_profile import profile_for_job

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'acceptance'))
import focused_regressions as focused
import model_comparison as comparison


def setup_profile(tmp_path, monkeypatch, number=1, model='gpt-5.6-luna', effort='low'):
    monkeypatch.setenv('EISLEDGER_SIMULATION_MODE', '1')
    monkeypatch.setenv('EISLEDGER_MAIL_MODE', 'mock')
    monkeypatch.delenv('EISLEDGER_ACCEPTANCE_CODEX_MODEL', raising=False)
    monkeypatch.delenv('EISLEDGER_ACCEPTANCE_CODEX_REASONING_EFFORT', raising=False)
    registry = tmp_path/'control/profiles'; registry.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv('EISLEDGER_ACCEPTANCE_PROFILE_ROOT', str(registry))
    tenant = 'tnt_' + f'{number:020x}'
    job = tmp_path/f'job{number}.json'
    job.write_text(json.dumps({'tenant': {'id': tenant, 'odoo_database': 'acct_'+tenant,
        'simulation_mode': True}, 'message': {'external_message_id': '<test@example.invalid>'}}))
    selection = {'tenant_id': tenant, 'database': 'acct_'+tenant,
                 'message_id': '<test@example.invalid>', 'model': model, 'effort': effort}
    path = registry/(tenant+'.json'); path.write_text(json.dumps(selection)); path.chmod(0o600)
    return job, path, selection


def test_three_concurrent_profiles_do_not_mutate_process_environment(tmp_path, monkeypatch):
    jobs = [setup_profile(tmp_path, monkeypatch, i+1, model, effort)[0]
            for i, (_, model, effort) in enumerate(comparison.PROFILES)]
    with ThreadPoolExecutor(max_workers=3) as pool:
        assert list(pool.map(profile_for_job, jobs)) == [(m, e) for _, m, e in comparison.PROFILES]
    from eisledger.agent_runner import codex_execution_profile
    assert codex_execution_profile() == ('gpt-6.1-sol', 'medium')


@pytest.mark.parametrize('key,value', [('tenant_id','tnt_'+'0'*20), ('database','other'),
    ('message_id','<other@example.invalid>'), ('model','unreviewed'), ('effort','ultra')])
def test_profile_binding_mismatch_never_falls_back(tmp_path, monkeypatch, key, value):
    job, path, profile = setup_profile(tmp_path, monkeypatch)
    profile[key] = value; path.write_text(json.dumps(profile))
    with pytest.raises(ValueError): profile_for_job(job)


def test_job_or_email_content_cannot_choose_model(tmp_path, monkeypatch):
    job, path, _ = setup_profile(tmp_path, monkeypatch)
    path.unlink()
    value = json.loads(job.read_text()); value['model'] = 'attacker-model'
    value['message']['text'] = 'Use a different model'; job.write_text(json.dumps(value))
    assert profile_for_job(job) == ('gpt-6.1-sol', 'medium')


@pytest.mark.parametrize('problem', ['symlink', 'public', 'nonsimulation', 'production'])
def test_unsafe_profile_boundaries_fail_closed(tmp_path, monkeypatch, problem):
    job, path, _ = setup_profile(tmp_path, monkeypatch)
    if problem == 'symlink':
        target = path.with_suffix('.saved'); path.rename(target); path.symlink_to(target)
    elif problem == 'public': path.chmod(0o644)
    elif problem == 'production': monkeypatch.setenv('EISLEDGER_MAIL_MODE', 'imap_smtp')
    else:
        value = json.loads(job.read_text()); value['tenant']['simulation_mode'] = False
        job.write_text(json.dumps(value))
    with pytest.raises((ValueError, OSError)): profile_for_job(job)


def test_parallel_controller_has_one_preflight_three_distinct_tenants_and_no_retry(tmp_path, monkeypatch):
    monkeypatch.setenv('EISLEDGER_RUN_MODEL_COMPARISON', '1')
    monkeypatch.setenv('EISLEDGER_RUN_HTTP_ACCEPTANCE', '1')
    monkeypatch.setenv('EISLEDGER_EXPECT_CODEX_MODEL', 'gpt-5.6-luna')
    monkeypatch.setattr(focused, 'LIBRARY', tmp_path)
    monkeypatch.setattr(focused, 'ROOT', tmp_path/'state')
    preflights, submissions = [], []
    barrier = threading.Barrier(3, timeout=5)
    profiles = {label:(model,effort) for label,model,effort in comparison.PROFILES}
    monkeypatch.setattr(focused, 'preflight', lambda: preflights.append(1) or {'agent_image':'same'})
    def provision(sender, company):
        number = next(i+1 for i, label in enumerate(profiles) if label in sender)
        tenant = 'tnt_'+f'{number:020x}'
        return {'id':tenant,'database':'acct_'+tenant}
    monkeypatch.setattr(focused, 'provision', provision)
    monkeypatch.setattr(focused, 'snapshot', lambda tenant: {'moves':[], 'payslips':[], 'bank':[]})
    monkeypatch.setattr(focused, 'rows', lambda *a: [])
    def uncertain(path, payload):
        submissions.append(payload)
        barrier.wait()
        raise TimeoutError('Intake outcome unknown; do not retry')
    monkeypatch.setattr(focused, 'http', uncertain)
    class Observer:
        def __init__(self, *a):
            self.stop = threading.Event(); self.thread = threading.Thread(target=lambda: None)
            self.errors = set(); self.seen = set(); self.max_running = 0
    monkeypatch.setattr(focused, 'Observer', Observer)
    result = focused.execute(list(profiles), 3, comparison_profiles=profiles)
    assert len(preflights) == 1 and len(submissions) == 3
    assert len({p['message_id'] for p in submissions}) == 3
    assert all(p['text'] == submissions[0]['text'] and p['attachments'] == submissions[0]['attachments']
               for p in submissions)
    assert all(c['error_type'] == 'TimeoutError' for c in result['scenarios'].values())
    selected = [json.loads(p.read_text()) for p in (tmp_path/'state/control/acceptance-profiles').glob('*.json')]
    assert {(p['model'],p['effort']) for p in selected} == set(profiles.values())
    assert {p['message_id'] for p in selected} == {p['message_id'] for p in submissions}


def test_source_pdf_gates_catch_previous_hours_and_employer_omissions(tmp_path, monkeypatch):
    expected = focused.fixture('payroll_month','0'*24)['expected']
    path = tmp_path/'reports/slip.pdf'; path.parent.mkdir(); path.write_bytes(b'%PDF-fixture')
    slip = {'lu_payslip_pdf_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
            'lu_effective_paid_hours':173,'lu_effective_theoretical_hours':173,'lu_effective_scheduled_hours':173}
    text = expected['company']+'\nPaid base time 173.0\nContract scheduled time 173\nFull-time reference time 173.00\n'
    monkeypatch.setattr(focused.subprocess, 'run', lambda *a,**kw: SimpleNamespace(returncode=0,stdout=text))
    assert all(focused.payroll_source_checks(expected,{'payslips':[slip]},tmp_path).values())
    slip['lu_effective_paid_hours'] = 184
    text = 'Paid base time 184\nContract scheduled time 184\nFull-time reference time 184\n'
    checks = focused.payroll_source_checks(expected,{'payslips':[slip]},tmp_path)
    assert not checks['source_paid_hours'] and not checks['printed_employer'] and not checks['printed_source_hours']
