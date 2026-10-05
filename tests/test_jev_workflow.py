"""Deterministic delegation, compact questions, batch continuity and recovery."""
import hashlib
import json
from pathlib import Path

import pytest

from eisledger.jev_specialists import save, work_folder
from eisledger.jev_workflow import current_sources, prepare_current, questions, resolve_current, recover_current, install_skill


def inputs(tmp_path):
    workspace, job = tmp_path / 'workspace', tmp_path / 'job'
    workspace.mkdir(); job.mkdir(); (workspace / 'inbox').mkdir()
    rows = []
    for index in range(3):
        original = workspace / 'inbox' / f'source-{index}.pdf'
        original.write_bytes(f'original evidence {index}'.encode())
        image = job / f'page-{index}.jpg'; image.write_bytes(b'image')
        rows.append({'source_path': str(original), 'sha256': hashlib.sha256(original.read_bytes()).hexdigest(),
                     'page_images': [str(image)], 'page_count': 1})
    save(job / 'document-extraction.json', {'attachments': rows})
    save(job / 'job.json', {'id': 'job-1', 'tenant': {'id': 'opaque_tenant', 'odoo_database': 'isolated_database'},
                          'message': {'body': 'Prepare supported originals'}})
    return workspace, job


class NoRpc:
    def execute_kw(self, *args):
        raise AssertionError('Local preparation/questions need no native RPC in the fake runner')


def fake_prepare(request, backend):
    items, plans = [], []
    fact = {'value': 'Retained service', 'source': {'quote': 'Printed service evidence', 'page': 1,
                                                'evidenceKind': 'model_structured_extraction'}}
    for index, document in enumerate(request['documents']):
        source = document['sourcePath']
        blockers = [{'id': f'question-{index}-{component}', 'source': source, 'dependency': 'a' * 64,
                     'component': component, 'state': 'needs_attention', 'owner': 'sol',
                     'reason': 'uncertain', 'question': 'Select the supported installed treatment',
                     'choices': [{'id': 'choice:1', 'label': 'Installed eligible choice'}],
                     'scores': [{'minimum': .5}], 'evidence': {'facts': {'reference': fact}, 'line': {'description': fact}}}
                    for component in ('account', 'tax')] if index == 0 else []
        items.append({'source': source, 'state': 'needs_review' if blockers else 'prepared',
                      'confidence': .5 if blockers else .99, 'blockers': blockers})
        plans.append({'key': 'source:' + source, 'sources': [{'reference': source, 'sha256': document['sourceSha256']}]})
    return {'state': 'partial', 'items': items, 'plan': {'operations': plans}}


def test_source_ids_are_original_hashes_not_names_ordinals_or_unknown_cross_job_handles(tmp_path):
    workspace, job = inputs(tmp_path)
    before = current_sources(workspace, job)
    rows = json.loads((job / 'document-extraction.json').read_text())['attachments']
    path = Path(rows[0]['source_path']); renamed = path.with_name('renamed.pdf'); path.rename(renamed)
    rows[0]['source_path'] = str(renamed)
    save(job / 'document-extraction.json', {'attachments': list(reversed(rows))})
    after = current_sources(workspace, job)
    assert {d['id'] for d in before} == {d['id'] for d in after}
    assert current_sources(workspace, job, [before[0]['id']])[0]['id'] == before[0]['id']
    with pytest.raises(ValueError, match='source IDs'):
        current_sources(workspace, job, ['f' * 64])
    renamed.write_bytes(b'changed bytes')
    with pytest.raises(ValueError, match='manifest'):
        current_sources(workspace, job)


def test_prepare_selects_current_manifest_and_returns_questions_without_sol_extracting_or_repeated_context(tmp_path):
    workspace, job = inputs(tmp_path)
    calls = []
    def runner(request, backend):
        calls.append(request); return fake_prepare(request, backend)
    packet = prepare_current(NoRpc(), workspace, job, runner=runner)
    assert len(calls[0]['documents']) == 3 and calls[0]['prepare_only'] is True
    assert calls[0]['workers'] == 4
    assert len(packet['questions']) == 2
    assert len(packet['contexts']) == 1 and len(packet['quotations']) == 1
    assert packet['items'][0]['confidence'] == .5
    assert packet['items'][0]['source_id'] == calls[0]['documents'][0]['id']
    again = prepare_current(NoRpc(), workspace, job, runner=runner)
    assert packet == again and len(calls) == 1
    first_page = questions(workspace, packet['work_id'], limit=1)
    assert first_page['question_page']['next_offset'] == 1
    assert questions(workspace, packet['work_id'], offset=1)['questions'][0]['id'] == 'question-0-tax'
    scoped = questions(workspace, packet['work_id'], question_id='question-0-account')
    assert scoped['response_scope'] == 'question' and len(scoped['items']) == 1
    assert scoped['counts'] == {'needs_review': 1, 'prepared': 2}
    assert scoped['execution_state'] == 'completed'


def test_batch_answers_continue_source_once_retain_siblings_and_plans_and_do_not_inflate_confidence(tmp_path):
    workspace, job = inputs(tmp_path)
    packet = prepare_current(NoRpc(), workspace, job, runner=fake_prepare)
    answers = [{'id': q['id'], 'choice': 'choice:1', 'because': 'Supported by retained evidence'} for q in packet['questions']]
    calls = []
    def resume(request, backend):
        calls.append(request)
        assert len(request['documents']) == 1
        retained = json.loads((backend.folder / 'resolutions.json').read_text())
        assert set(retained) == {'question-0-account', 'question-0-tax'}
        doc = request['documents'][0]
        return {'state': 'completed', 'items': [{'source': doc['sourcePath'], 'state': 'prepared', 'confidence': .5}],
                'plan': {'operations': [{'key': 'source:' + doc['sourcePath'], 'sources': [{'reference': doc['sourcePath'], 'sha256': doc['sourceSha256']}]}]}}
    outcome = resolve_current(NoRpc(), workspace, packet['work_id'], answers, runner=resume)
    assert len(calls) == 1
    assert outcome['counts'] == {'prepared': 3} and outcome['questions'] == []
    assert [i['confidence'] for i in outcome['items']] == [.5, .99, .99]
    folder = work_folder(workspace.resolve(), packet['work_id'])
    assert len(json.loads((folder / 'plan.json').read_text())['operations']) == 3
    assert resolve_current(NoRpc(), workspace, packet['work_id'], answers, runner=resume) == outcome
    assert len(calls) == 1


def test_invalid_second_choice_does_not_partially_record_first_answer(tmp_path):
    workspace, job = inputs(tmp_path)
    packet = prepare_current(NoRpc(), workspace, job, runner=fake_prepare)
    answers = [{'id': q['id'], 'choice': 'choice:1' if index == 0 else 'invented', 'because': 'Reason'}
               for index, q in enumerate(packet['questions'])]
    with pytest.raises(ValueError, match='installed candidate'):
        resolve_current(NoRpc(), workspace, packet['work_id'], answers)
    folder = work_folder(workspace.resolve(), packet['work_id'])
    assert not (folder / 'resolutions.json').exists()


def test_failed_batch_recovers_only_affected_sources_with_same_resolutions_and_sibling_evidence(tmp_path):
    workspace, job = inputs(tmp_path)
    packet = prepare_current(NoRpc(), workspace, job, runner=fake_prepare)
    answers = [{'id': q['id'], 'choice': 'choice:1', 'because': 'Retained evidence'} for q in packet['questions']]
    def fail(request, backend): raise TimeoutError('Interrupted preparation')
    with pytest.raises(TimeoutError):
        resolve_current(NoRpc(), workspace, packet['work_id'], answers, runner=fail)
    def resume(request, backend):
        assert len(request['documents']) == 1
        doc = request['documents'][0]
        assert len(json.loads((backend.folder / 'resolutions.json').read_text())) == 2
        return {'state': 'completed', 'items': [{'source': doc['sourcePath'], 'state': 'prepared', 'confidence': .5}]}
    recovered = recover_current(NoRpc(), workspace, packet['work_id'], runner=resume)
    assert recovered['counts'] == {'prepared': 3}
    assert recovered['items'][0]['confidence'] == .5


def test_transient_root_failure_discloses_stable_work_id_then_recovers(tmp_path):
    workspace, job = inputs(tmp_path)
    def fail(request, backend): raise TimeoutError('Native context unavailable')
    packet = prepare_current(NoRpc(), workspace, job, runner=fail)
    assert packet['state'] == 'failed_before_mutation'
    result = recover_current(NoRpc(), workspace, packet['work_id'], runner=fake_prepare)
    assert result['work_id'] == packet['work_id'] and len(result['questions']) == 2


def test_skill_is_discoverable_in_agent_code_home_without_overwriting_other_skill(tmp_path):
    assets = tmp_path / 'assets'; source = assets / 'skills/jev-document-treatment'
    source.mkdir(parents=True); (source / 'SKILL.md').write_text('Owned skill')
    home = tmp_path / 'agent-code-home'
    target = install_skill(home, assets)
    assert (target / 'SKILL.md').read_text() == 'Owned skill'
    assert install_skill(home, assets) == target
    target.unlink(); target.mkdir(); (target / 'SKILL.md').write_text('Other skill')
    with pytest.raises(ValueError, match='preserve'):
        install_skill(home, assets)


def test_uncertain_native_outcome_blocks_batch_semantic_updates_before_any_resolution(tmp_path):
    workspace, job = inputs(tmp_path)
    packet = prepare_current(NoRpc(), workspace, job, runner=fake_prepare)
    folder = work_folder(workspace.resolve(), packet['work_id'])
    source = current_sources(workspace, job)[0]
    save(folder / 'pending.json', [{'key': 'uncertain-operation',
        'sources': [{'reference': source['sourcePath'], 'sha256': source['sourceSha256']}]}])
    class Uncertain:
        def execute_kw(self, model, method, args, kwargs):
            assert method == 'status'
            return {'operations': []}
    answers = [{'id': q['id'], 'choice': 'choice:1', 'because': 'Source evidence'} for q in packet['questions']]
    result = resolve_current(Uncertain(), workspace, packet['work_id'], answers)
    assert result['state'] == 'needs_recovery'
    assert not (folder / 'resolutions.json').exists()
