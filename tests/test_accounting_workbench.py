import hashlib
import importlib.util
from pathlib import Path
import pytest
from eisledger.accounting_workbench import bound_sources, select_fields, document_manifest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('native_workbench_contract', ROOT / 'odoo_addons/l10n_lu_ecdf_base/services/workbench.py')
contract = importlib.util.module_from_spec(spec)
spec.loader.exec_module(contract)


def operation():
    return {'key': 'invoice:s1', 'sources': [{'reference': 'inbox/doc.txt', 'sha256': 'a' * 64}],
        'steps': [{'id': 'create', 'model': 'account.move', 'method': 'create', 'args': [{'ref': 'ABC-001'}], 'kwargs': {}}],
        'verify': [{'model': 'account.move', 'ids': [{'$ref': 'create'}], 'fields': ['ref'], 'expected': {'ref': 'ABC-001'}}]}


def test_exact_nested_selection_escaped_names_and_missing_fields():
    value = {'sources': [{'fact/a': {'~name': '000123'}}], 'unrelated': 'large history'}
    assert select_fields(value, ['/sources/0/fact~1a/~0name']) == {'/sources/0/fact~1a/~0name': '000123'}
    with pytest.raises(ValueError, match='absent'):
        select_fields(value, ['/sources/1'])


def test_all_source_bytes_checked_before_mutation_and_escape_refused(tmp_path):
    workspace = tmp_path / 'workspace'; workspace.mkdir()
    source = workspace / 'doc.txt'; source.write_text('preserved')
    op = operation(); op['sources'] = [{'reference': 'doc.txt', 'sha256': hashlib.sha256(source.read_bytes()).hexdigest()}]
    assert bound_sources([op], workspace) == [op]
    source.write_text('changed')
    with pytest.raises(ValueError, match='mismatch'):
        bound_sources([op], workspace)
    source.write_text('preserved')
    outside = tmp_path / 'external.txt'; outside.write_bytes(source.read_bytes())
    op['sources'][0]['reference'] = '../external.txt'
    with pytest.raises(ValueError, match='inside'):
        bound_sources([op], workspace)


def test_batch_requires_sources_keys_and_exact_native_readbacks():
    assert contract.validate_operations([operation()])
    op = operation(); op['verify'] = []
    with pytest.raises(ValueError, match='readback'):
        contract.validate_operations([op])
    op = operation(); op['steps'][0]['args'] = [{'$ref': 'future'}]
    with pytest.raises(ValueError, match='earlier'):
        contract.validate_operations([op])
    with pytest.raises(ValueError, match='Distinct stable'):
        contract.validate_operations([operation(), operation()])
    op = operation(); op['steps'][0]['method'] = '_private'
    with pytest.raises(ValueError, match='public native'):
        contract.validate_operations([op])


def test_references_preserve_exact_source_identifier_and_reject_missing_results():
    assert contract.resolve([{'$ref': 'created', 'path': ['ids', 0]}], {'created': {'ids': [17]}}) == [17]
    with pytest.raises(KeyError):
        contract.resolve({'$ref': 'missing'}, {})


def test_manifest_bounds_preserve_source_hashes_and_pagination(tmp_path):
    import json
    (tmp_path / 'document-extraction.json').write_text(json.dumps({'attachments': [
        {'source_path': 'inbox/' + str(i), 'sha256': str(i), 'status': 'partial', 'warnings': ['unreadable page'], 'large_unselected_payload': 'omitted'}
        for i in range(5)]}))
    result = document_manifest(tmp_path, 2, 1)
    assert [r['source_id'] for r in result['documents']] == [2, 3]
    assert result['has_more'] and result['next_after'] == 3
    assert 'large_unselected_payload' not in result['documents'][0]


def test_delivery_folder_uses_native_noncalendar_fiscal_boundaries():
    from eisledger.accounting_workbench import fiscal_folder
    report={'scope':{'period_start':'2025-04-01','period_end':'2025-06-30'},
            'financial_year':{'date_from':'2024-07-01','date_to':'2025-06-30'}}
    assert fiscal_folder(report)=='2024-2025'
    report['financial_year']={'date_from':'2025-01-01','date_to':'2025-12-31'}
    assert fiscal_folder(report)=='2025'
    with pytest.raises(ValueError,match='projection missing'):
        fiscal_folder({'scope':report['scope']})


def pointer_error(value, pointer):
    import json
    with pytest.raises(ValueError) as caught:
        select_fields(value, [pointer])
    message = str(caught.value)
    assert message.startswith('Selected field is absent: ')
    assert len(message.encode()) <= 1024
    return message, json.loads(message.split('; diagnostics=', 1)[1])


def test_missing_array_index_reports_actual_container_length_and_immediate_paths_only():
    message, diagnostic = pointer_error({'documents': [{'facts': {'confidential': 'SECRET_VALUE'}}]}, '/documents/1/facts')
    assert diagnostic == {'parent_pointer': '/documents', 'container_type': 'array',
                          'available_child_pointers': ['/documents/0'], 'truncated': False, 'array_length': 1}
    assert 'SECRET_VALUE' not in message and 'confidential' not in message


def test_wrong_nested_key_reports_parent_without_values_or_deeper_subtrees():
    message, diagnostic = pointer_error({'documents': [{'facts': {'assessment': 'PRIVATE_ASSESSMENT',
        'record': {'hidden_key': 'SECRET_VALUE'}}}]}, '/documents/0/facts/summary')
    assert diagnostic['parent_pointer'] == '/documents/0/facts'
    assert diagnostic['available_child_pointers'] == ['/documents/0/facts/assessment', '/documents/0/facts/record']
    assert 'SECRET_VALUE' not in message and 'hidden_key' not in message and 'PRIVATE_ASSESSMENT' not in message


def test_available_keys_escape_rfc6901_and_select_literal_names_without_aliases():
    value = {'~/key': {'a/b': 7, '~n': 8, '~1': 9, '': 10}}
    _, diagnostic = pointer_error(value, '/~0~1key/missing')
    assert diagnostic['parent_pointer'] == '/~0~1key'
    paths = ['/~0~1key/a~1b', '/~0~1key/~0n', '/~0~1key/~01', '/~0~1key/']
    assert diagnostic['available_child_pointers'] == paths
    assert list(select_fields(value, paths).values()) == [7, 8, 9, 10]


@pytest.mark.parametrize('scalar,kind', [('SECRET_VALUE', 'string'), (9988123, 'number'), (True, 'boolean'), (None, 'null')])
def test_scalar_parent_reports_type_without_disclosing_value(scalar, kind):
    message, diagnostic = pointer_error({'field': scalar}, '/field/child')
    assert diagnostic == {'parent_pointer': '/field', 'container_type': kind,
                          'available_child_pointers': [], 'truncated': False}
    assert 'SECRET_VALUE' not in message and '9988123' not in message


def test_large_keysets_and_arrays_have_bounded_immediate_diagnostics():
    value = {f'key_{index}': 'SECRET_VALUE' for index in range(10000)}
    message, diagnostic = pointer_error(value, '/absent')
    assert diagnostic['key_count'] == 10000
    assert len(diagnostic['available_child_pointers']) <= 20
    assert diagnostic['truncated'] is True
    assert 'SECRET_VALUE' not in message
    _, diagnostic = pointer_error({'items': [None] * 10000}, '/items/10000')
    assert diagnostic['array_length'] == 10000
    assert diagnostic['available_child_pointers'] == [f'/items/{index}' for index in range(20)]
    assert diagnostic['truncated'] is True


def test_impossible_oversized_key_parent_and_index_never_echo_unbounded_names():
    giant = 'CONFIDENTIAL_KEY' * 2000
    message, diagnostic = pointer_error({giant: 'SECRET_VALUE', 'visible': 'OTHER_PRIVATE_VALUE'}, '/missing')
    assert giant not in message and 'CONFIDENTIAL_KEY' not in message
    assert diagnostic['available_child_pointers'] == ['/visible']
    assert diagnostic['truncated'] is True
    message, diagnostic = pointer_error({giant: {}}, '/' + giant + '/missing')
    assert 'CONFIDENTIAL_KEY' not in message and diagnostic['parent_pointer'] is None
    assert diagnostic['parent_pointer_omitted'] is True
    assert diagnostic['truncated'] is True
    _, diagnostic = pointer_error({'items': []}, '/items/' + '9' * 10000)
    assert diagnostic['parent_pointer'] == '/items' and diagnostic['array_length'] == 0


def test_multibyte_key_diagnostics_bound_utf8_bytes_including_prefix():
    _, diagnostic = pointer_error({('é' * 100) + str(index): 'SECRET_VALUE' for index in range(30)}, '/missing')
    assert diagnostic['truncated'] is True
    assert len(diagnostic['available_child_pointers']) <= 20


def test_control_character_and_unpaired_surrogate_keys_keep_encoded_error_bounded():
    key = '\x00' * 100
    message, diagnostic = pointer_error({key: {}}, '/' + key + '/missing')
    assert len(message.encode()) <= 1024
    assert diagnostic['parent_pointer_omitted'] is True
    assert '\x00' not in message
    message, diagnostic = pointer_error({'\ud800': 'SECRET_VALUE', 'visible': 'SECRET_VALUE'}, '/missing')
    assert diagnostic['available_child_pointers'] == ['/\ud800', '/visible']
    assert 'SECRET_VALUE' not in message


def test_html_readback_delegates_to_native_field_without_weakening_plain_text():
    from types import SimpleNamespace
    calls = []
    def normalize(value, record, validate):
        calls.append((value, validate))
        return '<p>Source fee</p>' if value in ('Source fee', '<p>Source fee</p>') else value
    record = SimpleNamespace(_fields={'narration': SimpleNamespace(type='html', convert_to_cache=normalize),
                                     'ref': SimpleNamespace(type='char')}, ensure_one=lambda: None)
    result = contract.compare_readback(record, 'narration', '<p>Source fee</p>', 'Source fee')
    assert result['equal'] and result['wanted'] == 'Source fee' and result['actual'] == '<p>Source fee</p>'
    assert calls == [('<p>Source fee</p>', True), ('Source fee', True)]
    assert not contract.compare_readback(record, 'narration', '<p>Changed fee</p>', 'Source fee')['equal']
    assert not contract.compare_readback(record, 'ref', '<p>Source fee</p>', 'Source fee')['equal']
