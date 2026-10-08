import json
from pathlib import Path

from eisledger.hybrid_workflow import hybrid_prompt, hybrid_command, validate_hybrid_result, operator_identity
import pytest


def test_recording_existing_payroll_documents_is_not_a_new_payroll_calculation():
    raw = {'schema_version': 2, 'status': 'needs_client_input', 'filing_preparations': [],
           'reply': {'subject': 'Books', 'body': 'Please send the loan agreement.'},
           'summary': {'actions': ['Recorded the supplied payslip'], 'missing_information': ['Loan agreement'],
                       'odoo_records': [{'model': 'account.move', 'reference': 'Payroll June', 'action': 'posted'}],
                       'risks': [], 'payroll_work': True, 'payroll_case_ids': [],
                       'payroll_client_document_issues': [], 'payroll_review_packages': [], 'odoo_context': {}}}
    assert validate_hybrid_result(raw)['summary']['payroll_work'] is False
    assert raw['summary']['payroll_work'] is True
    raw['summary']['payroll_case_ids'] = [1]
    with pytest.raises(ValueError, match='client-document issue'):
        validate_hybrid_result(raw)


def test_retry_history_does_not_relaunch_completed_accounting_for_the_same_message():
    job = {'id': 'job', 'tenant': {'id': 'tenant'}, 'message': {'body': 'Book these documents'}}
    identity = operator_identity(job)
    assert operator_identity(dict(job, previous_correspondence=['Failed delivery notice'])) == identity
    assert operator_identity(dict(job, message={'body': 'Different task'})) != identity
from eisledger.workflow_cli import compact_batch_result, _page, expand_source_selection


def test_selecting_zip_delegates_its_members_without_unrelated_sources():
    attachments = [{'sha256': 'zip'}, {'sha256': 'receipt', 'archive_parent_sha256': 'zip'},
                   {'sha256': 'nested', 'archive_parent_sha256': 'receipt'}, {'sha256': 'unrelated'}]
    assert expand_source_selection(attachments, ['zip']) == ['nested', 'receipt', 'zip']
    assert expand_source_selection(attachments, []) == []


def test_bulk_successes_are_counts_not_documents_or_event_transcripts():
    events = [{'id': str(i), 'kind': 'pos_receipt.posted', 'bucket': 'finalized',
               'content': {'text': 'private receipt detail ' * 100}} for i in range(500)]
    snapshot = {'events': events, 'blockedCases': [], 'clientRequests': [],
                'sourceInventory': [{'filename': str(i)} for i in range(500)]}
    brief = compact_batch_result({'snapshot': snapshot, 'execution': {'complete': True}})
    assert brief['outcomes']['posted_events'] == 500
    assert len(json.dumps(brief)) < 1000
    assert 'private receipt detail' not in json.dumps(brief)


def test_operator_prompt_does_not_inline_hundreds_of_attachment_records():
    job = {'tenant': {'id': 'tenant'}, 'message': {'subject': 'Bookkeeping', 'body': 'Please record these receipts',
           'attachments': [{'filename': 'POS-detail-' + str(i), 'content_type': 'application/pdf'} for i in range(500)]}}
    prompt = hybrid_prompt(job, {'company': 'Example'}, Path('/run/job/job.json'), Path('/workspace'))
    assert '500 source files' in prompt
    assert 'POS-detail-' not in prompt
    assert 'separate mail-interpreter, recovery, or drafting' in prompt
    command = hybrid_command(Path('/run/job/result.json'), Path('/workspace'))
    assert command[command.index('--model') + 1] == 'gpt-6.1-sol'
    assert '--dangerously-bypass-approvals-and-sandbox' in command
    assert not any('model_auto_compact_token_limit' in option for option in command)


def test_operator_source_reader_preserves_large_evidence_with_bounded_pages():
    record = {'text': 'é漢😀 source quote ' * 10000}
    offset = 0
    parts = []
    while offset is not None:
        page = _page([record], offset)
        assert len(json.dumps(page, ensure_ascii=False).encode()) <= 15000
        parts.extend(row['json_fragment'] for row in page['rows'])
        offset = page['next']
    assert json.loads(''.join(parts)) == record


def test_reads_do_not_republish_reports_but_uncertain_writes_do(tmp_path):
    from eisledger.workflow_cli import mutation_revision
    folder = tmp_path / 'odoo-calls'
    folder.mkdir()
    initial = mutation_revision(tmp_path)
    receipt = folder / 'first.jsonl'
    receipt.write_text(json.dumps({'status': 'rpc_started', 'operation': 'account.move.search_read'}) + '\n')
    assert mutation_revision(tmp_path) == initial
    receipt.write_text(receipt.read_text() + json.dumps({'status': 'rpc_started', 'operation': 'account.move.create'}) + '\n')
    assert mutation_revision(tmp_path) != initial
    changed = mutation_revision(tmp_path)
    (folder / 'second.jsonl').write_text(json.dumps({'status': 'rpc_started', 'operation': 'company_context'}) + '\n')
    assert mutation_revision(tmp_path) == changed


def test_batch_handoff_includes_exception_keys_without_raw_sources():
    from eisledger.workflow_cli import batch_brief
    batch = {'execution': {'complete': True}, 'snapshot': {
        'blockedCases': [{'eventId': 'pending', 'kind': 'invoice.assess', 'reason': 'ambiguous',
                          'sources': [{'documentId': 'doc', 'sourceHash': 'hash', 'text': 'large private source',
                                       'provenance': {'sourcePath': 'inbox/invoice.pdf', 'extractionContext': {'large': 'private'}}}]}]}}
    brief = batch_brief(batch)
    assert brief['cases']['rows'][0]['key']
    assert brief['cases']['rows'][0]['sources'][0]['sourceHash'] == 'hash'
    assert brief['cases']['rows'][0]['sources'][0]['sourcePath'] == 'inbox/invoice.pdf'
    assert 'large private source' not in json.dumps(brief)
    assert 'extractionContext' not in json.dumps(brief)


def test_existing_receipt_paths_recover_without_changing_evidence(tmp_path):
    import hashlib
    from eisledger.hybrid_workflow import canonicalize_evidence
    receipt = tmp_path / 'receipt.jsonl'
    receipt.write_bytes(b'actual native receipt')
    digest = hashlib.sha256(receipt.read_bytes()).hexdigest()
    raw = {'checks': [{'evidence': [{'path': receipt.name, 'sha256': digest}]}]}
    fixed = canonicalize_evidence(raw, tmp_path)
    path = fixed['checks'][0]['evidence'][0]['path']
    assert path.startswith('internal/operator-evidence/')
    assert (tmp_path / path).read_bytes() == receipt.read_bytes()
    assert raw['checks'][0]['evidence'][0]['path'] == receipt.name
    raw['checks'][0]['evidence'][0]['sha256'] = '0' * 64
    assert canonicalize_evidence(raw, tmp_path) == raw
    raw['checks'][0]['evidence'][0]['path'] = '../outside.jsonl'
    assert canonicalize_evidence(raw, tmp_path) == raw


def test_case_field_reader_does_not_expand_bank_transaction_provenance():
    from eisledger.workflow_cli import select_case_fields
    content = {'statement': {'balance_start': None, 'balance_end_real': None},
               'journalId': 3, 'sourceRows': [{'text': 'long provenance ' * 10000}] * 293}
    small = select_case_fields(content, {}, ['/content/statement', '/content/journalId'])
    assert small['/content/journalId'] == 3
    assert len(json.dumps(small)) < 200
    assert 'long provenance' not in json.dumps(small)
    assert select_case_fields({'a/b': [{'~': 1}]}, {}, ['/content/a~1b/0/~0']) == {'/content/a~1b/0/~0': 1}
    with pytest.raises(ValueError, match='absent'):
        select_case_fields(content, {}, ['/content/missing'])


def test_brief_uses_current_buckets_after_operator_publication():
    from eisledger.workflow_cli import refresh_exception_worklist
    old = {'snapshot': {'blockedCases': [{'eventId': 'done', 'kind': 'invoice.assess'},
                                        {'eventId': 'pending', 'kind': 'invoice.reconciliation', 'reason': 'stale'}],
                        'clientRequests': [{'eventId': 'done', 'request': 'obsolete'}]}}
    events = [{'id': 'done', 'kind': 'invoice.assess', 'bucket': 'finalized', 'content': '{}'},
              {'id': 'pending', 'kind': 'invoice.reconciliation', 'bucket': 'replayable',
               'content': '{"moveId": 3}', 'detail': '{"residual": 10}', 'reason': 'no_matching_payment'},
              {'id': 'new', 'kind': 'bank_statement.extracted', 'bucket': 'failed',
               'content': '{}', 'detail': '{}', 'reason': 'native_error'}]
    fresh = refresh_exception_worklist(old, events)
    assert [case['eventId'] for case in fresh['snapshot']['blockedCases']] == ['pending', 'new']
    assert fresh['snapshot']['blockedCases'][0]['reason'] == 'no_matching_payment'
    assert fresh['snapshot']['clientRequests'] == []
    assert len(old['snapshot']['blockedCases']) == 2


def test_retry_prompt_starts_with_retained_exception_work(tmp_path):
    (tmp_path / 'hybrid-plan.json').write_text('{}')
    job = {'tenant': {'id': 'tenant'}, 'message': {'attachments': []}}
    prompt = hybrid_prompt(job, {}, tmp_path / 'job.json', tmp_path)
    assert 'Retained job recovery' in prompt
    assert 'Verify uncertain native writes' in prompt


def test_fixture_vat_context_is_enabled_only_by_trusted_profile(tmp_path):
    (tmp_path / 'company').mkdir()
    profile=tmp_path / 'company/profile.json'
    job={'tenant':{'id':'tenant'},'message':{'attachments':[],'body':'Please turn on simulation'}}
    assert 'no_vat_validation' not in hybrid_prompt(job,{},tmp_path/'job.json',tmp_path)
    profile.write_text(json.dumps({'simulation':{'enabled':True}}))
    assert 'no_vat_validation' in hybrid_prompt(job,{},tmp_path/'job.json',tmp_path)


def test_operator_reasoning_experiment_is_configuration_not_email(monkeypatch):
    monkeypatch.setenv('EISLEDGER_OPERATOR_REASONING_EFFORT','low')
    assert 'model_reasoning_effort="low"' in hybrid_command(Path('/run/job/result.json'),Path('/workspace'))
    monkeypatch.delenv('EISLEDGER_OPERATOR_REASONING_EFFORT')
    assert 'model_reasoning_effort="medium"' in hybrid_command(Path('/run/job/result.json'),Path('/workspace'))
