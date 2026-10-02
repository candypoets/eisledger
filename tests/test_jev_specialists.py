"""Offline source isolation, atomic dispatch and uncertain-outcome recovery."""
import hashlib
import json
from pathlib import Path

import pytest

from eisledger.jev_specialists import Backend, digest, execute, source_documents, save, status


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
