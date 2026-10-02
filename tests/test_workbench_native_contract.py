"""Metadata-only guidance must not introduce accounting defaults or dispatch."""
from copy import deepcopy
import json

import pytest

from eisledger.accounting_workbench import select_fields
from eisledger.workbench_help import TOPICS, help_contract
from eisledger.workbench_native_contract import MAX_CONTRACT_BYTES, native_work_contract
from eisledger.workbench_recipes import compile_records


def contract(tmp_path, destination='internal/job_a/native-work'):
    return native_work_contract(tmp_path, destination,
        source_manifest={'path': '/run/job/document-extraction.json', 'sha256': 'a' * 64})


def test_bounded_exact_argv_and_manifest_selection_do_not_write_or_query(tmp_path):
    value = contract(tmp_path)
    assert len(json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode()) <= MAX_CONTRACT_BYTES
    assert list(tmp_path.iterdir()) == []
    assert value['commands']['apply_recipes'] == [
        'eisledger-odoo', 'apply', 'internal/job_a/native-work/native-records-01.json',
        '--recipes', '--save', 'internal/job_a/native-work/native-receipts-01.json']
    assert value['commands']['candidate_context'] == [
        'eisledger-odoo', 'inspect', '--query-file', 'internal/job_a/native-work/native-query-01.json',
        '--save', 'internal/job_a/native-work/native-candidates-01.json']
    assert value['commands']['artifact_check'] == [
        'eisledger-odoo', 'artifact-check',
        'internal/job_a/native-work/native-settlement-01.json', '--output',
        'internal/job_a/native-work/native-inspection-01']
    assert value['sources']['manifest']['sha256'] == 'a' * 64
    assert value['sources']['pointer'] == '/attachments'
    assert 'source_path' in value['sources']['selection'] and 'sha256' in value['sources']['selection']
    assert value['commands']['work'] == ['eisledger-odoo', 'work', '-', '--output', 'internal/job_a/native-work/native-work-01']
    assert 'recipe_template' not in value
    for argv in value['help'].values():
        assert argv[:2] == ['eisledger-odoo', 'workbench-help']
        split = argv.index('--field')
        topics = argv[2:split]
        assert set(topics) <= set(TOPICS)
        switches = argv[split:]
        assert switches[::2] == ['--field'] * (len(switches) // 2)
        full = ({'topics': {topic: help_contract(topic) for topic in topics}}
                if len(topics) > 1 else help_contract(topics[0]))
        selected = select_fields(full, switches[1::2])
        assert set(selected) == set(switches[1::2])
        assert all(isinstance(item, dict) for item in selected.values())


def test_unedited_template_cannot_compile_or_guess_record_ids(tmp_path):
    value = contract(tmp_path)
    assert 'recipe_template' not in value
    assert value['candidate_query']['envelope']['candidate_context']['direction'] not in {'purchase', 'sale'}


def test_exact_help_selections_fit_realistic_bootstrap_job_path(tmp_path):
    value = contract(tmp_path, 'internal/job_12345678901234567890/bootstrap/native-work')
    assert len(json.dumps(value, ensure_ascii=False).encode()) <= MAX_CONTRACT_BYTES
    assert value['help']['source_audit'][-6:] == [
        '--field', '/request', '--field', '/fact_selections', '--field', '/preview_review']
    assert value['help']['generic_apply'][-2:] == ['--field', '/request_schema']
    assert value['help']['coverage'][-2:] == ['--field', '/coverage_apply']
    preview = select_fields(help_contract('audit'), ['/preview_review'])['/preview_review']
    assert preview['inspection'] == 'internal/INSPECTION/inspection.json'
    assert preview['all_supplied_previews'] is True
    assert 'Mechanical' in value['review'] and 'actual coverage' in value['review']


@pytest.mark.parametrize('model,ids,values,actions', [
    ('account.move', None, {'ref': 'Printed source reference'}, []),
    ('hr.payslip', [17], {'name': 'Source payroll period'}, ['compute_sheet']),
    ('lu.annual.accounts', [23], {'average_staff_confirmed': True}, []),
])
def test_explicit_substitutions_use_unchanged_existing_compiler(tmp_path, model, ids, values, actions):
    plan = {'records': [{'key': 'CHOOSE', 'sources': [], 'model': 'CHOOSE', 'ids': 'CHOOSE',
                         'values': {}, 'actions': [], 'expected': {}}]}
    recipe = plan['records'][0]
    recipe.update(key='actual-source:input-v1', sources=[{'reference': 'inbox/source.pdf', 'sha256': 'b' * 64}],
        model=model, ids=ids, values=values, actions=actions, expected={})
    before = deepcopy(plan)
    operation, = compile_records(plan)
    assert plan == before
    assert operation['sources'] == recipe['sources']
    assert operation['steps'][0]['model'] == model
    assert operation['steps'][0]['args'][-1] == values
    assert operation['verify'][0]['expected'] == values
    assert not any(field.startswith('amount_') for field in operation['verify'][0]['expected'])


def test_selected_source_lines_keep_existing_atomic_child_cardinality_and_readbacks(tmp_path):
    plan = {'records': [{'key': 'CHOOSE', 'sources': [], 'model': 'CHOOSE', 'ids': 'CHOOSE',
                         'values': {}, 'actions': [], 'expected': {}}]}
    recipe = plan['records'][0]
    source_line = {'name': 'Original printed line', 'quantity': 2, 'price_unit': 15,
                   'account_id': 23, 'tax_ids': [[6, 0, [5]]]}
    recipe.update(key='actual-source:lines-v1',
        sources=[{'reference': 'inbox/source.pdf', 'sha256': 'b' * 64}],
        model='account.move', ids=None,
        values={'ref': 'Original invoice reference', 'invoice_line_ids': [[0, 0, source_line]]},
        actions=[], expected={}, children={'invoice_line_ids': {
            'model': 'account.move.line', 'fields': ['price_total'], 'expected': [{}]}})
    operation, = compile_records(plan)
    assert operation['steps'][0]['args'][0]['invoice_line_ids'] == [[0, 0, source_line]]
    assert len(operation['verify'][0]['expected']['invoice_line_ids']) == 1
    assert operation['verify'][1]['expected']['tax_ids'] == [5]
    assert operation['verify'][1]['expected']['price_unit'] == 15
    assert 'price_total' in operation['verify'][1]['fields']
    assert 'price_total' not in operation['verify'][1]['expected']
    recipe['children']['invoice_line_ids']['expected'] = []
    with pytest.raises(ValueError, match='Every explicitly created source line'):
        compile_records(plan)


@pytest.mark.parametrize('filename', [
    'native-query-01.json', 'native-candidates-01.json', 'native-records-01.json',
    'native-receipts-01.json', 'native-settlement-01.json', 'native-status-01.json',
    'native-inspection-01',
    'native-work-01',
])
def test_existing_command_file_is_recovery_not_overwrite_or_retry(tmp_path, filename):
    directory = tmp_path / 'internal/job_a/native-work'
    directory.mkdir(parents=True)
    existing = directory / filename
    existing.write_text('retained original receipt')
    with pytest.raises(FileExistsError, match='inspect exact prior evidence'):
        contract(tmp_path)
    assert existing.read_text() == 'retained original receipt'
    assert list(directory.iterdir()) == [existing]


def test_new_absolute_and_relative_job_private_paths_match(tmp_path):
    assert contract(tmp_path) == contract(tmp_path, tmp_path / 'internal/job_a/native-work')
    assert contract(tmp_path, 'internal/job_b/native-work')['commands']['apply_recipes'][2] != contract(tmp_path)['commands']['apply_recipes'][2]


@pytest.mark.parametrize('destination', ['reports/job_a', '../outside', 'internal/../outside'])
def test_nonprivate_or_escaping_paths_are_rejected(tmp_path, destination):
    with pytest.raises(ValueError):
        contract(tmp_path, destination)


def test_symlinked_private_parent_is_rejected(tmp_path):
    outside = tmp_path / 'elsewhere'
    outside.mkdir()
    (tmp_path / 'internal').symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError, match='symlinks'):
        contract(tmp_path)


@pytest.mark.parametrize('manifest', [
    {}, {'path': '/run/job/document-extraction.json', 'sha256': 'not-a-hash'},
    {'path': '/run/job/other.json', 'sha256': 'a' * 64},
    {'path': '/run/job/document-extraction.json', 'sha256': 'a' * 64, 'classified': True},
])
def test_only_current_manifest_evidence_shape_is_accepted(tmp_path, manifest):
    with pytest.raises(ValueError, match='current prepared document-manifest'):
        native_work_contract(tmp_path, 'internal/job_a/native-work', source_manifest=manifest)


def test_oversized_metadata_is_rejected_without_truncating_actual_argv(tmp_path):
    with pytest.raises(ValueError, match='budget|4KiB'):
        contract(tmp_path, 'internal/job_' + 'x' * 160)
    assert list(tmp_path.iterdir()) == []
