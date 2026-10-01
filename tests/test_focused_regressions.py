"""Offline only: fixture/gates/scheduler failures cannot call Docker or Codex."""
import copy
import base64
from email.message import EmailMessage
import json
from pathlib import Path
import sys
import threading

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'acceptance'))
import focused_regressions as focused


def test_opt_in_and_exact_budget_before_preflight(monkeypatch):
    monkeypatch.delenv('EISLEDGER_RUN_HTTP_ACCEPTANCE', raising=False)
    monkeypatch.setattr(focused, 'preflight', lambda: pytest.fail('Live preflight during offline test'))
    with pytest.raises(ValueError): focused.execute(list(focused.SCENARIOS), 3)
    monkeypatch.setenv('EISLEDGER_RUN_HTTP_ACCEPTANCE', '1')
    monkeypatch.setenv('EISLEDGER_EXPECT_CODEX_MODEL', 'gpt-5.6-luna')
    for cases, budget in [(['payroll_month'], 3), (['payroll_month'] * 2, 2), (['bad'], 1), ([], 0)]:
        with pytest.raises(ValueError): focused.execute(cases, budget)


def test_fixtures_are_bounded_and_oracles_are_not_documents():
    for name in focused.SCENARIOS:
        f = focused.fixture(name, 'a' * 24)
        assert 2 <= len(f['documents']) <= 5
        assert all(len(b) < 12_000 for b in f['documents'].values())
        assert all('private' not in n for n in f['documents'])
        assert all(b.startswith(b'%PDF-') for n, b in f['documents'].items() if n.endswith('.pdf'))
    payroll = focused.fixture('payroll_month', 'a' * 24)
    assert b'3085.88' not in b''.join(payroll['documents'].values())
    assert payroll['expected']['lines']['LU_NET'] == '3085.88'


def test_payroll_comparison_fixture_is_byte_identical_across_run_ids():
    assert focused.fixture('payroll_month', 'a' * 24) == focused.fixture('payroll_month', 'b' * 24)


@pytest.mark.parametrize('model,effort', [('gpt-5.6-luna','low'), ('gpt-5.6-luna','max'), ('gpt-5.6-sol','low')])
def test_explicit_profile_matches_exact_requested_comparison(monkeypatch, model, effort):
    monkeypatch.setenv('EISLEDGER_RUN_HTTP_ACCEPTANCE', '1')
    monkeypatch.setenv('EISLEDGER_EXPECT_CODEX_MODEL', model)
    monkeypatch.setenv('EISLEDGER_EXPECT_CODEX_REASONING_EFFORT', effort)
    focused.validate_selection(['payroll_month'], 1, execute=True)
    assert focused.expected_profile() == (model, effort)


def good_payroll():
    f = focused.fixture('payroll_month', 'a' * 24)
    e = f['expected']
    return e, {'company': [{'name': e['company'], 'lu_accident_factor': 1.0, 'lu_mde_class': '1', **e['employer_identifiers']}],
        'payslips': [{'id': 7, 'employee_id': [1, e['employee']], 'date_from': e['period'][0],
                     'date_to': e['period'][1], 'state': 'done', 'line_ids': [1, 2],
                     'lu_input_digest': 'a' * 64, 'lu_output_digest': 'b' * 64, 'lu_payslip_pdf_sha256': 'c' * 64}],
        'payroll_lines': [{'slip_id': [7, 'slip'], 'code': k, 'total': v} for k, v in e['lines'].items()],
        'workspace_pdf_hashes': ['c' * 64]}


@pytest.mark.parametrize('problem', ['none', 'no_slips', 'duplicate', 'wrong_month', 'empty_lines', 'wrong_net', 'missing_employer_fact', 'wrong_pdf', 'shortened_identifier', 'same_length_wrong_identifier'])
def test_payroll_gates_observe_actual_records(problem):
    expected, state = good_payroll()
    if problem == 'no_slips': state['payslips'] = []
    if problem == 'duplicate': state['payslips'] *= 2
    if problem == 'wrong_month': state['payslips'][0]['date_to'] = '2025-03-31'
    if problem == 'empty_lines': state['payslips'][0]['line_ids'] = []
    if problem == 'wrong_net': next(l for l in state['payroll_lines'] if l['code'] == 'LU_NET')['total'] = '999'
    if problem == 'missing_employer_fact': state['company'][0]['lu_accident_factor'] = 0
    if problem == 'wrong_pdf': state['workspace_pdf_hashes'] = ['d' * 64]
    if problem == 'shortened_identifier': state['company'][0]['lu_seculine_id'] = 'TS001'
    if problem == 'same_length_wrong_identifier': state['company'][0]['lu_seculine_id'] = 'TST002'
    vault = {'downloads': [{'kind': 'payroll', 'role': 'review_pdf', 'sha256': 'c' * 64}]}
    assert all(focused.accounting_checks('payroll_month', expected, state, vault).values()) == (problem == 'none')


@pytest.mark.parametrize('problem', ['none', 'empty', 'wrong_hash', 'wrong_kind', 'wrong_role', 'missing_odoo_hash'])
def test_payroll_requires_the_actual_payslip_download_not_just_a_vault_session(problem):
    expected, state = good_payroll()
    artifact = {'kind': 'payroll', 'role': 'review_pdf', 'sha256': 'c' * 64}
    if problem == 'wrong_hash': artifact['sha256'] = 'd' * 64
    if problem == 'wrong_kind': artifact['kind'] = 'year_end'
    if problem == 'wrong_role': artifact['role'] = 'supporting_document'
    if problem == 'missing_odoo_hash': state['payslips'][0]['lu_payslip_pdf_sha256'] = False
    vault = {'session_security_attributes': 'passed', 'downloads': [] if problem == 'empty' else [artifact]}
    assert focused.accounting_checks('payroll_month', expected, state, vault)['payslip_downloadable_from_vault'] == (problem == 'none')


def test_comparative_cannot_pass_on_xml_or_current_balance_alone():
    e = focused.fixture('takeover_year_end', 'a' * 24)['expected']
    snap = {'source_mode': 'ledger_comparative', 'previous_source_sha256': 'a' * 64,
            'forms': {'CA_BILANABR': {k: '10000.00' for k in ('201', '405', '202', '406')},
                      'CA_COMPPABR': {'669': '0.00', '670': '0.00'}}}
    state = {'company': [{'name': e['company']}], 'versions': [{'source_model': 'lu.annual.accounts', 'snapshot_json': json.dumps(snap),
        'xml_sha256': 'xml', 'annual_pdf_hashes': {'pcn': 'pcn', 'balance': 'balance', 'pnl': 'pnl'}}]}
    vault = {'downloads': [{'kind': 'year_end', 'role': 'review_pdf' if h != 'xml' else 'filing_export', 'sha256': h} for h in ('pcn', 'balance', 'pnl', 'xml')]}
    assert all(focused.accounting_checks('takeover_year_end', e, state, vault).values())
    snap['forms']['CA_BILANABR']['202'] = '0.00'; state['versions'][0]['snapshot_json'] = json.dumps(snap)
    assert not focused.accounting_checks('takeover_year_end', e, state, vault)['current_and_comparative']
    vault['downloads'] = vault['downloads'][-1:]
    assert not focused.accounting_checks('takeover_year_end', e, state, vault)['three_annual_pdfs']


def test_shared_preflight_three_parallel_jobs_and_no_ambiguous_retry(tmp_path, monkeypatch):
    monkeypatch.setenv('EISLEDGER_RUN_HTTP_ACCEPTANCE', '1')
    monkeypatch.setenv('EISLEDGER_EXPECT_CODEX_MODEL', 'gpt-5.6-luna')
    monkeypatch.setattr(focused, 'LIBRARY', tmp_path)
    preflights = []; submissions = []; barrier = threading.Barrier(3, timeout=5)
    monkeypatch.setattr(focused, 'preflight', lambda: preflights.append(1) or {'agent_image': 'test'})
    def provision(sender, company):
        index = next(i for i, n in enumerate(focused.SCENARIOS) if n in sender)
        tenant = 'tnt_' + f'{index:020x}'
        return {'id': tenant, 'database': 'acct_' + tenant}
    monkeypatch.setattr(focused, 'provision', provision)
    def snapshot(tenant):
        assert isinstance(tenant, str) and tenant.startswith('tnt_')
        return {'moves': [], 'payslips': [], 'bank': [],
            'modules': [{'name': 'l10n_lu_ecdf_annual_accounts', 'installed_version': '17.0.3.0.4'}]}
    monkeypatch.setattr(focused, 'snapshot', snapshot)
    monkeypatch.setattr(focused, 'rows', lambda *a: [])
    def ambiguous(path, payload):
        assert path == '/v1/mock-mail/inbound'
        submissions.append(payload['message_id']); barrier.wait()
        raise TimeoutError('Unknown intake outcome; must not resend')
    monkeypatch.setattr(focused, 'http', ambiguous)
    class Observer:
        def __init__(self, *args):
            self.stop = threading.Event(); self.thread = threading.Thread(target=lambda: None)
            self.errors = set(); self.seen = set(); self.max_running = 0
    monkeypatch.setattr(focused, 'Observer', Observer)
    result = focused.execute(list(focused.SCENARIOS), 3)
    assert preflights == [1] and len(set(submissions)) == len(submissions) == 3
    assert result['status'] == 'failed' and len(result['scenarios']) == 3
    assert all(r['error_type'] == 'TimeoutError' for r in result['scenarios'].values())
    assert json.loads(next(tmp_path.glob('*/report.json')).read_text()) == result


def test_tool_metrics_do_not_dump_outputs_and_detect_masked_failure(tmp_path):
    items = [{'exit_code': 1, 'aggregated_output': 'JSONDecodeError secret'},
             {'exit_code': 2, 'aggregated_output': 'argument --args-json: value must be valid JSON (array)'},
             {'exit_code': 0, 'aggregated_output': 'Traceback (most recent call last) secret'}]
    (tmp_path / 'codex-process-events.jsonl').write_text('\n'.join(json.dumps({
        'type': 'item.completed', 'item': {'type': 'command_execution', **i}}) for i in items))
    assert focused.tool_metrics(tmp_path) == {'commands': 3, 'nonzero_exits': 2, 'json_errors': 2, 'masked_tracebacks': 1}


def test_domestic_vat_is_not_checked_in_reverse_charge_field():
    expected = focused.fixture('vat_bank', 'a' * 24)['expected']
    state = {'company': [{'name': expected['company']}], 'moves': [], 'bank': [], 'journals': [],
             'versions': [{'source_model': 'lu.vat.declaration', 'snapshot_json': json.dumps({
                 'type': 'TVA_DECT', 'year': 2025, 'period': 1,
                 'fields': {'458': '17.00', '104': '17.00', '105': '-17.00', '461': '0.00'}})}]}
    assert focused.accounting_checks('vat_bank', expected, state, {})['odoo_vat_deduction']
    state['versions'][0]['snapshot_json'] = json.dumps({'fields': {'458': '0.00', '461': '17.00', '104': '17.00', '105': '-17.00'}})
    assert not focused.accounting_checks('vat_bank', expected, state, {})['odoo_vat_deduction']


def test_offline_recheck_retains_original_and_refuses_active_run(tmp_path, monkeypatch):
    monkeypatch.setattr(focused, 'LIBRARY', tmp_path)
    monkeypatch.setattr(focused, 'scoped_python', lambda *a: pytest.fail('RPC during offline recheck'))
    path = tmp_path / 'focused-test'; path.mkdir()
    report = {'status': 'running', 'scenarios': {}, 'active_jobs': []}
    (path / 'report.json').write_text(json.dumps(report))
    with pytest.raises(ValueError, match='settle'): focused.recheck_completed(path)
    report.update(status='failed', boundaries={'errors': [], 'all_jobs_observed': True})
    (path / 'report.json').write_text(json.dumps(report)); original = (path / 'report.json').read_bytes()
    assert focused.recheck_completed(path)['status'] == 'failed'
    assert (path / 'report.json').read_bytes() == original
    assert len(list(path.glob('recheck-*.json'))) == 1
    report['scenarios'] = {'payroll_month': {'status': 'failed', 'job_status': 'succeeded', 'gates': {'partial': True}}}
    (path / 'report.json').write_text(json.dumps(report))
    assessed = focused.recheck_completed(path)
    assert assessed['status'] == 'failed' and assessed['scenarios']['payroll_month']['status'] == 'failed'


def test_snapshot_rejects_wrong_identity_before_rpc(monkeypatch):
    monkeypatch.setattr(focused, 'scoped_python', lambda *a: pytest.fail('RPC before identity validation'))
    for value in ({'id': 'tnt_' + 'a' * 20}, None, 'other_database'):
        with pytest.raises(ValueError, match='opaque tenant ID'): focused.snapshot(value)


@pytest.mark.parametrize('readback', ['complete', 'missing', 'incomplete', 'mismatch'])
def test_full_one_job_path_checks_preserved_mail_files_and_terminal_replay(tmp_path, monkeypatch, readback):
    monkeypatch.setenv('EISLEDGER_RUN_HTTP_ACCEPTANCE', '1')
    monkeypatch.setenv('EISLEDGER_EXPECT_CODEX_MODEL', 'gpt-5.6-luna')
    library = tmp_path / 'evidence'; library.mkdir()
    root = tmp_path / 'data'
    tenant = 'tnt_' + 'a' * 20; job_id = 'job_focused'
    workspace = root / 'tenants' / tenant / 'workspace'; workspace.mkdir(parents=True)
    job_root = root / 'jobs' / job_id; job_root.mkdir(parents=True)
    monkeypatch.setattr(focused, 'LIBRARY', library); monkeypatch.setattr(focused, 'ROOT', root)
    monkeypatch.setattr(focused, 'preflight', lambda: {'agent_image': 'test'})
    monkeypatch.setattr(focused, 'provision', lambda *a: {'id': tenant, 'database': 'acct_' + tenant})
    expected, state = good_payroll()
    state['payslips'][0].update(lu_effective_paid_hours=173, lu_effective_theoretical_hours=173,
                               lu_effective_scheduled_hours=173)
    from types import SimpleNamespace
    monkeypatch.setattr(focused.subprocess, 'run', lambda *a, **kw: SimpleNamespace(returncode=0,
        stdout=expected['company']+'\nPaid base time 173\nContract scheduled time 173\nFull-time reference time 173\n'))
    pdf = b'%PDF-1.4\nsynthetic payslip'
    import hashlib
    state['payslips'][0]['lu_payslip_pdf_sha256'] = hashlib.sha256(pdf).hexdigest()
    (workspace / 'reports').mkdir(); (workspace / 'reports/slip.pdf').write_bytes(pdf)
    submitted = []; attachments = []; replies = []
    def snapshot(identity):
        assert identity == tenant
        return copy.deepcopy(state) if submitted else {'moves': [], 'payslips': [], 'bank': []}
    monkeypatch.setattr(focused, 'snapshot', snapshot)
    job = {'id': job_id, 'tenant_id': tenant, 'status': 'succeeded', 'result': {'filing_preparations': []}}
    def http(path, payload=None):
        if path.endswith('/outbox'): return replies
        assert path == '/v1/mock-mail/inbound'
        if submitted:
            assert payload == submitted[0]
            return {'created': False, 'job': job}
        submitted.append(payload)
        inbound = EmailMessage(); inbound['Message-ID'] = payload['message_id']; inbound.set_content(payload['text'])
        (workspace / 'inbox').mkdir(); (workspace / 'inbox/raw.eml').write_bytes(inbound.as_bytes())
        for a in payload['attachments']:
            path = 'inbox/' + a['filename']; (workspace / path).write_bytes(base64.b64decode(a['content_base64']))
            attachments.append({'stored_path': path})
        outbound = EmailMessage(); outbound['In-Reply-To'] = payload['message_id']; outbound.set_content('Synthetic reply')
        (workspace / 'reply.eml').write_bytes(outbound.as_bytes()); replies.append({'job_id': job_id, 'raw_path': 'reply.eml', 'body': 'Synthetic reply'})
        (job_root / 'codex-model.json').write_text(json.dumps({'requested_model': 'gpt-5.6-luna', 'requested_reasoning_effort': 'low'}))
        (job_root / 'codex-workflow.json').write_text(json.dumps({'state': 'completed', 'passes': [{'phase': p} for p in ('process', 'reconcile', 'verify')]}))
        (job_root / 'document-extraction.json').write_text(json.dumps({'attachments': [{'filename': a['filename'], 'status': 'processed', 'page_count': 1} for a in payload['attachments']]}))
        if readback != 'missing':
            (job_root / 'source-identifier-check.json').write_text(json.dumps({
                'issues': ['mismatch'] if readback == 'mismatch' else [],
                'checked': [] if readback == 'incomplete' else [
                    {'model': 'res.company', 'field': key} for key in expected['employer_identifiers']]}))
        return {'created': True, 'job': job}
    monkeypatch.setattr(focused, 'http', http)
    def rows(sql, *args):
        if 'FROM messages' in sql: return [{'raw_path': 'inbox/raw.eml', 'attachments_json': json.dumps(attachments)}]
        if 'tenant_id=?' in sql: return [{'id': job_id}]
        return []
    monkeypatch.setattr(focused, 'rows', rows)
    monkeypatch.setattr(focused, 'inspect_vault', lambda t: {'downloads': [
        {'kind': 'payroll', 'role': 'review_pdf', 'sha256': hashlib.sha256(pdf).hexdigest()}], 'cases': []})
    class Observer:
        def __init__(self, *args):
            self.stop = threading.Event(); self.thread = threading.Thread(target=lambda: None)
            self.errors = set(); self.seen = {job_id}; self.max_running = 1
    monkeypatch.setattr(focused, 'Observer', Observer)
    report = focused.execute(['payroll_month'], 1)
    assert report['status'] == ('passed' if readback == 'complete' else 'failed'), report['scenarios']
    assert len(submitted) == 1 and report['boundaries']['all_jobs_observed']
