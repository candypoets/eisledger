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
