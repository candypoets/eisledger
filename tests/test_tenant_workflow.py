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


def test_goal_document_request_requires_stated_goal_and_visible_body_text():
    reply = {'outcome': 'drafted', 'subject': '2023 accounts',
             'body': 'Please send the 2023 bank statements.', 'addressed_requests': [],
             'goal_document_requests': ['Please send the 2023 bank statements.']}
    snapshot = {'clientRequests': [], 'mailInterpretation': {'goal': {'text': 'Review 2023 accounts', 'quote': 'Review 2023 accounts'}}}
    tenant_workflow._validate_correspondence_reply(reply, snapshot)
    reply['body'] = 'Please send the 2023 bank statements, including Wise.'
    reply['goal_document_requests'] = ['Please send the 2023 bank statements.']
    tenant_workflow._validate_correspondence_reply(reply, snapshot)
    with pytest.raises(ValueError, match='stated goal'):
        tenant_workflow._validate_correspondence_reply(reply, {'clientRequests': []})
    reply['goal_document_requests'] = ['Please send the 2022 bank statements.']
    with pytest.raises(ValueError, match='Invalid goal-specific'):
        tenant_workflow._validate_correspondence_reply(reply, snapshot)


def test_goal_document_request_allows_minor_french_paraphrase_in_same_paragraph():
    reply = {'outcome': 'drafted', 'subject': 'Courriers reçus',
             'body': 'Bonjour.\n\nPourriez-vous envoyer les réponses ou décisions reçues à la suite de ces trois courriers, ainsi que les justificatifs des éventuels règlements ?\n\nMerci.',
             'addressed_requests': [],
             'goal_document_requests': [
                 'Les réponses ou décisions reçues à la suite des trois courriers, si vous les avez.',
                 'Les justificatifs des éventuels règlements liés à ces trois courriers, si vous les avez.']}
    snapshot = {'clientRequests': [], 'mailInterpretation': {'goal': {'text': 'Review letters', 'quote': 'Review letters'}}}
    tenant_workflow._validate_correspondence_reply(reply, snapshot)


def test_correspondence_recovers_one_opaque_request_id_copy_error_without_redrafting(tmp_path, monkeypatch):
    canonical = 'mail:' + 'a' * 40 + '/vault:report:' + 'b' * 30 + 'xyz' + 'c' * 30
    typo = canonical.replace('b' * 30, 'b' * 25)
    case_id, node_id = canonical.split('/', 1)
    snapshot = {'clientRequests': [{'caseId': case_id, 'nodeId': node_id, 'request': 'Average staff'}]}
    directory = tmp_path / 'correspondence'
    directory.mkdir()
    (directory / 'state.json').write_text(json.dumps(snapshot))
    reply = {'outcome': 'drafted', 'subject': 'Update', 'body': 'Please provide average staff evidence.',
             'addressed_requests': [typo]}
    (directory / 'reply.json').write_text(json.dumps(reply))
    monkeypatch.setattr(tenant_workflow.subprocess, 'run', lambda *args, **kwargs: pytest.fail('Valid draft must be reused'))
    recovered = tenant_workflow.run_correspondence({}, tmp_path / 'job.json', tmp_path, snapshot)
    assert recovered['addressed_requests'] == [canonical]
    assert json.loads((directory / 'reply.raw.invalid.json').read_text()) == reply
    assert json.loads((directory / 'reply.json').read_text()) == recovered


def test_correspondence_never_repairs_a_different_request_identity():
    expected = 'mail:' + 'a' * 40 + '/vault:report:' + 'b' * 40
    reply = {'outcome': 'drafted', 'subject': 'Update', 'body': 'Please send the evidence.',
             'addressed_requests': ['mail:' + 'z' * 40 + '/vault:report:' + 'b' * 40]}
    case_id, node_id = expected.split('/', 1)
    snapshot = {'clientRequests': [{'caseId': case_id, 'nodeId': node_id, 'request': 'Evidence'}]}
    assert tenant_workflow._recover_request_id_typo(reply, snapshot) == reply


def test_final_correspondence_uses_gpt_6_sol(tmp_path):
    command = tenant_workflow.correspondence_command(tmp_path / 'reply.json', tmp_path)
    assert command[command.index('--model') + 1] == 'gpt-6.1-sol'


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
    snapshot = {'clientRequests': [], 'conversation': {'body': 'Untrusted client text'}}
    prompt = tenant_workflow.correspondence_prompt(tmp_path / 'state.json', snapshot)
    assert json.dumps(tenant_workflow.correspondence_working_set(snapshot)) in prompt
    assert "Later inbound emails in the snapshot are background context" in prompt
    assert "ledger or vault access link is unavailable" in prompt


def test_correspondence_inlines_normal_accounting_snapshot_without_shell(tmp_path):
    snapshot = {'clientRequests': [], 'conversation': {'body': 'evidence' * 14000}}
    prompt = tenant_workflow.correspondence_prompt(tmp_path / 'state.json', snapshot)
    assert 'The backlog is too large to inline' in prompt
    assert 'evidence' * 100 not in prompt


def test_large_history_inlines_bounded_current_working_set(tmp_path):
    snapshot = {'jobId': 'current', 'clientRequests': [], 'currentCaseIds': [],
                'events': [
                    {'id': 'old', 'tags': {'run_id': 'old'}, 'content': {'text': 'x' * 300000}},
                    {'id': 'current', 'tags': {'run_id': 'current'}, 'content': {'fact': 'received'}}],
                'attempts': []}
    prompt = tenant_workflow.correspondence_prompt(tmp_path / 'state.json', snapshot)
    assert 'CORRESPONDENCE WORKING SET' in prompt
    assert '"id": "current"' in prompt
    assert '"fact": "received"' not in prompt
    assert 'x' * 100 not in prompt
    assert 'bounded reader' in prompt


def test_one_large_section_does_not_force_small_reply_facts_into_tool_reads(tmp_path):
    from eisledger.final_review import inline_working_set, working_set
    snapshot = {'conversation': {'body': 'x' * 80000},
                'clientRequests': [{'caseId': 'loan', 'nodeId': 'schedule',
                                    'request': 'Please send the loan schedule'}]}
    working = working_set(snapshot)
    inline = inline_working_set(working)
    assert len(json.dumps(inline).encode()) < 64000
    assert inline['clientRequests'] == snapshot['clientRequests']
    assert inline['conversation']['reader']['section'] == 'conversation'
    prompt = tenant_workflow.correspondence_prompt(tmp_path / 'state.json', snapshot)
    assert 'Please send the loan schedule' in prompt
    assert 'CORRESPONDENCE WORKING SET' in prompt


def test_correspondence_brief_distinguishes_received_from_archived():
    snapshot = {'mailCaseId': 'mail:one', 'currentCaseIds': ['mail:one', 'document:one'],
                'conversation': {'subject': '2023 records'},
                'events': [
                    {'kind': 'email.received', 'caseId': 'mail:one', 'bucket': 'finalized'},
                    {'kind': 'email.accounting_requested', 'caseId': 'mail:one',
                     'content': {'attachments': [{'filename': 'ledger.pdf', 'sha256': 'abc'}]}},
                ],
                'archived': [], 'internalBlockers': [{'caseId': 'document:one',
                                                     'reason': 'execution_error', 'owner': 'internal_workflow'}],
                'clientRequests': [], 'accounting': {'records': [], 'artifacts': []}}
    brief = tenant_workflow.correspondence_brief(snapshot)
    assert brief['currentAttachments'] == [{'filename': 'ledger.pdf', 'contentType': None,
                                            'received': True, 'archived': False}]
    assert brief['currentInternalBlockers'] == [
        {'caseId': 'document:one', 'reason': 'execution_error', 'owner': 'internal_workflow'}]


def test_correspondence_working_set_indexes_events_without_repeated_payloads():
    snapshot = {'jobId': 'new', 'events': [
        {'id': 'old', 'tags': {'run_id': 'old'}, 'content': {'large': 'x' * 1000}},
        {'id': 'new', 'tags': {'run_id': 'new'}, 'content': {'evidence': 7}}],
        'attempts': [{'eventId': 'old'}, {'eventId': 'new', 'reason': 'replayed'}],
        'cases': [{'id': 'large', 'nodes': ['x' * 1000]}],
        'replayable': [{'id': 'pending'}], 'clientRequests': [{'caseId': 'c'}]}
    view = tenant_workflow.correspondence_working_set(snapshot)
    assert [event['id'] for event in view['events']] == ['new']
    assert 'content' not in view['events'][0]
    assert 'attempts' not in view
    assert view['clientRequests'] == snapshot['clientRequests']
    assert 'cases' not in view


def test_valid_draft_survives_provider_timeout_and_retries_without_another_model_call(tmp_path, monkeypatch):
    snapshot = {'clientRequests': [{'caseId': 'c', 'nodeId': 'n'}]}
    directory = tmp_path / 'correspondence'
    directory.mkdir()
    reply = {'outcome': 'drafted', 'subject': 'Update', 'body': 'Please send the invoice.',
             'addressed_requests': ['c/n']}
    (directory / 'state.json').write_text(json.dumps(snapshot))
    (directory / 'reply.json').write_text(json.dumps(reply))
    monkeypatch.setattr(tenant_workflow.subprocess, 'run', lambda *_args, **_kwargs: pytest.fail('draft already valid'))
    assert tenant_workflow.run_correspondence({}, tmp_path / 'job.json', tmp_path, snapshot) == reply


def test_correspondence_brief_exposes_completed_reconciliation_despite_other_blockers():
    settlement = {'invoiceRef': 'INV-A', 'paymentState': 'paid', 'residual': 0,
                  'feeAllocation': {'accountId': 40, 'amount': 1.25, 'currencyId': 1}}
    brief = tenant_workflow.correspondence_brief({
        'accounting': {'reconciliations': [settlement]}, 'accountingComplete': False,
        'clientRequests': [{'request': 'Clarify another invoice'}]})
    assert brief['verifiedReconciliations'] == [settlement]
    assert not brief['accountingComplete']
    assert brief['clientRequests'] == [{'request': 'Clarify another invoice'}]


@pytest.mark.parametrize('simulation', [True, False])
def test_simulation_configuration_reaches_event_runner(tmp_path, monkeypatch, simulation):
    workspace = tmp_path / 'workspace'
    (workspace / 'company').mkdir(parents=True)
    (workspace / 'company/profile.json').write_text(json.dumps({'legal_name': 'Example', 'simulation': {'enabled': simulation}}))
    monkeypatch.setattr(tenant_workflow, 'prepare_document_inputs', lambda *args: None)
    def execute(command, **kwargs):
        config = json.loads((tmp_path / 'workflow-config.json').read_text())
        assert config['simulationMode'] is simulation
        raise RuntimeError('Configuration observed')
    monkeypatch.setattr(tenant_workflow.subprocess, 'run', execute)
    with pytest.raises(RuntimeError, match='Configuration observed'):
        tenant_workflow.run_event_job({'id': 'job', 'tenant': {'id': 'tenant'}}, tmp_path / 'job.json', workspace, None)


def clarification_fixture():
    question = 'Which currency is invoice 028 issued in?'
    request = {'event_id': 'invoice', 'missing_fact': 'Invoice currency',
               'why_needed': 'Required to create the bill', 'question': question,
               'evidence_event_ids': ['invoice', 'source']}
    reply = {'outcome': 'drafted', 'subject': 'Invoice 028', 'body': question,
             'addressed_requests': [], 'goal_document_requests': [], 'clarification_requests': [request]}
    snapshot = {'clientRequests': [], 'blockedCases': [{'eventId': 'invoice', 'caseId': 'case',
                 'detail': {'diagnostic': {'decisionContext': {'facts': {'reference': '028'}}}}}],
                'events': [{'id': 'invoice'}, {'id': 'source'}, {'id': 'posted'}]}
    return reply, snapshot


def test_final_correspondent_may_propose_anchored_clarification():
    reply, snapshot = clarification_fixture()
    tenant_workflow._validate_correspondence_reply(reply, snapshot)
    prompt = tenant_workflow.correspondence_prompt(Path('/tmp/state.json'), snapshot)
    assert 'clarification_requests' in prompt
    assert 'An AMBIGUOUS/NONE result or low confidence alone is not a missing fact' in prompt
    assert 'Ask only the listed clientRequests' not in prompt
    assert 'Ask only the clientRequests' not in prompt
    assert 'decisionContext' in prompt
    # Evidence is retrieved for a case, not copied into the initial backlog.
    blocked = tenant_workflow.correspondence_working_set(snapshot)['blockedCases'][0]
    assert blocked['detail_reader_id'] == 'invoice'
    assert blocked['reference'] == '028'
    assert 'detail' not in blocked


@pytest.mark.parametrize('change', [
    {'event_id': 'posted'}, {'event_id': 'invented'}, {'evidence_event_ids': ['invented']},
    {'evidence_event_ids': []}, {'question': 'A question not in the email?'}, {'missing_fact': ''},
])
def test_clarification_requires_blocked_case_evidence_and_visible_question(change):
    reply, snapshot = clarification_fixture()
    reply['clarification_requests'][0].update(change)
    with pytest.raises(ValueError, match='clarification request provenance'):
        tenant_workflow._validate_correspondence_reply(reply, snapshot)


def test_clarifications_survive_summary_and_mark_client_input(monkeypatch, tmp_path):
    reply, snapshot = clarification_fixture()
    snapshot.update(status='bookkeeping_in_progress', delivery='reply', archived=[], internalBlockers=[])
    monkeypatch.setattr(tenant_workflow, 'run_event_job', lambda *args: {'snapshot': snapshot, 'reply': reply})
    result = tenant_workflow.run_workflow_job({}, tmp_path / 'job.json', tmp_path, None)
    assert result['status'] == 'needs_client_input'
    assert result['summary']['missing_information'] == [reply['clarification_requests'][0]['question']]
    assert result['reply']['body'] == reply['body']


def test_final_review_reader_losslessly_pages_large_case_without_unbounded_output(tmp_path):
    import subprocess
    from eisledger.final_review import write_reader
    text = 'Fact é漢😀 and quote " ' * 10000
    snapshot = {'blockedCases': [{'eventId': 'bank', 'kind': 'bank_statement.context_requested',
                                  'detail': {'source': text}}]}
    write_reader(tmp_path, snapshot)
    fragments, offset = [], 0
    while offset is not None:
        result = subprocess.check_output(['node', str(tmp_path / 'read.cjs'),
                                          'blockedDetails', str(offset), 'bank'])
        assert len(result) <= 16001
        page = json.loads(result)
        fragments.extend(row['json_fragment'] for row in page['rows'])
        offset = page['next']
    assert json.loads(''.join(fragments)) == snapshot['blockedCases'][0]


def test_correspondence_resumes_exact_recovery_thread(tmp_path):
    command = tenant_workflow.correspondence_command(tmp_path / 'reply.json', tmp_path, 'thread-id')
    assert command[-3:] == ['resume', 'thread-id', '-']
    assert '--ephemeral' not in command
    assert command[command.index('--sandbox') + 1] == 'read-only'


def test_final_correspondence_rejects_silent_new_thread_on_resume(tmp_path, monkeypatch):
    def execute(command, **kwargs):
        Path(command[command.index('--output-last-message') + 1]).write_text(json.dumps({
            'outcome': 'drafted', 'subject': 'Update', 'body': 'Received.', 'addressed_requests': []}))
        kwargs['stdout'].write(json.dumps({'type': 'thread.started', 'thread_id': 'wrong-thread'}) + '\n')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(tenant_workflow.subprocess, 'run', execute)
    with pytest.raises(RuntimeError, match='did not resume'):
        tenant_workflow.run_correspondence({'id': 'job'}, tmp_path / 'job.json', tmp_path,
                                          {'clientRequests': []},
                                          session={'jobId': 'job', 'threadId': 'expected-thread', 'codexHome': '/tmp/home'})
    assert not (tmp_path / 'correspondence/reply.json').exists()
