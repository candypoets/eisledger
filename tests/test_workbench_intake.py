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


def test_prepared_stdin_command_executes_with_exact_source_grammar_and_evidence(tmp_path, monkeypatch, capsys):
    import io
    import sys
    from types import SimpleNamespace
    from eisledger import odoo_cli

    native, job, root = setup(tmp_path)
    prepared = prepare(native, job, root, 'internal/opaque-job/bootstrap')
    _, selected = judgments(root, prepared)
    excerpt = deepcopy(prepared['contract']['source_fact_selectors']['excerpt_example'])
    excerpt['$source_excerpt']['text'] = 's1-embedded'
    selected['audit']['documents'][0]['facts']['selected_literal'] = excerpt
    raw = (json.dumps(selected, ensure_ascii=False) + '\n').encode('utf-8')
    monkeypatch.setenv('EISLEDGER_WORKSPACE', str(root))
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job))
    monkeypatch.setattr(sys, 'argv', prepared['compose_stdin']['argv'])
    monkeypatch.setattr(sys, 'stdin', SimpleNamespace(buffer=io.BytesIO(raw)))
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda: native)
    odoo_cli.main()
    result = json.loads(capsys.readouterr().out)
    assert result['valid'] is True
    audit = json.loads((root / result['audit']['path']).read_text())
    operator = root / audit['operator_selection']['path']
    assert operator.read_bytes() == raw
    assert hashlib.sha256(raw).hexdigest() == audit['operator_selection']['sha256']
    assert audit['documents'][0]['facts']['selected_literal']['lines'] == [
        {'line': 1, 'text': 'Source identity evidence'}]
    assert audit['exceptions'] == selected['audit']['exceptions']
    assert audit['checks']['request_review'] == selected['audit']['checks']['request_review']
    assert audit['scope_assessment']['operator_no_supported_mutation'] == selected['no_supported_mutation']
    assert (root / result['handoff']['result_path']).is_file()
    assert len(native.calls) == 12  # Preparation and one ordinary composition; no extra discovery RPCs.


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


def test_inline_editable_judgments_and_exact_full_manifest_are_hash_bound(tmp_path):
    native, job, root = setup(tmp_path)
    prepared = prepare(native, job, root, 'internal/job-A/intake')
    inline = prepared['editable_decisions']
    assert not inline['has_more']
    assert inline['value'] == json.loads((root / inline['evidence']['path']).read_text())
    assert hashlib.sha256((root / inline['evidence']['path']).read_bytes()).hexdigest() == inline['evidence']['sha256']
    assert inline['value']['audit']['documents'][0]['disposition'] is None
    assert inline['value']['audit']['documents'][0]['reviewed_pages'] is None
    selected = prepared['sources']['document_manifest']['saved_selection']
    assert selected['evidence'] == prepared['bundle'] and selected['exact_pointer'] == '/source_manifest'
    assert selected['raw_manifest_sha256'] == hashlib.sha256((job / 'document-extraction.json').read_bytes()).hexdigest()


def test_large_inline_template_retains_all_unassessed_documents_on_disk(tmp_path):
    native, job, root = setup(tmp_path, sources=100)
    prepared = prepare(native, job, root, 'internal/job-A/intake')
    inline = prepared['editable_decisions']
    assert inline['has_more'] and len(json.dumps(inline['value'], ensure_ascii=False).encode()) <= 8192
    full = json.loads((root / inline['evidence']['path']).read_text())
    assert len(full['audit']['documents']) == 100
    assert all(doc['disposition'] is None and doc['reviewed_pages'] is None for doc in full['audit']['documents'])
    assert inline['exact_pointer'] == '/audit/documents'


def test_changed_pinned_current_source_view_is_local_failure_before_rpc(tmp_path):
    native, job, root = setup(tmp_path)
    manifest = json.loads((job / 'document-extraction.json').read_text())
    image = job / 'document-extraction/page-1.png'
    image.write_bytes(b'Prepared current page view')
    path = '/run/job/document-extraction/page-1.png'
    manifest['attachments'][0].update(page_images=[path], initial_image_paths=[path], deferred_image_paths=[], visual_batches=[[path]])
    (job / 'document-extraction.json').write_text(json.dumps(manifest))
    prepared = prepare(native, job, root, 'internal/job-A/intake')
    decisions, _ = judgments(root, prepared)
    image.write_bytes(b'Changed after preparation')
    native.calls.clear()
    with pytest.raises(ValueError, match='view bytes changed'):
        compose(native, job, root, prepared['bundle'], decisions, 'internal/job-A/result.json')
    assert native.calls == [] and not (root / 'archive').exists()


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


def test_running_other_command_prevents_empty_intake_completion_without_requesting_review(tmp_path):
    from eisledger.odoo_receipts import CommandReceipt
    native, job, root = setup(tmp_path)
    receipt = CommandReceipt(job)
    receipt.event('rpc_started', operation='account.move.create')
    try:
        prepared = prepare(native, job, root, 'internal/job-A/running-intake')
        assert not prepared['eligible'] and receipt.id in prepared['issues'][0]
        assert 'still running' in prepared['issues'][0]
    finally:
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


def test_cli_invalid_result_context_then_correction_dispatches_no_rpc_or_receipt_review(tmp_path, monkeypatch, capsys):
    """The real CLI journals local failures as not dispatched, not uncertain RPCs."""
    import sys
    from eisledger import odoo_cli
    from eisledger.odoo_receipts import summaries
    native, job, root = setup(tmp_path)
    prepared = prepare(native, job, root, 'internal/job-A/intake')
    path, decisions = judgments(root, prepared)
    decisions['result']['summary']['odoo_context'] = {'uid': 6, 'company': 'Unestablished tenant'}
    path.write_text(json.dumps(decisions))
    monkeypatch.setenv('EISLEDGER_WORKSPACE', str(root))
    monkeypatch.setenv('EISLEDGER_JOB_DIR', str(job))
    monkeypatch.setattr(odoo_cli, '_client', lambda: native)
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'intake', prepared['bundle']['path'],
                                      str(path), '--output', 'internal/job-A/result.json'])
    native.calls.clear()
    with pytest.raises(ValueError, match='Extra inputs are not permitted'):
        odoo_cli.main()
    assert native.calls == []
    failed, = summaries(job, root)
    assert failed['rpc_started'] == 0 and failed['ledger_rpc_proven_not_called']
    assert failed['review'] is None
    assert not (root / 'archive').exists()
    assert not (root / 'internal/job-A/result-source-audit.json').exists()
    decisions['result']['summary']['odoo_context'] = {}
    path.write_text(json.dumps(decisions))
    odoo_cli.main()
    result = json.loads(capsys.readouterr().out)
    assert result['valid'] and len(native.calls) == 6
    assert not (job / 'odoo-call-reviews').exists()


@pytest.mark.parametrize('invalid', [
    'archive_none', 'archive_category', 'archive_conflict', 'archive_symlink',
    'disposition_none', 'disposition_whitespace', 'missing_assessment', 'out_of_range_page',
    'page_overlap', 'native_receipt', 'wrong_source_excerpt', 'out_of_range_excerpt',
    'review_limits', 'preview_missing', 'result_summary', 'output_exists', 'output_parent_file',
    'scaffold_reply', 'scaffold_risk',
])
def test_all_local_selection_errors_fail_before_native_dispatch_or_archive(tmp_path, invalid):
    native, job, root = setup(tmp_path)
    prepared = prepare(native, job, root, 'internal/job-A/intake')
    path, decisions = judgments(root, prepared)
    document = decisions['audit']['documents'][0]
    archive = root / document['archive_path']
    if invalid == 'archive_none': document['archive_path'] = None
    elif invalid == 'archive_category': document['archive_path'] = 'inbox/copy.pdf'
    elif invalid == 'archive_conflict':
        archive.parent.mkdir(parents=True); archive.write_bytes(b'previous artifact must survive')
    elif invalid == 'archive_symlink':
        archive.parent.mkdir(parents=True); archive.symlink_to(root / 'inbox/source-1.pdf')
    elif invalid == 'disposition_none': document['disposition'] = None
    elif invalid == 'disposition_whitespace': document['disposition'] = '   '
    elif invalid == 'missing_assessment': document['facts'] = {}
    elif invalid == 'out_of_range_page': document['reviewed_pages'] = [2]
    elif invalid == 'page_overlap': document['unreadable_pages'] = [1]
    elif invalid == 'native_receipt': document['native_receipts'] = [{'path': 'internal/fake-receipt.json', 'key': 'fake'}]
    elif invalid == 'wrong_source_excerpt': document['facts']['field'] = {'$source_excerpt': {'text': 's2-embedded', 'first': 1, 'count': 1}}
    elif invalid == 'out_of_range_excerpt': document['facts']['field'] = {'$source_excerpt': {'text': 's1-embedded', 'first': 2, 'count': 1}}
    elif invalid == 'review_limits': decisions['audit']['review_limits'] = None
    elif invalid == 'preview_missing': decisions['audit']['review_limits'] = {'preview_review': {'inspection': 'internal/missing.json', 'findings': 'Explicit actual findings'}}
    elif invalid == 'result_summary': decisions['result']['summary']['actions'] = None
    elif invalid == 'output_exists': (root / 'internal/job-A/result.json').write_bytes(b'previous result must survive')
    elif invalid == 'output_parent_file': (root / 'internal/job-A/bad-parent').write_bytes(b'not a directory')
    elif invalid == 'scaffold_reply': decisions['result']['reply']['subject'] = 'Draft — operator assessment pending'
    elif invalid == 'scaffold_risk': decisions['result']['summary']['risks'] = ['Result scaffold only: complete the source audit, checks and client reply before handoff.']
    path.write_text(json.dumps(decisions))
    native.calls.clear()
    destination = 'internal/job-A/bad-parent/result.json' if invalid == 'output_parent_file' else 'internal/job-A/result.json'
    with pytest.raises((ValueError, OSError)):
        compose(native, job, root, prepared['bundle'], path, destination)
    assert native.calls == []
    assert not (root / 'internal/job-A/result-source-audit.json').exists()
    if invalid == 'archive_conflict': assert archive.read_bytes() == b'previous artifact must survive'
    elif invalid == 'archive_symlink': assert archive.is_symlink()
    elif invalid not in {'output_exists', 'output_parent_file'}: assert not (root / 'archive').exists()


def test_unknown_legal_relevance_receives_canonical_undated_policy_without_classification(tmp_path):
    native, job, root = setup(tmp_path)
    prepared = prepare(native, job, root, 'internal/job-A/intake')
    policy = prepared['contract']['archive_policy']
    assert 'unresolved legal relevance uses undated' in policy['year']
    assert 'needs_review' in policy['categories'] and 'bank_statements' in policy['categories']
    editable = json.loads((root / prepared['decisions_template']['path']).read_text())
    assert editable['audit']['documents'][0]['archive_path'] is None
    assert editable['audit']['documents'][0]['disposition'] is None
    assert 'runtime attaches native context' in prepared['contract']['summary_types']['odoo_context']
    # Native calendar-year defaults do not mechanically classify/date the source.
    assert native.company['fiscalyear_last_month'] == 12


def test_exact_identifier_fact_selection_is_copied_and_original_selection_remains_durable(tmp_path):
    native, job, root = setup(tmp_path)
    prepared = prepare(native, job, root, 'internal/job-A/intake')
    path, decisions = judgments(root, prepared)
    selection = {'$source': {'text': 's1-embedded', 'line': 1, 'after': 'Source '}}
    decisions['audit']['documents'][0]['facts']['identifier'] = selection
    path.write_text(json.dumps(decisions))
    native.calls.clear()
    completed = compose(native, job, root, prepared['bundle'], path, 'internal/job-A/result.json')
    assert completed['valid'] and len(native.calls) == 6
    audit = json.loads((root / completed['audit']['path']).read_text())
    assert audit['documents'][0]['facts']['identifier'] == 'identity evidence'
    operator = audit['operator_selection']
    retained = root / operator['path']
    assert hashlib.sha256(retained.read_bytes()).hexdigest() == operator['sha256']
    assert json.loads(retained.read_text())['audit']['documents'][0]['facts']['identifier'] == selection


@pytest.mark.parametrize('selection', [
    {'$source': {'text': 's1-embedded', 'line': 1, 'after': 'Absent literal'}},
    {'$source': {'text': 's1-embedded', 'line': 2}},
    {'$source': {'text': 's1-embedded', 'line': 1, 'after': 'Source'}, 'invented': 'value'},
    {'$source': {'text': 's2-embedded', 'line': 1, 'after': 'Source '}},
])
def test_malformed_or_other_document_identifier_fact_does_no_native_dispatch(tmp_path, selection):
    native, job, root = setup(tmp_path, sources=2)
    prepared = prepare(native, job, root, 'internal/job-A/intake')
    path, decisions = judgments(root, prepared)
    decisions['audit']['documents'][0]['facts']['identifier'] = selection
    path.write_text(json.dumps(decisions))
    native.calls.clear()
    with pytest.raises(ValueError):
        compose(native, job, root, prepared['bundle'], path, 'internal/job-A/result.json')
    assert native.calls == [] and not (root / 'archive').exists()
