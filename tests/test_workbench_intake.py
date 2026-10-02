"""Generic empty-intake safety boundaries, using only disposable local state."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pytest

from eisledger.accounting_workbench import MODEL
from eisledger.workbench_intake import MODELS, compose, prepare


class Native:
    def __init__(self):
        self.company = {'id': 7, 'name': 'Unestablished tenant', 'vat': False,
                        'fiscalyear_last_day': 31, 'fiscalyear_last_month': 12,
                        'l10n_lu_vat_filing_regime': 'quarterly'}
        self.counts = dict.fromkeys(MODELS, 0)
        self.calls = []
        self.moves = []
        self.more = False

    def execute_kw(self, model, method, args, kwargs):
        self.calls.append((model, method, deepcopy(args), deepcopy(kwargs)))
        assert method in {'inspect', 'search_count'}, 'No accounting RPC mutation permitted'
        if method == 'inspect':
            return {'company': deepcopy(self.company), 'open_moves': self.moves,
                    'open_bank_movements': [], 'has_more': {'moves': self.more},
                    'settlement': {'reports': []}}
        assert args == [[['company_id', '=', self.company['id']]]]
        assert kwargs['context']['active_test'] is False
        count = self.counts[model]
        if isinstance(count, Exception):
            raise count
        return count


def setup(tmp_path, sources=1, long=False):
    root = tmp_path / 'workspace'
    (root / 'inbox').mkdir(parents=True)
    job = tmp_path / 'job'
    (job / 'document-extraction').mkdir(parents=True)
    attachments, texts = [], {}
    for index in range(1, sources + 1):
        path = 'inbox/source-' + str(index) + '.pdf'
        raw = b'%PDF-original-' + str(index).encode()
        (root / path).write_bytes(raw)
        sha = hashlib.sha256(raw).hexdigest()
        text_path = job / 'document-extraction' / ('source-' + str(index) + '.txt')
        text = '\n'.join(['Source identity evidence'] * (80 if long else 1))
        text_path.write_text(text)
        attachments.append({'source_path': path, 'sha256': sha, 'status': 'processed',
                            'warnings': [], 'page_count': 2 if long else 1,
                            'embedded_text_path': text_path.name})
        texts['s' + str(index) + '-embedded'] = {'source_path': path, 'source_sha256': sha,
                'text_path': str(text_path), 'text_sha256': hashlib.sha256(text.encode()).hexdigest(),
                'channel': 'embedded', 'page': None, 'lines': text.splitlines()}
    (job / 'document-extraction.json').write_text(json.dumps({'attachments': attachments}))
    (job / 'source-text.json').write_text(json.dumps({'version': 1, 'texts': texts}))
    (job / 'job.json').write_text(json.dumps({'message': {'message_id': '<unique-message>',
            'text': 'Please inspect identity ambiguity.' + ('x' * 9000 if long else '')},
            'preparation_context': {'current_date': '2026-10-02'}}))
    return Native(), job, root


def judgments(root, prepared):
    path = root / prepared['decisions_template']['path']
    value = json.loads(path.read_text())
    value['no_supported_mutation'] = 'Legal entity identity is ambiguous; current documents support no unaffected posting or configuration.'
    for document in value['audit']['documents']:
        document.update(archive_path='archive/needs_review/source-' + str(document['source_id']) + '.pdf',
                        disposition='needs_review', facts={'assessment': 'Source identity remains ambiguous'},
                        reviewed_pages=[1])
    value['audit'].update(checks={'request_review': 'Full current body read; retained text and original first page reviewed'},
        exceptions=[{'owner': 'client', 'reason': 'Which legal entity owns this document?'},
                    {'owner': 'internal', 'reason': 'Unsupported source authentication remains an internal gap'}],
        scope_assessment={'supported_work': 'No supported ledger mutation until relevance is established'},
        review_limits={'visual_review': 'First page reviewed; remaining page not reviewed if present'})
    value['result'].update(status='needs_client_input', reply={'subject': 'Identity clarification', 'body': 'Please confirm the legal entity.'})
    value['result']['summary'].update(actions=['Sources retained and inspected'],
                                     missing_information=['Legal entity relevance'], risks=['Identity unresolved'])
    path.write_text(json.dumps(value))  # explicit operator edit, not helper overwrite
    return path, value


def test_no_mutations_full_evidence_and_explicit_owner_judgments(tmp_path):
    native, job, root = setup(tmp_path)
    prepared = prepare(native, job, root, 'internal/job-A/intake')
    assert prepared['eligible'] and prepared['native']['counts'] == dict.fromkeys(MODELS, 0)
    path, authored = judgments(root, prepared)
    completed = compose(native, job, root, prepared['bundle'], path, 'internal/job-A/result.json')
    assert completed['valid'] and completed['handoff']['result_path'] == 'internal/job-A/result.json'
    audit = json.loads((root / completed['audit']['path']).read_text())
    assert audit['exceptions'] == authored['audit']['exceptions']
    assert audit['documents'][0]['reviewed_pages'] == [1]
    assert audit['checks']['request_review'] == authored['audit']['checks']['request_review']
    assert 'status' not in audit['checks']['intake_native_proof']
    assert (root / audit['documents'][0]['archive_path']).read_bytes() == (root / 'inbox/source-1.pdf').read_bytes()
    assert hashlib.sha256((root / completed['audit']['path']).read_bytes()).hexdigest() == completed['audit']['sha256']
    assert len(native.calls) == 12 and all(call[1] in {'inspect', 'search_count'} for call in native.calls)
    assert not list((root / 'internal').rglob('.intake-*'))
    old = (root / completed['audit']['path']).read_bytes()
    with pytest.raises(FileExistsError):
        compose(native, job, root, prepared['bundle'], path, 'internal/job-A/result.json')
    assert (root / completed['audit']['path']).read_bytes() == old


@pytest.mark.parametrize('model', MODELS)
def test_any_native_work_including_entries_reconciled_bank_and_annual_vat_falls_back(tmp_path, model):
    native, job, root = setup(tmp_path)
    native.counts[model] = 1
    response = prepare(native, job, root, 'internal/job-A/intake')
    assert not response['eligible'] and response['fallback'] == 'ordinary_workbench'
    assert not (root / 'internal/job-A/intake').exists()
    assert native.calls[1][2] == [[['company_id', '=', 7]]]


@pytest.mark.parametrize('count', [False, None, -1, RuntimeError('unknown capability')])
def test_unknown_native_count_never_becomes_zero_or_client_question(tmp_path, count):
    native, job, root = setup(tmp_path)
    native.counts['lu.annual.vat.declaration'] = count
    response = prepare(native, job, root, 'internal/job-A/intake')
    assert response['native']['counts']['lu.annual.vat.declaration'] is None
    assert not response['eligible']
    assert response['native']['blockers'][0]['owner'] == 'internal'


@pytest.mark.parametrize('drift', ['move', 'company', 'source', 'message', 'catalog', 'template'])
def test_stale_native_company_or_source_proof_cannot_complete(tmp_path, drift):
    native, job, root = setup(tmp_path)
    prepared = prepare(native, job, root, 'internal/job-A/intake')
    path, _ = judgments(root, prepared)
    if drift == 'move':
        native.counts['account.move'] = 1
    elif drift == 'company':
        native.company['fiscalyear_last_month'] = 6
    elif drift == 'source':
        (root / 'inbox/source-1.pdf').write_bytes(b'changed source')
    elif drift == 'message':
        message = json.loads((job / 'job.json').read_text())
        message['message']['text'] = 'Changed request'
        (job / 'job.json').write_text(json.dumps(message))
    elif drift == 'catalog':
        (job / 'source-text.json').write_text(json.dumps({'version': 1, 'texts': {}}))
    elif drift == 'template':
        bundle = json.loads((root / prepared['bundle']['path']).read_text())
        (root / bundle['audit_template']['path']).write_text('{}')
    if drift in {'move', 'company'}:
        assert compose(native, job, root, prepared['bundle'], path, 'internal/job-A/result.json')['eligible'] is False
    else:
        with pytest.raises(ValueError):
            compose(native, job, root, prepared['bundle'], path, 'internal/job-A/result.json')
    assert not (root / 'internal/job-A/result.json').exists()
    assert not (root / 'archive').exists()


def test_truncation_preserves_full_request_channels_and_unknown_page_coverage(tmp_path):
    native, job, root = setup(tmp_path, sources=21, long=True)
    prepared = prepare(native, job, root, 'internal/job-A/intake')
    assert prepared['sources']['current_request']['truncated']
    assert prepared['sources']['source_texts_has_more']
    assert prepared['sources']['source_texts'][0]['text_channels'][0]['has_more']
    bundle = json.loads((root / prepared['bundle']['path']).read_text())
    assert len(bundle['source_manifest']['attachments']) == 21
    assert len(bundle['catalog']['texts']['s1-embedded']['lines']) == 80
    assert len(bundle['request_message']['text']) > 8000
    path, _ = judgments(root, prepared)
    result = compose(native, job, root, prepared['bundle'], path, 'internal/job-A/result.json')
    audit = json.loads((root / result['audit']['path']).read_text())
    assert len(audit['documents']) == 21 and audit['documents'][0]['unreviewed_pages'] == [2]


@pytest.mark.parametrize('error', ['missing_source', 'no_reason', 'unknown_owner', 'invented_record', 'defaults'])
def test_unassessed_or_incomplete_decisions_never_produce_handoff(tmp_path, error):
    native, job, root = setup(tmp_path)
    prepared = prepare(native, job, root, 'internal/job-A/intake')
    path, value = judgments(root, prepared)
    if error == 'missing_source': value['audit']['documents'] = []
    if error == 'no_reason': value['no_supported_mutation'] = None
    if error == 'unknown_owner': value['audit']['exceptions'][0].pop('owner')
    if error == 'invented_record': value['result']['summary']['odoo_records'] = [{'model': 'account.move', 'reference': '77', 'action': 'Invented'}]
    if error == 'defaults': value['audit']['documents'][0]['facts']['assessment'] = None
    path.write_text(json.dumps(value))
    with pytest.raises(ValueError):
        compose(native, job, root, prepared['bundle'], path, 'internal/job-A/result.json')
    assert not (root / 'internal/job-A/result.json').exists()


@pytest.mark.parametrize('stage', ['prepare', 'compose'])
def test_uncertain_native_receipt_requires_review_without_replay(tmp_path, stage):
    native, job, root = setup(tmp_path)
    if stage == 'compose':
        prepared = prepare(native, job, root, 'internal/job-A/intake')
        path, _ = judgments(root, prepared)
    receipts = job / 'odoo-calls'
    receipts.mkdir()
    key = 'a' * 32
    events = [{'status': 'started', 'receipt_id': key, 'at_ns': 1},
              {'status': 'rpc_started', 'operation': 'account.move.create', 'at_ns': 2},
              {'status': 'rpc_uncertain', 'operation': 'account.move.create', 'at_ns': 3}]
    (receipts / (key + '.jsonl')).write_text(''.join(json.dumps(e) + '\n' for e in events))
    if stage == 'prepare':
        result = prepare(native, job, root, 'internal/job-A/intake')
    else:
        result = compose(native, job, root, prepared['bundle'], path, 'internal/job-A/result.json')
    assert not result['eligible'] and key in result['issues'][0]
    assert not (root / 'internal/job-A/result.json').exists()
    assert all(call[1] != 'create' for call in native.calls)


def test_inconsistent_or_truncated_native_projection_is_not_proof(tmp_path):
    native, job, root = setup(tmp_path)
    native.moves = [{'id': 99}]
    native.more = True
    result = prepare(native, job, root, 'internal/job-A/intake')
    assert not result['eligible']


def test_prepare_does_not_overwrite_previous_job_bundle(tmp_path):
    native, job, root = setup(tmp_path)
    prepared = prepare(native, job, root, 'internal/job-A/intake')
    previous = (root / prepared['bundle']['path']).read_bytes()
    with pytest.raises(FileExistsError):
        prepare(native, job, root, 'internal/job-A/intake')
    assert (root / prepared['bundle']['path']).read_bytes() == previous


def test_current_successful_read_only_command_receipt_is_not_a_failed_previous_job(tmp_path):
    from eisledger.odoo_receipts import CURRENT, CommandReceipt, RecordedClient
    native, job, root = setup(tmp_path)
    receipt = CommandReceipt(job)
    token = CURRENT.set(receipt)
    try:
        prepared = prepare(RecordedClient(native, receipt), job, root, 'internal/job-A/intake')
        assert prepared['eligible']
        receipt.event('succeeded')
    finally:
        CURRENT.reset(token)
        receipt.output.close()
    path, _ = judgments(root, prepared)
    receipt = CommandReceipt(job)
    token = CURRENT.set(receipt)
    try:
        completed = compose(RecordedClient(native, receipt), job, root, prepared['bundle'], path, 'internal/job-A/result.json')
        assert completed['valid']
        receipt.event('succeeded')
    finally:
        CURRENT.reset(token)
        receipt.output.close()


def test_current_uncertain_rpc_is_not_hidden_by_later_successful_reads(tmp_path):
    from eisledger.odoo_receipts import CURRENT, CommandReceipt, RecordedClient
    native, job, root = setup(tmp_path)
    receipt = CommandReceipt(job)
    token = CURRENT.set(receipt)
    try:
        with pytest.raises(RuntimeError):
            receipt.rpc('res.company.read', lambda: (_ for _ in ()).throw(RuntimeError('lost response')))
        prepared = prepare(RecordedClient(native, receipt), job, root, 'internal/job-A/intake')
        assert not prepared['eligible'] and receipt.id in prepared['issues'][0]
    finally:
        CURRENT.reset(token)
        receipt.output.close()


def test_native_inspect_failure_is_unknown_internal_workbench_gap(tmp_path):
    native, job, root = setup(tmp_path)
    def unavailable(*args):
        raise RuntimeError('native capability unavailable')
    native.execute_kw = unavailable
    result = prepare(native, job, root, 'internal/job-A/intake')
    assert not result['eligible'] and result['native']['counts'] == {}
    assert result['native']['blockers'][0]['owner'] == 'internal'


@pytest.mark.parametrize('settlement', [
    {'drafts': [{'id': 9, 'model': 'lu.annual.accounts', 'record_id': 14, 'state': 'blocked'}]},
    {'drafts_has_more': True}, {'has_more': True},
    {'operations': [{'key': 'prior-uncertain-source', 'state': 'blocked'}]},
])
def test_native_draft_tracker_and_operation_recovery_are_not_empty_work(tmp_path, settlement):
    native, job, root = setup(tmp_path)
    original = native.execute_kw
    def inspect(*args):
        value = original(*args)
        if args[1] == 'inspect': value['settlement'] = settlement
        return value
    native.execute_kw = inspect
    result = prepare(native, job, root, 'internal/job-A/intake')
    assert not result['eligible']
    assert result['projection']['company'] == native.company
    if 'operations' in settlement:
        assert result['native']['blockers'][0]['key'] == 'prior-uncertain-source'
        assert result['projection']['settlement']['operations'] == settlement['operations']


def test_no_attachments_without_catalog_preserves_explicit_absence_and_request(tmp_path):
    native, job, root = setup(tmp_path, sources=0)
    (job / 'source-text.json').unlink()
    prepared = prepare(native, job, root, 'internal/job-A/intake')
    assert prepared['eligible']
    bundle = json.loads((root / prepared['bundle']['path']).read_text())
    assert bundle['catalog'] is None and bundle['identity']['catalog_sha256'] is None
    path, _ = judgments(root, prepared)
    completed = compose(native, job, root, prepared['bundle'], path, 'internal/job-A/result.json')
    assert completed['valid']
    assert json.loads((root / completed['audit']['path']).read_text())['documents'] == []
    assert not (job / 'source-text.json').exists()


def test_absent_catalog_with_sources_is_unknown_not_empty(tmp_path):
    native, job, root = setup(tmp_path)
    (job / 'source-text.json').unlink()
    result = prepare(native, job, root, 'internal/job-A/intake')
    assert not result['eligible'] and result['native']['blockers'][0]['owner'] == 'internal'
    assert result['sources']['source_texts'][0]['text_channels'] == []
    assert not (root / 'internal/job-A/intake').exists()


def test_prior_audits_retain_previous_documents_and_owner_blockers_without_raw_history(tmp_path):
    native, job, root = setup(tmp_path)
    first = prepare(native, job, root, 'internal/job-A/intake')
    path, _ = judgments(root, first)
    completed = compose(native, job, root, first['bundle'], path, 'internal/job-A/result.json')
    message = json.loads((job / 'job.json').read_text())
    message['message']['message_id'] = '<next-message>'
    (job / 'job.json').write_text(json.dumps(message))
    second = prepare(native, job, root, 'internal/job-B/intake')
    prior = second['prior_work']['audits'][0]
    assert prior['source_message_id'] == '<unique-message>'
    assert prior['documents'][0]['source_path'] == 'inbox/source-1.pdf'
    assert prior['documents'][0]['assessment'] == 'Source identity remains ambiguous'
    assert prior['exceptions'][1]['owner'] == 'internal'
    assert 'retained_source_text' not in prior['documents'][0]
    assert prior['evidence'] == completed['audit']
    path, _ = judgments(root, second)
    (root / completed['audit']['path']).write_text('{}')
    with pytest.raises(ValueError):
        compose(native, job, root, second['bundle'], path, 'internal/job-B/result.json')
    assert not (root / 'internal/job-B/result.json').exists()


def test_invalid_prior_audit_is_unknown_history_not_absent_or_client_gap(tmp_path):
    native, job, root = setup(tmp_path)
    (root / 'internal').mkdir()
    (root / 'internal/old-audit.json').write_text('{malformed')
    prepared = prepare(native, job, root, 'internal/job-A/intake')
    assert prepared['prior_work']['unreadable'][0]['path'] == 'internal/old-audit.json'
    assert 'unknown' in prepared['prior_work']['unreadable'][0]['reason']
    assert 'needs_client_input' in prepared['contract']['status_values']


def test_changed_prior_archived_source_blocks_reuse_even_if_audit_json_unchanged(tmp_path):
    native, job, root = setup(tmp_path)
    first = prepare(native, job, root, 'internal/job-A/intake')
    path, _ = judgments(root, first)
    compose(native, job, root, first['bundle'], path, 'internal/job-A/result.json')
    message = json.loads((job / 'job.json').read_text())
    message['message']['message_id'] = '<next-message>'
    (job / 'job.json').write_text(json.dumps(message))
    second = prepare(native, job, root, 'internal/job-B/intake')
    path, _ = judgments(root, second)
    (root / 'archive/needs_review/source-1.pdf').write_bytes(b'changed prior evidence')
    with pytest.raises(ValueError):
        compose(native, job, root, second['bundle'], path, 'internal/job-B/result.json')
    assert not (root / 'internal/job-B/result.json').exists()
