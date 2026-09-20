import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from eisledger import tenant_workflow
from eisledger.runtime import LocalAgentRuntime
from eisledger.service import EisledgerService
from test_service import settings, mail


def test_python_runner_calls_workflow_before_one_correspondent(monkeypatch, tmp_path):
    order = []
    state = {'status': 'bookkeeping_in_progress', 'delivery': 'reply', 'clientRequests': [],
             'archived': [], 'internalBlockers': [{'owner': 'internal_workflow', 'reason': 'unsupported', 'caseId': 'c', 'nodeId': 'n'}]}
    def machine(*args):
        order.append('state-machine')
        return state
    def correspondent(*args):
        assert order == ['state-machine']
        order.append('correspondent')
        return {'subject': 'Update', 'body': 'Your documents remain under review.', 'addressed_requests': []}
    monkeypatch.setattr(tenant_workflow, 'run_state_machine', machine)
    monkeypatch.setattr(tenant_workflow, 'run_correspondence', correspondent)
    monkeypatch.setattr(tenant_workflow, '_retain_correspondence', lambda *args: None)
    result = tenant_workflow.run_workflow_job({}, tmp_path / 'job.json', tmp_path, None)
    assert order == ['state-machine', 'correspondent']
    assert result['status'] == state['status']
    assert result['summary']['odoo_records'] == []
    assert result['summary']['missing_information'] == []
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
    monkeypatch.setattr(tenant_workflow, 'run_state_machine', lambda *args: state)
    monkeypatch.setattr(tenant_workflow, 'run_correspondence', lambda *args: {
        'subject': 'Payroll', 'body': 'Your payslip has been prepared.', 'addressed_requests': []})
    monkeypatch.setattr(tenant_workflow, '_retain_correspondence', lambda *args: None)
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


def test_correspondence_draft_rejects_changed_persistent_state(tmp_path):
    path = tmp_path / 'internal/workflows/registry.sqlite'
    path.parent.mkdir(parents=True)
    with sqlite3.connect(path) as db:
        db.executescript((tenant_workflow.ROOT / 'packages/workflow-runtime/schema.sql').read_text())
        db.execute("INSERT INTO cases VALUES ('mail','mail-intake','1','{}',2,'today')")
    snapshot = {'mailCaseId': 'mail', 'jobId': 'job', 'clientRequests': [], 'cases': [{'id': 'mail', 'revision': 1}]}
    reply = {'subject': 'Hello', 'body': 'Update', 'addressed_requests': []}
    with pytest.raises(ValueError, match='state changed'):
        tenant_workflow._retain_correspondence(tmp_path, snapshot, reply)
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT COUNT(*) FROM events').fetchone()[0] == 0
    snapshot['cases'][0]['revision'] = 2
    tenant_workflow._retain_correspondence(tmp_path, snapshot, reply)
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT type FROM events').fetchone()[0] == 'correspondence_drafted'
