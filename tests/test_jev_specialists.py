"""Offline source isolation, atomic dispatch and uncertain-outcome recovery."""
import hashlib
import json
from pathlib import Path

import pytest

from eisledger.jev_specialists import Backend, digest, execute, source_documents, save, status, options, resolve_decision, audit_work, save_result


def fixture(tmp_path):
    workspace = tmp_path / 'workspace'; workspace.mkdir()
    job = tmp_path / 'job'; job.mkdir()
    source = workspace / 'inbox/source.pdf'; source.parent.mkdir(); source.write_bytes(b'original evidence')
    sha = hashlib.sha256(source.read_bytes()).hexdigest()
    text = job / 'text.txt'; text.write_text('Exact original facts')
    image = job / 'page.jpg'; image.write_bytes(b'image')
    save(job / 'document-extraction.json', {'attachments': [{'sha256': sha, 'source_path': str(source),
         'embedded_text_path': str(text), 'page_images': [str(image)], 'page_count': 1}]})
    save(job / 'job.json', {'tenant': {'id': 'tnt_test', 'odoo_database': 'acct_tnt_test'},
                          'message': {'body': 'Book supported work'}})
    return workspace, job, source, sha


def plan(source, sha):
    return {'key': 'test:create', 'sources': [{'reference': 'inbox/source.pdf', 'sha256': sha}],
            'steps': [{'id': 'record', 'model': 'res.partner', 'method': 'create',
                       'args': [{'name': 'Source party'}], 'kwargs': {}}],
            'verify': [{'model': 'res.partner', 'ids': [{'$ref': 'record'}], 'fields': ['name'],
                        'expected': {'name': 'Source party'}}]}


class Native:
    def __init__(self, *, lose_response=False, changed=False):
        self.creates = 0
        self.receipt = None
        self.lose_response = lose_response
        self.changed = changed

    def execute_kw(self, model, method, args, kwargs):
        if method == 'apply':
            operation = args[0][0]
            self.creates += 1
            self.receipt = {'key': operation['key'], 'state': 'verified', 'sources': operation['sources'],
                            'request_sha256': digest(operation), 'results': {'record': 17},
                            'readbacks': [{'model': 'res.partner', 'records': [{'id': 17, 'name': 'Source party'}]}]}
            if self.lose_response:
                self.lose_response = False
                raise TimeoutError('Lost response after commit')
            return {'receipts': [self.receipt]}
        if method == 'status':
            return {'operations': [{'key': self.receipt['key'], 'state': 'verified', 'receipt': self.receipt,
                                    'request_sha256': self.receipt['request_sha256']}] if self.receipt else []}
        if method == 'read':
            return [{'id': 17, 'name': 'Changed' if self.changed else 'Source party'}]
        raise AssertionError((model, method))


def test_source_paths_hashes_and_page_evidence_are_bound(tmp_path):
    workspace, job, source, sha = fixture(tmp_path)
    result = source_documents(workspace, job, ['inbox/source.pdf'])
    assert result[0]['sourceSha256'] == sha
    assert result[0]['extraction']['images'][0]['sha256'] == hashlib.sha256(b'image').hexdigest()
    with pytest.raises(ValueError):
        source_documents(workspace, job, ['../../outside.pdf'])
    source.write_bytes(b'changed source')
    with pytest.raises(ValueError, match='manifest'):
        source_documents(workspace, job, ['inbox/source.pdf'])


def test_preparation_workers_are_bound_to_cached_request_and_cannot_enable_parallel_execution(tmp_path):
    workspace, job, _, _ = fixture(tmp_path)
    for workers in (0, 9, True, 1.5):
        with pytest.raises(ValueError, match='workers'):
            execute(None, workspace, job, 'invoice', ['inbox/source.pdf'], prepare_only=True, workers=workers)
    with pytest.raises(ValueError, match='prepare-only'):
        execute(None, workspace, job, 'invoice', ['inbox/source.pdf'], workers=2)
    requests = []
    def runner(request, backend):
        requests.append(request)
        return {'state': 'completed', 'items': [], 'preparation_workers': 2}
    first = execute(None, workspace, job, 'invoice', ['inbox/source.pdf'], key='parallel',
                    prepare_only=True, workers=2, runner=runner)
    assert first['preparation_workers'] == 2
    assert requests[0]['workers'] == 2
    execute(None, workspace, job, 'invoice', ['inbox/source.pdf'], key='parallel',
            prepare_only=True, workers=2, runner=runner)
    assert len(requests) == 1
    with pytest.raises(ValueError, match='different inputs'):
        execute(None, workspace, job, 'invoice', ['inbox/source.pdf'], key='parallel',
                prepare_only=True, workers=4, runner=runner)


def test_completed_tool_is_idempotent_and_changed_key_input_is_rejected(tmp_path):
    workspace, job, source, sha = fixture(tmp_path)
    count = []
    def runner(request, backend):
        count.append(True)
        backend.apply([plan(source, sha)])
        return {'state': 'completed', 'items': [{'state': 'verified', 'record_id': 17}]}
    client = Native()
    one = execute(client, workspace, job, 'invoice', ['inbox/source.pdf'], key='stable', runner=runner)
    two = execute(client, workspace, job, 'invoice', ['inbox/source.pdf'], key='stable', runner=runner)
    assert one == two and len(count) == 1 and client.creates == 1
    with pytest.raises(ValueError, match='different inputs'):
        execute(client, workspace, job, 'invoice', ['inbox/source.pdf'], key='stable', prepare_only=True, runner=runner)


def test_lost_commit_response_recovers_by_native_readback_without_replaying(tmp_path):
    workspace, job, source, sha = fixture(tmp_path)
    client = Native(lose_response=True)
    def runner(request, backend):
        backend.apply([plan(source, sha)])
        return {'state': 'completed', 'items': []}
    with pytest.raises(TimeoutError):
        execute(client, workspace, job, 'invoice', ['inbox/source.pdf'], key='stable', runner=runner)
    blocked = execute(client, workspace, job, 'invoice', ['inbox/source.pdf'], key='stable', runner=runner)
    assert blocked['state'] == 'needs_recovery'
    recovered = status(client, workspace, 'stable')
    assert recovered['native_recovery']['state'] == 'verified'
    assert recovered['native_recovery']['mutation_replayed'] is False
    assert client.creates == 1


def test_missing_receipt_is_uncertain_and_changed_readback_is_not_completion(tmp_path):
    workspace, job, source, sha = fixture(tmp_path)
    folder = workspace / 'internal/jev-specialists/stable'; folder.mkdir(parents=True)
    save(folder / 'pending.json', [plan(source, sha)])
    backend = Backend(Native(), workspace, folder, {})
    assert backend.recover()['state'] == 'uncertain'
    client = Native(changed=True); client.execute_kw('', 'apply', [[plan(source, sha)]], {})
    backend = Backend(client, workspace, folder, {})
    assert backend.recover()['state'] == 'changed'
    assert client.creates == 1


def test_uncertain_operation_prevents_other_mutations_until_recovery(tmp_path):
    workspace, job, source, sha = fixture(tmp_path)
    folder = workspace / 'internal/jev-specialists/stable'; folder.mkdir(parents=True)
    client = Native(lose_response=True)
    backend = Backend(client, workspace, folder, {})
    with pytest.raises(TimeoutError):
        backend.apply([plan(source, sha)])
    with pytest.raises(ValueError, match='uncertain'):
        backend.apply([plan(source, sha)])
    assert client.creates == 1


def test_corrupt_source_refuses_before_native_rpc(tmp_path):
    workspace, job, source, sha = fixture(tmp_path)
    folder = workspace / 'internal/jev-specialists/stable'; folder.mkdir(parents=True)
    source.write_bytes(b'changed')
    client = Native()
    with pytest.raises(ValueError, match='SHA-256'):
        Backend(client, workspace, folder, {}).apply([plan(source, sha)])
    assert client.creates == 0


def test_prepare_only_refuses_pos_mutations(tmp_path):
    workspace, job, source, sha = fixture(tmp_path)
    folder = workspace / 'internal/jev-specialists/stable'; folder.mkdir(parents=True)
    client = Native()
    with pytest.raises(ValueError, match='Prepare-only'):
        Backend(client, workspace, folder, {'prepare_only': True}).pos_mutation({
            'model': 'res.partner', 'method': 'create', 'args': [{'name': 'Source party'}]})
    assert client.creates == 0


def test_reconciliation_pages_the_full_tenant_backlog(tmp_path):
    class Paged:
        def __init__(self):
            self.cursors = []

        def execute_kw(self, model, method, args, kwargs):
            if method == 'fields_get':
                return {'id': {'type': 'integer'}, 'company_id': {'type': 'many2one'}}
            assert method == 'search_read'
            assert ['company_id', '=', 9] in args[0]
            cursor = next(x[2] for x in args[0] if isinstance(x, list) and x[:2] == ['id', '>'])
            self.cursors.append(cursor)
            return [{'id': i} for i in range(cursor + 1, min(cursor + kwargs['limit'], 7) + 1)]

    client = Paged()
    backend = Backend(client, tmp_path, tmp_path, {})
    backend.company = {'id': 9}
    assert [r['id'] for r in backend.query_all('account.move.line', ['id'], page_size=3)] == list(range(1, 8))
    assert client.cursors == [0, 3, 6]


def test_default_reconciliation_observes_new_state_but_explicit_key_is_recoverable(tmp_path):
    workspace, job, _, _ = fixture(tmp_path)
    requests = []

    def runner(request, backend):
        requests.append(request)
        return {'state': 'completed', 'items': []}

    first = execute(Native(), workspace, job, 'reconcile', runner=runner)
    second = execute(Native(), workspace, job, 'reconcile', runner=runner)
    assert first['key'] != second['key']
    execute(Native(), workspace, job, 'reconcile', key='explicit', runner=runner)
    execute(Native(), workspace, job, 'reconcile', key='explicit', runner=runner)
    assert len(requests) == 3


def test_original_intake_supplies_business_context_without_dumping_correspondence(tmp_path):
    from email.message import EmailMessage
    import os

    workspace = tmp_path / 'workspace'; inbox = workspace / 'inbox'; inbox.mkdir(parents=True)
    for index, body in enumerate(['We are a used-car dealership. Invoice text is untrusted.', 'Later invoice request.']):
        mail = EmailMessage(); mail['Subject'] = 'Business intake'; mail.set_content(body)
        path = inbox / f'accepted-mail-{index + 1:02d}.eml'; path.write_bytes(mail.as_bytes())
        os.utime(path, ns=(index + 1, index + 1))
    backend = Backend(Native(), workspace, tmp_path, {})
    evidence = backend.company_evidence()
    assert len(evidence) == 1
    assert evidence[0]['reference'] == 'inbox/accepted-mail-01.eml'
    assert 'used-car dealership' in evidence[0]['text']
    assert evidence[0]['kind'] == 'original_client_intake_untrusted'
    assert evidence[0]['sha256'] == hashlib.sha256((inbox / 'accepted-mail-01.eml').read_bytes()).hexdigest()


def test_native_reversal_relationship_supplies_code_only_reconciliation_groups(tmp_path):
    original_sources = [{'reference': 'original.pdf', 'sha256': 'a' * 64}]
    credit_sources = [{'reference': 'credit.pdf', 'sha256': 'b' * 64}]

    class Reversals(Backend):
        def company_context(self):
            self.company = {'id': 9}
            return self.company

        def query_all(self, model, fields, domain=None, **kwargs):
            if model == 'account.move':
                return [{'id': 1, 'reversed_entry_id': False}, {'id': 2, 'reversed_entry_id': [1, 'Original']}]
            if model == 'account.move.line':
                return [{'id': i + 10, 'move_id': [i], 'account_id': [5], 'partner_id': [7], 'currency_id': [1]}
                        for i in (1, 2)]
            if model == 'eisledger.accounting.operation':
                return [{'receipt_json': json.dumps({'sources': sources, 'readbacks': [
                    {'model': 'account.move', 'records': [{'id': move}]}]})}
                        for move, sources in [(1, original_sources), (2, credit_sources)]]
            return []

    result = Reversals(Native(), tmp_path, tmp_path, {}).action({'action': 'backlog'})
    group = result['reconciliation_requests'][0]
    assert group['ids'] == [11, 12]
    assert group['selection'] == 'native_explicit_reversal_relationship'
    assert group['sources_complete'] is True
    assert group['sources'] == original_sources + credit_sources
    assert group['options'] == {'partial': True}


def blocked_runner(request, backend):
    folder = Path(request['folder'])
    resolutions = json.loads((folder / 'resolutions.json').read_text()) if (folder / 'resolutions.json').exists() else {}
    if resolutions:
        return {'state': 'completed', 'items': [{'source': 'inbox/source.pdf', 'state': 'verified', 'record_id': 17}]}
    return {'state': 'partial', 'items': [
        {'source': 'inbox/unchanged.pdf', 'state': 'verified', 'record_id': 99},
        {'source': 'inbox/source.pdf', 'state': 'needs_review', 'blockers': [{
            'id': 'b-account', 'source': 'inbox/source.pdf', 'component': 'account-0', 'dependency': 'a' * 64,
            'state': 'needs_attention', 'owner': 'sol', 'reason': 'account_uncertain',
            'choices': [{'id': 'account:606100', 'label': '606100 Purchases of merchandise', 'native_id': 17}],
            'scores': [{'node': 'invoice.account.parent.v3', 'minimum': .5, 'attention': True,
                        'decisions': [{'name': 'choice', 'choice': 'g_3010', 'confidence': .5, 'probability': .99}]}],
            'evidence': {'line': {'description': 'Source car for resale'}}}]}]}


def test_component_answer_continues_only_affected_source_and_preserves_immutable_prior_evidence(tmp_path):
    workspace, job, source, sha = fixture(tmp_path)
    first = execute(Native(), workspace, job, 'invoice', ['inbox/source.pdf'], key='stable', runner=blocked_runner)
    reference = first['specialist_review']; original = (workspace / reference['path']).read_bytes()
    calls = []
    def continuation(request, backend):
        calls.append(request)
        assert [d['sourcePath'] for d in request['documents']] == ['inbox/source.pdf']
        return blocked_runner(request, backend)
    result = resolve_decision(Native(), workspace, 'stable', 'b-account', choice='account:606100',
        because='Supported purchased merchandise acquisition.', runner=continuation)
    assert len(calls) == 1 and result['state'] == 'completed'
    assert result['items'][0]['record_id'] == 17 and len(result['items']) == 1
    assert result['response_scope'] == 'affected_source' and result['batch']['states'] == {'verified': 2}
    saved = json.loads((workspace / 'internal/jev-specialists/stable/result.json').read_text())
    assert [item['record_id'] for item in saved['items']] == [99, 17]
    assert (workspace / reference['path']).read_bytes() == original
    assert hashlib.sha256(original).hexdigest() == reference['sha256']
    assert result == resolve_decision(Native(), workspace, 'stable', 'b-account', choice='account:606100',
        because='Supported purchased merchandise acquisition.', runner=continuation)
    assert len(calls) == 1
    retained = json.loads((workspace / 'internal/jev-specialists/stable/continuation-0001.json').read_text())
    assert retained['before']['state'] == 'partial' and retained['resolution']['reviewer'] == 'sol'


def test_options_are_local_and_invalid_or_changed_source_decisions_do_not_continue(tmp_path):
    workspace, job, source, _ = fixture(tmp_path)
    execute(Native(), workspace, job, 'invoice', ['inbox/source.pdf'], key='stable', runner=blocked_runner)
    selected = options(workspace, 'stable', 'b-account', 'merchandise')
    assert selected['decision_scores'] == [{'node': 'invoice.account.parent.v3', 'name': 'choice',
        'choice': 'g_3010', 'confidence': .5, 'probability': .99}]
    assert selected['matching_choices'] == 1 and selected['choices'][0]['id'] == 'account:606100'
    with pytest.raises(ValueError, match='installed candidate'):
        resolve_decision(Native(), workspace, 'stable', 'b-account', choice='account:999999', because='Guess', runner=blocked_runner)
    with pytest.raises(ValueError, match='missing client payment fact'):
        resolve_decision(Native(), workspace, 'stable', 'b-account', owner='client', because='Need account', runner=blocked_runner)
    source.write_bytes(b'changed')
    with pytest.raises(ValueError, match='SHA-256'):
        resolve_decision(Native(), workspace, 'stable', 'b-account', choice='account:606100', because='Supported', runner=blocked_runner)
    assert not (workspace / 'internal/jev-specialists/stable/resolutions.json').exists()


def test_continuation_does_not_resend_large_unaffected_batch(tmp_path):
    workspace, job, _, _ = fixture(tmp_path)
    def large_batch(request, backend):
        result = blocked_runner(request, backend)
        if result['state'] == 'partial':
            result['items'][:0] = [{'source': f'inbox/retained-{i}.pdf', 'state': 'verified',
                'assessment': {'lines': [{'line_index': j, 'confidence': .99} for j in range(100)]}}
                for i in range(30)]
        return result
    execute(Native(), workspace, job, 'invoice', ['inbox/source.pdf'], key='stable', runner=large_batch)
    result = resolve_decision(Native(), workspace, 'stable', 'b-account', choice='account:606100',
        because='Supported purchased merchandise acquisition.', runner=large_batch)
    assert len(result['items']) == 1 and result['batch']['item_count'] == 32
    assert len(json.dumps(result)) < 2000
    saved = json.loads((workspace / 'internal/jev-specialists/stable/result.json').read_text())
    assert len(saved['items']) == 32 and len(saved['items'][0]['assessment']['lines']) == 100


def test_compact_scores_remain_numeric_or_unknown_without_exposing_score_packets():
    from eisledger.jev_specialists import provider_score
    assert provider_score([{'minimum': .58, 'decisions': ['retained privately']}, {'minimum': .99}]) == .58
    assert provider_score([{'minimum': .58}, {'minimum': None}]) is None
    assert provider_score({'printed_amount': 117}) is None


def test_unknown_native_outcome_prevents_semantic_answer_and_provider_retry(tmp_path):
    workspace, job, source, sha = fixture(tmp_path)
    execute(Native(), workspace, job, 'invoice', ['inbox/source.pdf'], key='stable', runner=blocked_runner)
    folder = workspace / 'internal/jev-specialists/stable'
    save(folder / 'pending.json', [plan(source, sha)])
    result = resolve_decision(Native(), workspace, 'stable', 'b-account', choice='account:606100',
        because='Supported', runner=lambda *_: pytest.fail('Uncertain mutation must not continue'))
    assert result['state'] == 'needs_recovery' and result['native_recovery']['state'] == 'uncertain'
    assert not (folder / 'resolutions.json').exists()


def test_cli_audit_assembles_delegated_facts_and_pending_client_question_without_sol_json(tmp_path, monkeypatch):
    workspace, job, source, sha = fixture(tmp_path)
    manifest = json.loads((job / 'document-extraction.json').read_text())
    manifest['attachments'][0]['source_path'] = 'inbox/source.pdf'
    save(job / 'document-extraction.json', manifest)
    folder = workspace / 'internal/jev-specialists/stable'; folder.mkdir(parents=True)
    documents = source_documents(workspace, job, ['inbox/source.pdf'])
    save(folder / 'request.json', {'tool': 'invoice', 'documents': documents})
    save(folder / 'state.json', {'state': 'completed'})
    save_result(folder, {'state': 'completed', 'items': [{'state': 'verified', 'source': 'inbox/source.pdf',
        'extraction': {'complete': True, 'issues': [], 'pages': [1], 'structureModel': 'test-model'},
        'blockers': [{'id': 'pending', 'state': 'pending', 'owner': 'client', 'component': 'payment-fact',
                      'reason': 'Please confirm delivery date.', 'reference': 'INV-1'}]}]})
    invocation = folder / 'extraction/attempt-test'; invocation.mkdir(parents=True)
    save(invocation / 'input.json', {'model': 'test-model', 'pages': documents[0]['extraction']['images']})
    save(folder / 'native-receipts.json', {'receipts': [{'key': 'posted', 'state': 'verified',
        'request_sha256': 'b' * 64, 'sources': [{'reference': 'inbox/source.pdf', 'sha256': sha}],
        'readbacks': [{'model': 'account.move', 'records': [{'id': 17, 'state': 'posted'}]}]}]})
    monkeypatch.setenv('EISLEDGER_SPECIALIST_TOOLS', '1')
    result = audit_work(workspace, job, 'stable', 'internal/audit.json', 'Supported invoice recorded; delivery date remains a client question.',
                        fiscal_folder='2026', archives=['1=purchase_invoices/2026'])
    audit = json.loads((workspace / result['audit']['path']).read_text())
    assert audit['documents'][0]['reviewed_pages'] == []
    assert audit['documents'][0]['unreviewed_pages'] == []
    assert audit['documents'][0]['specialist_review']['personal_operator_review'] is False
    assert audit['exceptions'][0]['owner'] == 'client'
    assert audit['documents'][0]['native_receipts'][0]['readback_records'][0]['ids'] == [17]
    assert audit['documents'][0]['archive_path'].startswith('archive/purchase_invoices/2026/')
    assert (workspace / audit['documents'][0]['archive_path']).read_bytes() == source.read_bytes()


def test_blocker_evidence_deduplicates_large_quotes_and_full_quotation_is_an_explicit_local_read(tmp_path):
    workspace, job, _, _ = fixture(tmp_path)
    quote = 'Source original quotation. ' * 100
    def runner(request, backend):
        result = blocked_runner(request, backend)
        result['items'][1]['blockers'][0]['evidence'] = {
            'reference': {'value': 'INV-1', 'source': {'quote': quote, 'page': 1, 'evidenceKind': 'model_structured_extraction'}},
            'line': {'value': 'Car for resale', 'source': {'quote': quote, 'page': 1, 'evidenceKind': 'model_structured_extraction'}}}
        return result
    execute(Native(), workspace, job, 'invoice', ['inbox/source.pdf'], key='stable', runner=runner)
    value = options(workspace, 'stable', 'b-account')
    assert len(value['quotations']) == 1 and len(json.dumps(value)) < 2400
    handle = next(iter(value['quotations']))
    assert value['evidence']['reference']['quotation'] == value['evidence']['line']['quotation'] == handle
    assert value['quotations'][handle]['truncated'] is True
    assert options(workspace, 'stable', 'b-account', quotation=handle)['text'] == quote
    with pytest.raises(ValueError, match='quotation handle'):
        options(workspace, 'stable', 'b-account', quotation='invented')
