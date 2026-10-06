"""Prior observations keep their byte identity and limits; no ledger/model calls."""
import hashlib
import json
from pathlib import Path

import pytest

from eisledger.workbench_history import prior_work


def retain(root, path, content):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    raw = content.encode() if isinstance(content, str) else content
    target.write_bytes(raw)
    return {'path': path, 'sha256': hashlib.sha256(raw).hexdigest()}


def history(tmp_path, count=1):
    root = tmp_path / 'workspace'
    plan = retain(root, 'internal/job-old/operator.json', '{"actual_judgments":"retained"}')
    documents = []
    for index in range(count):
        original = retain(root, f'inbox/original-{index}.pdf', f'Preserved original {index}')
        archive = retain(root, f'archive/needs_review/undated/source-{index}.pdf', f'Preserved original {index}')
        documents.append({'source_id': index + 1, 'source_path': original['path'],
                          'sha256': original['sha256'], 'archive_path': archive['path'],
                          'disposition': 'needs_review', 'page_count': 3,
                          'facts': {'assessment': 'Identity relevance unresolved',
                                    'reference/printed~': 'SOURCE-001', 'uncertain': None},
                          'reviewed_pages': [1], 'unreadable_pages': [3], 'unreviewed_pages': [2]})
    value = {'accounting_calculations': 'Odoo only', 'source_message_id': '<old>',
             'documents': documents, 'operator_selection': plan,
             'checks': {'visual': 'Operator explicitly reviewed first page'},
             'exceptions': [{'owner': 'internal', 'reason': 'Unsupported native operation'}],
             'scope_assessment': {'relevance': 'Unresolved'}, 'review_limits': {'expert': 'not performed'}}
    audit = retain(root, 'internal/job-old/audit.json', json.dumps(value))
    return root, value, audit


def test_prior_evidence_matches_current_hash_without_reclassifying_or_reviewing(tmp_path):
    root, value, audit = history(tmp_path)
    source = {'source_id': 9, 'source_path': 'inbox/new-occurrence.pdf', 'sha256': value['documents'][0]['sha256']}
    projection, refs = prior_work(root, '<new>', [source])
    row = projection['audits'][0]
    doc = row['documents'][0]
    assert row['evidence'] == audit
    assert row['operator_selection'] == value['operator_selection']
    assert doc['current_source_matches'] == [{'source_id': 9, 'source_path': source['source_path']}]
    assert doc['prior_operator_coverage'] == {
        'reviewed_pages': [1], 'unreadable_pages': [3], 'unreviewed_pages': [2]}
    assert doc['facts']['uncertain'] is None and doc['facts']['reference/printed~'] == 'SOURCE-001'
    assert doc['exact_fields']['facts'] == '/documents/0/facts'
    assert doc['visual_review_reused'] is False
    assert not {'ready', 'current_treatment', 'current_classification'} & set(doc)
    assert {ref['path'] for ref in refs} == {
        audit['path'], value['operator_selection']['path'], doc['source_path'], doc['archive_path']}
    assert 'current relevance' in projection['semantics']


def test_intake_retains_new_instructions_when_same_original_has_prior_observations(tmp_path):
    from test_workbench_intake import setup, judgments
    from eisledger.workbench_intake import prepare, compose
    native, job, root = setup(tmp_path)
    first = prepare(native, job, root, 'internal/old/intake')
    decisions, _ = judgments(root, first)
    compose(native, job, root, first['bundle'], decisions, 'internal/old/result.json')
    message = json.loads((job / 'job.json').read_text())
    message['message'].update(message_id='<new>', text='The same attachment belongs to another legal entity; reassess relevance.')
    (job / 'job.json').write_text(json.dumps(message))
    second = prepare(native, job, root, 'internal/new/intake')
    assert second['sources']['current_request']['text'] == message['message']['text']
    earlier = second['prior_work']['audits'][0]['documents'][0]
    assert earlier['current_source_matches'][0]['source_id'] == 1
    assert earlier['visual_review_reused'] is False
    current = json.loads((root / second['decisions_template']['path']).read_text())
    assert current['audit']['documents'][0]['disposition'] is None
    assert current['audit']['documents'][0]['reviewed_pages'] is None
    assert all(call[1] in {'inspect', 'search_count'} for call in native.calls)


@pytest.mark.parametrize('changed', ['original', 'archive', 'operator'])
def test_changed_evidence_is_unknown_history_and_never_missing_client_input(tmp_path, changed):
    root, value, _ = history(tmp_path)
    doc = value['documents'][0]
    path = {'original': doc['source_path'], 'archive': doc['archive_path'],
            'operator': value['operator_selection']['path']}[changed]
    (root / path).write_bytes(b'Changed after earlier review')
    projection, refs = prior_work(root, '<new>')
    assert not projection['audits'] and not refs
    assert 'unknown' in projection['unreadable'][0]['reason']
    assert 'client' not in projection['unreadable'][0]['reason']


def test_symlinked_evidence_cannot_be_admitted_even_with_matching_bytes(tmp_path):
    root, value, _ = history(tmp_path)
    path = root / value['documents'][0]['source_path']
    target = tmp_path / 'external.pdf'
    target.write_bytes(path.read_bytes())
    path.unlink()
    path.symlink_to(target)
    projection, refs = prior_work(root, '<new>')
    assert not projection['audits'] and not refs and projection['unreadable']


def test_changed_audit_during_read_is_not_accepted(tmp_path, monkeypatch):
    root, _, audit = history(tmp_path)
    from eisledger import workbench_history
    original = workbench_history.verified_bytes

    def changed_before_verification(workspace, evidence):
        if evidence.path == audit['path']:
            (root / audit['path']).write_text('{}')
        return original(workspace, evidence)

    monkeypatch.setattr(workbench_history, 'verified_bytes', changed_before_verification)
    projection, refs = prior_work(root, '<new>')
    assert not projection['audits'] and not refs and projection['unreadable']


def test_no_operator_plan_or_archive_retention_is_not_visual_proof(tmp_path):
    root, value, audit = history(tmp_path)
    value['operator_selection'] = None
    value['documents'][0]['archive_path'] = None
    (root / audit['path']).write_text(json.dumps(value))
    row = prior_work(root, '<new>')[0]['audits'][0]
    assert row['operator_selection'] is None and 'not retained' in row['operator_selection_status']
    assert row['documents'][0]['archive_evidence'] is None
    assert row['documents'][0]['visual_review_reused'] is False
    assert row['prior_missing_information']['status'] == 'unknown'
    assert row['prior_missing_information']['value'] is None


def questions_in_plan(root, value, audit, info):
    selected = {'result': {'summary': {'missing_information': info}}}
    value['operator_selection'] = retain(root, value['operator_selection']['path'], json.dumps(selected, ensure_ascii=False))
    (root / audit['path']).write_text(json.dumps(value))


def test_previous_questions_copy_verified_operator_selection_without_answered_state(tmp_path):
    root, value, audit = history(tmp_path)
    questions = ['Confirm legal relevance.', 'Provide evidence\nfor the unresolved period.']
    questions_in_plan(root, value, audit, questions)
    projected, refs = prior_work(root, '<new>')
    selected = projected['audits'][0]['prior_missing_information']
    assert selected['value'] == questions and selected['status'] == 'retained'
    assert selected['evidence'] == value['operator_selection']
    assert selected['exact_pointer'] == '/result/summary/missing_information'
    assert 'no current answered state inferred' in selected['meaning']
    assert not {'answered', 'open_questions', 'current_missing_information'} & set(selected)
    assert value['operator_selection'] in refs


@pytest.mark.parametrize('info', [None, {'invented': 'question'}, [42]])
def test_missing_or_untyped_operator_question_field_is_unknown(tmp_path, info):
    root, value, audit = history(tmp_path)
    questions_in_plan(root, value, audit, info)
    questions = prior_work(root, '<new>')[0]['audits'][0]['prior_missing_information']
    assert questions['status'] == 'unknown' and questions['value'] is None


def test_long_question_projection_and_large_plan_have_exact_unknown_fallback(tmp_path):
    root, value, audit = history(tmp_path)
    questions_in_plan(root, value, audit, ['Actual unresolved detail ' * 100])
    projection = prior_work(root, '<new>')[0]
    questions = projection['audits'][0]['prior_missing_information']
    assert questions['value'] == {'truncated': True, 'exact_pointer': '/result/summary/missing_information'}
    assert len(json.dumps(projection, ensure_ascii=False).encode()) <= 8000
    plan = {'result': {'summary': {'missing_information': ['A retained question']}}, 'large': 'x' * (1024 * 1024)}
    value['operator_selection'] = retain(root, value['operator_selection']['path'], json.dumps(plan))
    (root / audit['path']).write_text(json.dumps(value))
    questions = prior_work(root, '<new>')[0]['audits'][0]['prior_missing_information']
    assert questions['status'].startswith('unknown') and questions['value'] is None


def test_same_message_skipped_and_extraction_success_cannot_infer_prior_review(tmp_path):
    root, _, _ = history(tmp_path)
    retain(root, 'internal/extraction.json', '{"status":"processed","sha256":"' + 'a' * 64 + '"}')
    projection, refs = prior_work(root, '<old>')
    assert not projection['audits'] and not refs


def test_legacy_ad_hoc_audit_is_unknown_history_not_no_prior_work(tmp_path):
    root = tmp_path / 'workspace'
    retain(root, 'internal/evidence/document-audit.json', json.dumps({
        'reviewed_sources': [{'path': 'inbox/source.pdf', 'reviewed_pages': [1]}],
        'message_id': '<old>', 'native_verification': {}}))
    projection, refs = prior_work(root, '<new>')
    assert not projection['audits'] and not refs
    assert 'layout unsupported' in projection['unreadable'][0]['reason']
    assert 'unknown' in projection['unreadable'][0]['reason']


def test_matching_sources_are_prioritized_with_original_exact_pointers_and_bounds(tmp_path):
    root, value, _ = history(tmp_path, 10)
    match = value['documents'][9]
    projection, refs = prior_work(root, '<new>', [{'sha256': match['sha256'], 'source_id': 2,
                                                  'source_path': 'inbox/current.pdf'}],
                                  max_documents=2, max_bytes=4000)
    row = projection['audits'][0]
    assert row['documents'][0]['sha256'] == match['sha256']
    assert row['documents'][0]['exact_fields']['facts'] == '/documents/9/facts'
    assert row['documents_has_more']
    assert len(json.dumps(projection, ensure_ascii=False).encode()) <= 4000
    # A truncated projection still validates every prior source byte.
    assert len(refs) == 22


def test_fact_and_coverage_truncation_preserve_exact_fields_and_unknowns(tmp_path):
    root, value, audit = history(tmp_path)
    doc = value['documents'][0]
    doc['facts']['large/field~'] = 'large evidence ' * 100
    doc['page_count'] = None
    doc['unreviewed_pages'] = None
    (root / audit['path']).write_text(json.dumps(value))
    projected = prior_work(root, '<new>')[0]['audits'][0]['documents'][0]
    assert projected['facts']['large/field~'] == {
        'truncated': True, 'exact_pointer': '/documents/0/facts/large~1field~0'}
    assert projected['prior_operator_coverage']['unreviewed_pages'] is None


def test_scan_limit_and_unreadable_history_remain_explicit(tmp_path):
    root, _, _ = history(tmp_path)
    retain(root, 'internal/recent-invalid.json', 'not valid JSON')
    projection, _ = prior_work(root, '<new>', max_files=1)
    assert projection['has_more'] and projection['unreadable']
    projection, refs = prior_work(root, '<new>', max_scan_bytes=1)
    assert projection['has_more'] and not refs


def test_prior_evidence_byte_bound_preserves_unknown_and_does_not_repeat_reads(tmp_path, monkeypatch):
    root, value, _ = history(tmp_path)
    from eisledger import workbench_history
    called = []
    original = workbench_history.verified_bytes

    def record(workspace, evidence):
        called.append(evidence.path)
        return original(workspace, evidence)

    monkeypatch.setattr(workbench_history, 'verified_bytes', record)
    projection, refs = prior_work(root, '<new>', max_evidence_bytes=1)
    assert projection['has_more'] and not refs
    assert projection['unreadable'][0]['evidence_limit_reached']
    assert called == []


def test_late_unreadable_files_cannot_expand_a_valid_projection_past_bound(tmp_path):
    root, _, _ = history(tmp_path)
    for index in range(12):
        retain(root, 'internal/' + ('x' * 90) + str(index) + '.json', 'invalid')
    projection, _ = prior_work(root, '<new>', max_bytes=1800)
    assert len(json.dumps(projection, ensure_ascii=False).encode()) <= 1800
    assert projection['unreadable_has_more'] or projection['has_more']


@pytest.mark.parametrize('coverage', [{'reviewed_pages': [1, 1]}, {'reviewed_pages': [4]},
                                     {'reviewed_pages': [3]}, {'unreviewed_pages': 'all'}])
def test_invalid_or_conflicting_prior_page_claims_are_unknown(tmp_path, coverage):
    root, value, audit = history(tmp_path)
    value['documents'][0].update(coverage)
    (root / audit['path']).write_text(json.dumps(value))
    projection, refs = prior_work(root, '<new>')
    assert not projection['audits'] and not refs and projection['unreadable']


def test_new_decision_questions_resolve_exception_references_and_all_advertised_pointers(tmp_path):
    from eisledger.workbench_inspect import saved_projection
    root, value, audit = history(tmp_path)
    authored = {'bundle': {}, 'commands': {}, 'previous': None, 'decisions': {
        'missing': ['Confirm the legal entity.', {'exception': 'bank/owner~'}],
        'exceptions': {'bank/owner~': {'message': 'Whose bank account is this?', 'owner': 'client'}}}}
    value['operator_selection'] = retain(root, value['operator_selection']['path'], json.dumps(authored))
    (root / audit['path']).write_text(json.dumps(value))
    selected = prior_work(root, '<new>')[0]['audits'][0]['prior_missing_information']
    assert selected['status'] == 'retained'
    assert selected['value'] == ['Confirm the legal entity.', 'Whose bank account is this?']
    pointers = [selected['exact_pointer'], *selected['value_pointers']]
    projection = saved_projection(root, selected['evidence']['path'], pointers, selected['evidence']['sha256'])
    assert projection['selected'][selected['exact_pointer']] == authored['decisions']['missing']
    assert [projection['selected'][p] for p in selected['value_pointers']] == selected['value']
    argv = selected['inspect_argv']
    assert argv[argv.index('--field') + 1] == selected['exact_pointer']
    assert argv[argv.index('--sha256') + 1] == selected['evidence']['sha256']


@pytest.mark.parametrize('decisions', [
    {}, {'missing': [{'exception': 'absent'}]},
    {'missing': [{'exception': 'bad'}], 'exceptions': {'bad': {'message': 7}}},
    {'missing': [17]},
])
def test_unsupported_or_broken_questions_never_advertise_nonexistent_pointer(tmp_path, decisions):
    root, value, audit = history(tmp_path)
    value['operator_selection'] = retain(root, value['operator_selection']['path'], json.dumps({'decisions': decisions}))
    (root / audit['path']).write_text(json.dumps(value))
    selected = prior_work(root, '<new>')[0]['audits'][0]['prior_missing_information']
    assert selected['status'] == 'unknown' and selected['exact_pointer'] is None
    assert 'inspect_argv' not in selected
