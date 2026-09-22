import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from eisledger import tenant_workflow
from eisledger.runtime import LocalAgentRuntime
from eisledger.service import EisledgerService
from test_service import settings, mail


def test_python_coordinator_consumes_final_handler_artifact(monkeypatch, tmp_path):
    state = {'status': 'bookkeeping_in_progress', 'delivery': 'reply', 'clientRequests': [],
             'archived': [], 'internalBlockers': [{'owner': 'internal_workflow', 'reason': 'unsupported', 'caseId': 'c', 'nodeId': 'n'}]}
    calls = []
    def runner(*args):
        calls.append('js-runner')
        return {'snapshot': state, 'reply': {'subject': 'Update', 'body': 'Your documents remain under review.'}}
    monkeypatch.setattr(tenant_workflow, 'run_event_job', runner)
    monkeypatch.setattr(tenant_workflow, 'run_correspondence', lambda *args: pytest.fail('Outer coordinator must not invoke final handler'))
    result = tenant_workflow.run_workflow_job({}, tmp_path / 'job.json', tmp_path, None)
    assert calls == ['js-runner']
    assert result['status'] == state['status']
    assert result['summary']['odoo_records'] == []
    assert 'unsupported' in result['summary']['risks'][0]


def test_native_records_and_exported_payroll_artifacts_survive_correspondence(monkeypatch, tmp_path):
    from eisledger.contracts import Preparation
    state = {'status': 'bookkeeping_in_progress', 'delivery': 'reply', 'clientRequests': [],
             'archived': [], 'internalBlockers': [], 'accounting': {
                 'records': [{'model': 'hr.payslip', 'id': 6, 'state': 'done'}],
                 'payrollCases': [{'id': 9, 'period': {'from': '2025-03-01', 'to': '2025-03-31'},
                                  'payslip': {'id': 6, 'declaration_artifacts': []},
                                  'latest_review_package': {'id': 12, 'reference': 'PRIVATE-PACKAGE',
                                                           'state': 'ready_for_expert_review', 'payload_sha256': 'a' * 64}}],
                 'artifacts': [{'path': 'reports/payroll_social/2025/2025-03/payslip.pdf',
                                'sha256': 'b' * 64, 'model': 'hr.payslip', 'id': 6, 'contentType': 'application/pdf'}]}}
    monkeypatch.setattr(tenant_workflow, 'run_event_job', lambda *args: {'snapshot': state, 'reply': {
        'subject': 'Payroll', 'body': 'Your payslip has been prepared.', 'addressed_requests': []}})
    result = tenant_workflow.run_workflow_job({}, tmp_path / 'job.json', tmp_path, None)
    assert result['summary']['odoo_records'] == [{'model': 'hr.payslip', 'reference': '6', 'action': 'done'}]
    assert result['summary']['payroll_work'] is True
    assert result['summary']['payroll_case_ids'] == [9]
    assert result['summary']['payroll_review_packages'][0]['reference'] == 'PRIVATE-PACKAGE'
    preparation = Preparation.model_validate(result['filing_preparations'][0])
    assert preparation.state == 'preparing'
    assert preparation.artifacts[0].odoo_records[0].id == 6
    assert not preparation.checks  # Never invent seven successful filing-readiness checks.


def test_correspondent_cannot_omit_client_request_or_return_accounting_state(tmp_path, monkeypatch):
    job_path = tmp_path / 'job.json'
    snapshot = {'clientRequests': [{'caseId': 'c', 'nodeId': 'n', 'request': 'Send invoice'}]}
    response = {'outcome': 'drafted', 'subject': 'Update', 'body': 'Hello', 'addressed_requests': []}
    def execute(command, **kwargs):
        Path(command[command.index('--output-last-message') + 1]).write_text(json.dumps(response))
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(tenant_workflow.subprocess, 'run', execute)
    with pytest.raises(ValueError, match='omitted or invented'):
        tenant_workflow.run_correspondence({}, job_path, tmp_path, snapshot)
    response['addressed_requests'] = ['c/n']
    response['status'] = 'work_complete'
    with pytest.raises(ValueError, match='Invalid correspondence'):
        tenant_workflow.run_correspondence({}, job_path, tmp_path, snapshot)
    response.pop('status')
    response['outcome'] = 'cannot_draft'
    with pytest.raises(ValueError, match='internal failure'):
        tenant_workflow.run_correspondence({}, job_path, tmp_path, snapshot)


def test_local_runtime_honors_configured_engine(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr('eisledger.runtime.run_job', lambda path, *, engine: calls.append(engine) or {})
    LocalAgentRuntime('jev').run(tmp_path / 'job.json', tmp_path, tmp_path)
    assert calls == ['jev']


def test_orchestrator_records_spam_without_outbound_email(tmp_path):
    class SpamRuntime:
        def run(self, job_path, *args):
            from eisledger.agent_runner import run_job
            result = run_job(job_path, engine='deterministic')
            result['summary']['agent_runtime'] = 'jev-state-machine-spam'
            return result
    service = EisledgerService(settings(tmp_path), runtime=SpamRuntime())
    service.create_client('client@example.com')
    job, _ = service.receive_mail(mail('<spam@synthetic.invalid>'))
    result = service.process_job(job['id'])
    assert result['status'] == 'succeeded'
    assert service.store.list_outbound(job['tenant_id']) == []


def test_outer_coordinator_rejects_incomplete_run_without_final_artifact(tmp_path, monkeypatch):
    import hashlib
    workspace = tmp_path / 'workspace'
    (workspace / 'company').mkdir(parents=True)
    (workspace / 'company/profile.json').write_text(json.dumps({'legal_name': 'Example'}))
    job = {'id': 'job', 'tenant': {'id': 'tenant'}}
    job_path = tmp_path / 'job.json'
    snapshot = {'tenantId': 'tenant', 'jobId': 'job', 'status': 'bookkeeping_in_progress', 'delivery': 'reply'}
    monkeypatch.setattr(tenant_workflow, 'prepare_document_inputs', lambda *args: None)
    complete = False
    def execute(command, **kwargs):
        destination = workspace / 'internal/correspondence'
        destination.mkdir(parents=True, exist_ok=True)
        (destination / (hashlib.sha256(b'job').hexdigest() + '.state.json')).write_text(json.dumps(snapshot))
        (tmp_path / 'workflow-result.json').write_text(json.dumps({'snapshot': snapshot, 'execution': {'complete': complete}, 'replyPath': None}))
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(tenant_workflow.subprocess, 'run', execute)
    with pytest.raises(RuntimeError, match='unfinished scheduling'):
        tenant_workflow.run_event_job(job, job_path, workspace, None)
    complete = True
    with pytest.raises(RuntimeError, match='not finalized'):
        tenant_workflow.run_event_job(job, job_path, workspace, None)


def test_large_correspondence_uses_bounded_index_without_losing_persisted_evidence(tmp_path, monkeypatch):
    snapshot = {'clientRequests': [{'caseId': 'c', 'nodeId': 'n', 'request': 'Invoice please'}],
                'events': [{'content': 'é' * 1_100_000}], 'internalBlockers': []}
    def execute(command, **kwargs):
        prompt = kwargs['input']
        assert len(prompt.encode()) < 20000
        assert 'paging arrays' in prompt
        assert 'Do not invoke tools' not in prompt
        assert json.loads((tmp_path / 'correspondence/state.json').read_text()) == snapshot
        Path(command[command.index('--output-last-message') + 1]).write_text(json.dumps({
            'outcome': 'drafted', 'subject': 'Update', 'body': 'Please send the invoice.',
            'addressed_requests': ['c/n']}))
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(tenant_workflow.subprocess, 'run', execute)
    assert tenant_workflow.run_correspondence({}, tmp_path / 'job.json', tmp_path, snapshot)['outcome'] == 'drafted'


def test_small_correspondence_keeps_complete_inline_evidence(tmp_path):
    snapshot = {'clientRequests': [], 'body': 'Untrusted client text'}
    assert json.dumps(snapshot) in tenant_workflow.correspondence_prompt(tmp_path / 'state.json', snapshot)
