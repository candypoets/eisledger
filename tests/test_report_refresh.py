"""Automatic draft completion, native provisional exports and client visibility.

All ledger/PDF services are mocked; no accounting calculations or live Odoo.
"""
import ast
import base64
from contextlib import nullcontext
from copy import deepcopy
from datetime import date
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from lxml import etree

from eisledger.accounting_workbench import deliver_settlement
from eisledger.report_refresh import refresh_reports
from eisledger import vault_ui

ROOT = Path(__file__).resolve().parents[1]


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def example():
    report = {'kind': 'vat', 'model': 'lu.vat.declaration', 'record_id': 3,
        'scope': {'period_start': '2026-04-01', 'period_end': '2026-06-30', 'filing_frequency': 'quarterly'},
        'financial_year': {'date_from': '2026-01-01', 'date_to': '2026-12-31'},
        'blockers': [{'reason': 'Filing identifiers not configured'}], 'filing_ready': False}
    snapshot = {'kind': report['kind'], 'scope': report['scope'], 'company': 'Évidenced SARL',
        'coverage': 'posted_ledger_only', 'completeness': 'unassessed', 'filing_ready': False,
        'rows': [{'code': '103', 'current': '3570.00'}]}
    artifacts = {11: ('application/json', canonical(snapshot).encode()), 12: ('application/pdf', b'%PDF-1.4\nnative provisional test output')}
    report['working_draft'] = {'tracker_id': 7, 'snapshot_attachment_id': 11, 'pdf_attachment_id': 12,
        'snapshot_sha256': hashlib.sha256(artifacts[11][1]).hexdigest(),
        'pdf_sha256': hashlib.sha256(artifacts[12][1]).hexdigest()}
    return report, artifacts


class Client:
    def __init__(self, reports=None):
        report, self.artifacts = example()
        self.reports = [report] if reports is None else reports
        self.calls = []

    def execute_kw(self, model, method, args, kwargs):
        self.calls.append((model, method, args, kwargs))
        if method == 'settle':
            assert kwargs == {'include_current': True}
            return {'reports': deepcopy(self.reports), 'blockers': [], 'external_authority': False}
        assert (model, method) == ('ir.attachment', 'read')
        key = args[0][0]
        content_type, raw = self.artifacts[key]
        return [{'id': key, 'res_model': 'eisledger.accounting.draft', 'res_id': 7,
                 'mimetype': content_type, 'datas': base64.b64encode(raw).decode()}]


def assessment(state='needs_input'):
    return {'filing_preparations': [{'kind': 'tva_periodic', 'date_from': '2026-04-01',
        'date_to': '2026-06-30', 'state': state, 'artifacts': []}]}


def test_native_provisional_export_is_downloadable_without_filing_version_and_reuses_exact_bytes(tmp_path):
    client = Client()
    report = client.reports[0]
    result = deliver_settlement(client, {'reports': [report]}, tmp_path)
    assert not report.get('version_id')
    files = report['working_artifacts']
    assert len(files) == 2 and all(a['provisional'] for a in files)
    for artifact in files:
        path = Path(artifact['path'])
        assert 'reports/vat_tva/2026/working-drafts' in str(path)
        assert hashlib.sha256(path.read_bytes()).hexdigest() == artifact['sha256']
    pdf = Path(files[1]['path']); modified = pdf.stat().st_mtime_ns
    deliver_settlement(client, result, tmp_path)
    assert pdf.stat().st_mtime_ns == modified
    assert 'Évidenced' in Path(files[0]['path']).read_text()
    pdf.write_bytes(b'changed')
    with pytest.raises(ValueError, match='changed'):
        deliver_settlement(client, result, tmp_path)


def test_changed_native_pdf_render_preserves_both_bytes_for_same_snapshot(tmp_path):
    client = Client()
    first = deepcopy(client.reports[0])
    deliver_settlement(client, {'reports': [first]}, tmp_path)
    old_pdf = Path(first['working_artifacts'][1]['path'])
    old_bytes = old_pdf.read_bytes()
    new_bytes = b'%PDF-1.4\nnew native rendering metadata'
    client.artifacts[12] = ('application/pdf', new_bytes)
    second = deepcopy(client.reports[0])
    second['working_draft']['pdf_sha256'] = hashlib.sha256(new_bytes).hexdigest()
    deliver_settlement(client, {'reports': [second]}, tmp_path)
    new_pdf = Path(second['working_artifacts'][1]['path'])
    assert old_pdf != new_pdf and old_pdf.read_bytes() == old_bytes
    assert new_pdf.read_bytes() == new_bytes
    assert first['working_artifacts'][0] == second['working_artifacts'][0]
    modified = new_pdf.stat().st_mtime_ns
    deliver_settlement(client, {'reports': [second]}, tmp_path)
    assert new_pdf.stat().st_mtime_ns == modified


@pytest.mark.parametrize('fault', ['owner', 'hash', 'scope', 'readiness', 'symlink'])
def test_wrong_owner_changed_scope_or_readiness_and_symlinks_are_not_published(tmp_path, fault):
    client = Client(); report = client.reports[0]
    if fault == 'owner':
        original = client.execute_kw
        def wrong(*args):
            rows = original(*args); rows[0]['res_id'] = 99; return rows
        client.execute_kw = wrong
    elif fault == 'hash':
        client.artifacts[11] = ('application/json', b'{}')
    elif fault in {'scope', 'readiness'}:
        snapshot = json.loads(client.artifacts[11][1])
        if fault == 'scope': snapshot['scope']['period_start'] = '2025-04-01'
        else: snapshot['filing_ready'] = True
        raw = canonical(snapshot).encode(); client.artifacts[11] = ('application/json', raw)
        report['working_draft']['snapshot_sha256'] = hashlib.sha256(raw).hexdigest()
    else:
        outside = tmp_path / 'outside'; outside.mkdir()
        (tmp_path / 'reports').symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError):
        deliver_settlement(client, {'reports': [report]}, tmp_path)


def test_refresh_runs_each_turn_without_model_prompt_and_retains_private_native_evidence(tmp_path):
    client = Client()
    first, issues = refresh_reports(client, tmp_path, 'job_one', assessment())
    again, more = refresh_reports(client, tmp_path, 'job_one', assessment())
    assert not issues and not more
    assert first['settlement'] == again['settlement']
    assert sum(call[1] == 'settle' for call in client.calls) == 2
    assert first['reports'][0]['working_artifact_count'] == 2
    evidence = tmp_path / first['settlement']['path']
    assert hashlib.sha256(evidence.read_bytes()).hexdigest() == first['settlement']['sha256']
    assert 'datas' not in evidence.read_text() and 'base64' not in evidence.read_text()
    assert not any(call[1] in {'create', 'write', 'action_post'} for call in client.calls)


def test_native_drafts_replace_model_scope_assessments_without_requesting_review(tmp_path):
    client = Client()
    result = {'filing_preparations': []}
    brief, issues = refresh_reports(client, tmp_path, 'job_one', result)
    assert issues == [] and brief['model_review_requested'] is False
    case, = result['filing_preparations']
    assert (case['kind'], case['date_from'], case['date_to']) == ('tva_periodic', '2026-04-01', '2026-06-30')
    assert case['purpose'] == 'draft' and case['state'] == 'needs_input'
    assert len(case['artifacts']) == 2
    assert all(check['status'] == 'unknown' for check in case['checks'])
    assert not refresh_reports(client, tmp_path, 'job_one', assessment('prepared'))[1]


def test_one_export_failure_does_not_hide_other_supported_drafts(tmp_path):
    client = Client()
    bad = deepcopy(client.reports[0]); bad['record_id'] = 4
    bad['working_draft']['snapshot_sha256'] = 'a' * 64
    client.reports.insert(0, bad)
    brief, issues = refresh_reports(client, tmp_path, 'job_one', assessment())
    assert not issues and brief['state'] == 'partial'
    assert brief['export_errors'][0]['record_id'] == 4
    assert list(tmp_path.glob('reports/**/*.pdf'))


def native_working_draft(kind='vat', calculated=True, renderer_failure=False, annual_report=None):
    tree = ast.parse((ROOT / 'odoo_addons/l10n_lu_ecdf_base/models/accounting_workbench.py').read_text())
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'AccountingWorkbench')
    methods = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in {'_retain_working_draft', '_render_working_pdf'}]
    namespace = {'json': json, 'base64': base64, 'hashlib': hashlib, 'canonical': canonical,
        'fields': SimpleNamespace(Date=SimpleNamespace(context_today=lambda _: date(2026, 10, 5))),
        'UserError': ValueError}
    exec(compile(ast.fix_missing_locations(ast.Module(body=methods, type_ignores=[])), '<native-working-draft>', 'exec'), namespace)
    class Row(SimpleNamespace):
        def write(self, values): self.__dict__.update(values)
    class Singleton(list):
        def __getattr__(self, name): return getattr(self[0], name)
    class Attachments:
        def __init__(self): self.rows = []
        def create(self, values):
            row = Row(id=len(self.rows) + 1, **values); self.rows.append(row); return row
    tracker = Row(id=7, _name='eisledger.accounting.draft', result_json='{}')
    report = Row(id=3, company_id=Row(id=1, name='Évidenced SARL', currency_id=Row(name='EUR')),
        calculation_trace_json='{"native":true}', ecdf_field_values=Row(sorted=lambda _: [
            Row(field_id='103', description='Native output', amount='3570.00')]),
        working_draft_values=lambda: {'rows': [{'code': 'CA_BILANABR:201', 'label': 'Native assets', 'current': '18500.00', 'previous': '0.00'}], 'basis': 'Native provisional balance sheet, profit and loss, and PCN', 'issues': [{'kind': 'financial_period_open'}], 'native_calculation': {'source_evidence': [], 'forms': {}}})
    if annual_report is not None:
        report = annual_report
    def render(*args):
        if renderer_failure: raise ValueError('Renderer unavailable')
        return b'%PDF-1.4\nnative render test output', 'pdf'
    attachments = Attachments()
    env = {'lu.vat.declaration': Row(browse=lambda _: report), 'lu.annual.accounts': Row(browse=lambda _: report),
           'lu.annual.vat.declaration': Row(browse=lambda _: report),
           'account.move': Row(search_count=lambda domain: 0),
           'eisledger.accounting.draft': Row(search=lambda *a, **k: Singleton([tracker])),
           'ir.attachment': attachments, 'ir.actions.report': Row(_render_qweb_pdf=render)}
    class Env(dict): pass
    env = Env(env); env.company = Row(id=1); env.cr = Row(savepoint=nullcontext)
    wb = Row(env=env)
    wb._render_working_pdf = lambda tracker, outcome: namespace['_render_working_pdf'](wb, tracker, outcome)
    outcome, _ = example(); outcome.pop('working_draft')
    outcome['checkpoint_id'] = tracker.id
    outcome['kind'] = kind; outcome['working_calculation_succeeded'] = calculated
    if kind == 'year_end': outcome['model'] = 'lu.annual.accounts'
    if kind == 'annual_vat': outcome['model'] = 'lu.annual.vat.declaration'
    namespace['_retain_working_draft'](wb, outcome)
    return outcome, tracker, attachments, lambda: namespace['_retain_working_draft'](wb, outcome)


@pytest.mark.parametrize('calculated', [True, False])
def test_native_preview_never_reuses_stale_periodic_figures_after_failed_calculation(calculated):
    outcome, tracker, attachments, repeat = native_working_draft(calculated=calculated)
    snapshot = json.loads(base64.b64decode(attachments.rows[0].datas))
    assert snapshot['filing_ready'] is False and snapshot['completeness'] == 'unassessed'
    assert snapshot['posted_move_count'] == 0
    assert bool(snapshot['rows']) == calculated
    if calculated: assert snapshot['rows'][0]['current'] == '3570.00'
    assert 'pdf_base64' not in tracker.result_json and '3570.00' not in tracker.result_json
    repeat(); assert len(attachments.rows) == 2


def test_native_year_end_statements_survive_pdf_failure():
    outcome, _, attachments, _ = native_working_draft(kind='year_end', renderer_failure=True)
    snapshot = json.loads(base64.b64decode(attachments.rows[0].datas))
    assert 'balance sheet, profit and loss, and PCN' in snapshot['basis']
    assert snapshot['rows'][0]['current'] == '18500.00'
    assert len(attachments.rows) == 1 and not outcome['working_draft'].get('pdf_attachment_id')
    assert outcome['working_draft']['render_blocker']['reason'] == 'native_working_pdf_unavailable'
    assert snapshot['blockers']


def test_year_end_balances_survive_blocked_filing_without_a_calculation_success_flag():
    outcome, _, attachments, _ = native_working_draft(kind='year_end', calculated=False)
    snapshot = json.loads(base64.b64decode(attachments.rows[0].datas))
    assert snapshot['rows'][0]['current'] == '18500.00'
    assert 'balance sheet' in snapshot['basis']
    assert snapshot['blockers'] and not snapshot['filing_ready']


def test_native_template_and_client_pages_expose_provisional_status_without_readiness_claim():
    template = etree.parse(str(ROOT / 'odoo_addons/l10n_lu_ecdf_base/report/working_draft.xml'))
    assert 'PROVISIONAL WORKING DRAFT' in ''.join(template.getroot().itertext())
    case = assessment()['filing_preparations'][0]
    case.update(blockers=[{'code': 'configuration'}], artifacts=[{'handle': 'filing_' + 'a' * 32, 'filename': 'draft.pdf'}], review_state='not_requested')
    page = vault_ui.render_document_section('tva', {'status': 'available', 'documents': [
        {'handle': 'doc_' + 'b' * 24, 'filename': 'working.pdf', 'provisional': True}], 'preparations': [case]})
    assert 'Provisional working draft' in page and 'Draft needs input' in page
    assert 'Submission not established' in page
    assert '/vault/downloads/filing_' + 'a' * 32 in page
    company = vault_ui.render_company({'company': {'legal_name': 'Évidenced SARL', 'vat_number': None}})
    assert 'VAT number' in company and 'Registered address' in company
    assert 'Not configured or confirmed' in company
    books = vault_ui.render_ledger({'entries': [{'move': 'BILL/2026/0001', 'journal': 'Purchases'}]})
    assert 'BILL/2026/0001 · Purchases' in books
    assert 'not a running account balance' in books


@pytest.mark.parametrize('empty_q3', [False, True])
def test_generated_native_working_copy_reaches_authenticated_client_downloads(tmp_path, empty_q3):
    from fastapi.testclient import TestClient
    from test_vault import configured_service, complete_job, vault_token, DirectControl
    from test_service import mail
    from eisledger.vault_gateway import VaultGatewaySettings, create_vault_app
    service = configured_service(tmp_path)
    tenant = complete_job(service, 'drafts@example.com', '<drafts-initial@example.com>')
    workspace = service.workspaces.workspace(tenant['id'])
    native = Client()
    if empty_q3:
        snapshot = json.loads(native.artifacts[11][1])
        snapshot['scope'].update(period_start='2026-07-01', period_end='2026-09-30')
        snapshot.update(posted_move_count=0, rows=[{'code': '103', 'current': '0.00'}])
        content = canonical(snapshot).encode()
        native.artifacts[11] = ('application/json', content)
        native.reports[0]['scope'] = snapshot['scope']
        native.reports[0]['working_draft']['snapshot_sha256'] = hashlib.sha256(content).hexdigest()
    refresh_reports(native, workspace, 'job_first_draft', assessment())
    old_pdf = native.artifacts[12][1]
    newer = json.loads(native.artifacts[11][1]); newer['as_of'] = '2026-10-06'
    new_json = canonical(newer).encode(); new_pdf = b'%PDF-1.4\nupdated native working output'
    native.artifacts.update({13: ('application/json', new_json), 14: ('application/pdf', new_pdf)})
    native.reports[0]['working_draft'].update(snapshot_attachment_id=13, pdf_attachment_id=14,
        snapshot_sha256=hashlib.sha256(new_json).hexdigest(), pdf_sha256=hashlib.sha256(new_pdf).hexdigest())
    refresh_reports(native, workspace, 'job_latest_draft', assessment())
    job, _ = service.receive_mail(mail('<drafts-next@example.com>', tenant['email']))
    assert service.process_job(job['id'])['status'] == 'succeeded'
    token, _ = vault_token(service)
    app = create_vault_app(VaultGatewaySettings(tmp_path / 'vault-public', tmp_path / 'unused.sock'), DirectControl(service))
    with TestClient(app, base_url='https://vault.example.com') as browser:
        browser.get(f'/v/{token}'); browser.post('/vault/session')
        documents = browser.get('/vault/tva').json()['documents']
        pdf = next(d for d in documents if d['content_type'] == 'application/pdf' and d['current_working_draft'])
        previous = next(d for d in documents if d['content_type'] == 'application/pdf' and not d['current_working_draft'])
        assert pdf['provisional'] is True and pdf['year'] == 2026
        if empty_q3:
            assert '2026-07-01' in pdf['filename']
        download = browser.get('/vault/downloads/' + pdf['handle'])
        assert download.status_code == 200 and download.content == new_pdf
        assert browser.get('/vault/downloads/' + previous['handle']).content == old_pdf
        assert 'Provisional working draft' in browser.get('/vault/app/tva').text
        assert 'earlier version' in browser.get('/vault/app/tva').text
        assert 'Provisional working draft' in browser.get('/vault/app/documents').text
    with TestClient(app, base_url='https://vault.example.com') as anonymous:
        assert anonymous.get('/vault/downloads/' + pdf['handle'], follow_redirects=False).status_code in {401, 403, 303}


@pytest.mark.parametrize('failed_refresh', [False, True])
def test_solo_runner_refreshes_after_model_exits_without_report_feedback(tmp_path, monkeypatch, failed_refresh):
    from eisledger import agent_runner as runner, codex_workflow, source_identifiers, workbench_bootstrap
    from test_agent_runner import job as example_job, result as example_result
    workspace = tmp_path / 'workspace'; workspace.mkdir()
    job_dir = tmp_path / 'job'; job_dir.mkdir()
    policy = tmp_path / 'policy.md'; policy.write_text('Test policy')
    schema = tmp_path / 'schema.json'; schema.write_text('{}')
    monkeypatch.setattr(runner, 'AGENT_INSTRUCTIONS', policy)
    monkeypatch.setattr(runner, 'RESULT_SCHEMA', schema)
    monkeypatch.setattr(runner, 'prepare_document_inputs', lambda *a: SimpleNamespace(image_paths=(), manifest_path=job_dir / 'manifest.json'))
    monkeypatch.setattr(source_identifiers, 'snapshot_sources', lambda *a: {})
    monkeypatch.setattr(source_identifiers, 'save_catalog', lambda *a: None)
    monkeypatch.setattr(source_identifiers, 'check_identifiers', lambda *a: {'issues': []})
    monkeypatch.setattr(workbench_bootstrap, 'prepare_operator_inputs', lambda *a, **k: None)
    monkeypatch.setattr(runner.OdooCredentials, 'from_file', lambda *a, **k: object())
    native = Client()
    if failed_refresh:
        def failed(*args):
            native.calls.append(('eisledger.accounting.workbench', 'settle', [], {}))
            raise RuntimeError('Synthetic generator failure')
        native.execute_kw = failed
    monkeypatch.setattr(runner, 'OdooClient', lambda *a, **k: native)
    monkeypatch.setattr(runner, '_final_validation_feedback', lambda *a: [])
    monkeypatch.setattr(runner, '_validate_final_with_repair', lambda p: json.loads(p.read_text()))
    monkeypatch.setenv('EISLEDGER_ACCOUNTING_STRATEGY', 'solo')
    def run(directory, workspace, prompt, builder, **options):
        value = example_result(); value['status'] = 'bookkeeping_in_progress'
        case = value['filing_preparations'][0]
        case.update(state='needs_input', artifacts=[], checks=[], purpose='draft')
        result_file = workspace / 'internal' / 'result.json'; result_file.parent.mkdir()
        raw = json.dumps(value).encode(); result_file.write_bytes(raw)
        final = directory / 'codex-final.json'
        final.write_text(json.dumps({'schema_version': 1, 'result_path': 'internal/result.json', 'sha256': hashlib.sha256(raw).hexdigest()}))
        assert not options['validation_feedback'](final)
        assert not (directory / 'automatic-report-refresh.json').exists()
        assert not list(workspace.glob('reports/**/*.pdf'))
        return final
    monkeypatch.setattr(codex_workflow, 'run_workflow', run)
    result = runner._run_codex_job(example_job(), job_dir / 'job.json', workspace, {'company': 'Synthetic fixture'})
    assert result['summary']['agent_runtime'] == 'codex-cli'
    assert sum(call[1] == 'settle' for call in native.calls) == 1
    refresh = json.loads((job_dir / 'automatic-report-refresh.json').read_text())
    assert refresh['model_review_requested'] is False
    assert refresh['state'] == ('partial' if failed_refresh else 'refreshed')
    assert bool(list(workspace.glob('reports/**/*.pdf'))) is not failed_refresh
    if not failed_refresh:
        assert len(result['filing_preparations'][0]['artifacts']) == 2


def test_refresh_preserves_external_observation_without_duplicate_draft_case(tmp_path):
    from eisledger.filing_preparation import validated_preparations
    client = Client()
    result = {'filing_preparations': []}
    refresh_reports(client, tmp_path, 'job_one', result)
    external = {'state': 'client_reported_submitted', 'authority': None,
        'reference': 'SYNTHETIC reported submission', 'evidence': [
            {'path': 'internal/client-filing-fact.txt', 'sha256': 'a' * 64}]}
    result['filing_preparations'][0]['external_evidence'] = [external]
    result['filing_preparations'][0]['artifacts'][0]['generator_version'] = 'previous-native-version'
    refresh_reports(client, tmp_path, 'job_one', result)
    case, = validated_preparations(result)
    assert case.external_evidence[0].model_dump() == external
    assert len(case.artifacts) == 2 and case.purpose == 'draft'
    assert case.state != 'prepared'


def test_export_transient_failure_retries_only_same_native_reads(tmp_path):
    client = Client(); original = client.execute_kw; calls = []
    def transient(model, method, args, kwargs):
        calls.append((model, method, args, kwargs))
        if model == 'ir.attachment' and len([c for c in calls if c[0] == model]) == 1:
            raise RuntimeError('Transient transport error')
        return original(model, method, args, kwargs)
    client.execute_kw = transient
    result = assessment(); refreshed, feedback = refresh_reports(client, tmp_path, 'job_retry', result)
    assert refreshed['state'] == 'refreshed' and not feedback
    assert sum(c[1] == 'settle' for c in calls) == 1
    assert all(c[1] in {'settle', 'read'} for c in calls)
    assert len(result['filing_preparations'][0]['artifacts']) == 2


def test_renderer_retry_uses_same_snapshot_without_recalculating(tmp_path):
    client = Client(); original = client.execute_kw
    draft = client.reports[0]['working_draft']
    pdf_id, pdf_sha = draft.pop('pdf_attachment_id'), draft.pop('pdf_sha256')
    draft['render_blocker'] = {'reason': 'native_working_pdf_unavailable'}
    calls = []
    def retry(model, method, args, kwargs):
        calls.append(method)
        if method == 'retry_working_pdf':
            report = deepcopy(client.reports[0]); target = report['working_draft']
            target.pop('render_blocker'); target.update(pdf_attachment_id=pdf_id, pdf_sha256=pdf_sha)
            return [report]
        return original(model, method, args, kwargs)
    client.execute_kw = retry
    result = assessment(); refreshed, feedback = refresh_reports(client, tmp_path, 'job_render_retry', result)
    assert refreshed['render_retries'] == [{'tracker_id': 7, 'state': 'recovered'}]
    assert refreshed['delivery_failures'] == [] and not feedback
    assert calls.count('settle') == 1 and calls.count('retry_working_pdf') == 1
