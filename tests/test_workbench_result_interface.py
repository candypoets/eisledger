"""Operator-facing saved result selection; all artifacts are disposable."""
import json
import sys
from copy import deepcopy

import pytest

from eisledger import odoo_cli
from eisledger.workbench_artifacts import save_private
from eisledger.workbench_results import inspect_result, result_handle
from test_workbench_receipts import receipt, status


def saved(tmp_path, value):
    return result_handle(save_private(tmp_path, 'internal/test.json', value))


@pytest.mark.parametrize('envelope', ['apply', 'status', 'bank'])
def test_one_selector_contract_recovers_values_from_every_receipt_envelope(tmp_path, envelope):
    original = receipt()
    original['readbacks'][0]['records'][0]['ref'] = '00017'
    wrapped = {'apply': {'receipts': [original]}, 'status': status(original),
               'bank': {'status': 'existing_native_reconciliation', 'receipt': status(original)['operations'][0]}}[envelope]
    handle = saved(tmp_path, wrapped)
    before = (tmp_path / 'internal/test.json').read_bytes()
    listing = inspect_result(tmp_path, handle)
    assert listing['operations'][0]['key'] == original['key']
    selected = inspect_result(tmp_path, handle, operation=original['key'], model='account.move', fields=['id', 'ref'])
    assert selected['state'] == 'verified'
    assert selected['array_view']['rows'] == [{'id': 7, 'ref': '00017'}]
    assert (tmp_path / 'internal/test.json').read_bytes() == before


def test_blocked_operation_retains_reason_without_verified_conversion(tmp_path):
    row = receipt(); row.update(state='blocked', reason='missing input', readbacks=[])
    handle = saved(tmp_path, {'receipts': [row]})
    result = inspect_result(tmp_path, handle, operation=row['key'])
    assert result['selected']['/receipts/0']['state'] == 'blocked'
    assert result['selected']['/receipts/0']['reason'] == 'missing input'
    with pytest.raises(ValueError):
        inspect_result(tmp_path, handle, operation=row['key'], fields=['id'])


@pytest.mark.parametrize('selection', [{'operation': 'missing'}, {'model': 'wrong'}, {'fields': ['invented']}, {'ids': [88]}])
def test_missing_selection_never_substitutes_or_queries(tmp_path, selection):
    handle = saved(tmp_path, {'receipts': [receipt()]})
    with pytest.raises(ValueError): inspect_result(tmp_path, handle, **selection)


def test_saved_record_pages_distinguish_local_and_native_coverage(tmp_path):
    handle = saved(tmp_path, {'model': 'account.move', 'records': [{'id': i, 'ref': str(i)} for i in range(1, 4)],
                              'count': 3, 'has_more': True, 'next_after': 3})
    page = inspect_result(tmp_path, handle, fields=['id'], limit=2)
    assert page['array_view']['rows'] == [{'id': 1}, {'id': 2}]
    assert page['array_view']['next_after'] == 2 and page['native_coverage']['next_after'] == 3
    following = inspect_result(tmp_path, handle, fields=['id'], limit=2, after=2)
    assert following['array_view']['rows'] == [{'id': 3}]
    assert not following['array_view']['has_more'] and following['native_coverage']['has_more']
    assert inspect_result(tmp_path, handle, ids=[3])['array_view']['rows'] == [{'id': 3, 'ref': '3'}]


def test_hash_path_and_symlink_rejections(tmp_path):
    handle = saved(tmp_path, {'records': []})
    target = tmp_path / 'internal/test.json'
    target.write_text('{}')
    with pytest.raises(ValueError, match='bytes differ'): inspect_result(tmp_path, handle)
    target.unlink(); target.symlink_to(tmp_path / 'elsewhere')
    with pytest.raises(ValueError, match='symlinks'): inspect_result(tmp_path, handle)
    with pytest.raises(ValueError): inspect_result(tmp_path, '../outside@' + 'a' * 64)


def test_cli_result_uses_no_client_and_generic_objects_list_actual_pointers(tmp_path, monkeypatch, capsys):
    handle = saved(tmp_path, {'prior/work': {'fact': '000123'}})
    monkeypatch.setenv('EISLEDGER_WORKSPACE', str(tmp_path))
    monkeypatch.delenv('EISLEDGER_JOB_DIR', raising=False)
    monkeypatch.setattr(odoo_cli, '_recorded_client', lambda *a, **kw: pytest.fail('No RPC'))
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'result', handle])
    odoo_cli.main()
    assert json.loads(capsys.readouterr().out)['fields'][0]['pointer'] == '/prior~1work'
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'result', handle, '--field', '/prior~1work/fact'])
    odoo_cli.main()
    assert json.loads(capsys.readouterr().out)['selected']['/prior~1work/fact'] == '000123'


@pytest.mark.parametrize('value', [
    {'receipts': [{'id': 'call-id', 'state': 'failed_or_uncertain', 'rpc_started': 1}]},
    {'operations': [{'key': 'without-native-receipt'}]}, {'receipts': []},
])
def test_other_saved_objects_with_receipt_keys_remain_navigable_without_certification(tmp_path, value):
    handle = saved(tmp_path, value)
    overview = inspect_result(tmp_path, handle)
    assert overview['native_receipt_projection']['state'] == 'unavailable'
    assert 'operations' not in overview
    pointer = overview['fields'][0]['pointer']
    assert inspect_result(tmp_path, handle, pointers=[pointer])['selected'][pointer] == next(iter(value.values()))
    with pytest.raises(ValueError, match='No validated native receipt'):
        inspect_result(tmp_path, handle, operation='without-native-receipt')


def test_inconsistent_native_status_never_claims_operation_verified(tmp_path):
    wrapped = status(receipt());wrapped['operations'][0]['state'] = 'blocked'
    handle = saved(tmp_path, wrapped)
    overview = inspect_result(tmp_path, handle)
    assert overview['native_receipt_projection']['state'] == 'unavailable'
    assert 'operations' not in overview
    with pytest.raises(ValueError): inspect_result(tmp_path, handle, operation='exact:source')


def test_batch_model_read_returns_all_exact_observations_with_operation_provenance(tmp_path):
    a = receipt(); b = deepcopy(a); b['key'] = 'second'
    b['request_sha256'] = 'c' * 64
    b['readbacks'][0]['records'] = [{'id': 7, 'state': 'draft'}, {'id': 9, 'state': 'posted'}]
    blocked = deepcopy(a);blocked.update(key='blocked',state='blocked',readbacks=[])
    handle = saved(tmp_path, {'receipts': [a,b,blocked]})
    first = inspect_result(tmp_path, handle, model='account.move', fields=['id','state'], limit=2)
    assert [r['values'] for r in first['records']] == [{'id': 7,'state':'posted'}, {'id':7,'state':'draft'}]
    assert first['operations']['second'] == {'state': 'verified', 'request_sha256': 'c' * 64}
    assert first['coverage']['blocked_keys'] == ['blocked']
    assert first['coverage']['operations_without_selected_records'] == 1
    assert first['next_after'] == 2 and first['next_argv'][-2:] == ['--after','2']
    last = inspect_result(tmp_path, handle, model='account.move', fields=['id'], limit=2, after=2)
    assert last['records'][0]['values'] == {'id':9} and not last['has_more']
    assert last['records'][0]['pointer'] == '/receipts/1/readbacks/0/records/1'
    selected = inspect_result(tmp_path, handle, model='account.move', fields=['id'], ids=[9])
    assert len(selected['records']) == 1


def test_batch_refuses_missing_fields_ids_and_mixed_model_without_guessing(tmp_path):
    a=receipt();b=deepcopy(a);b['key']='second';b['readbacks'].append({'model':'account.partial.reconcile','records':[{'id':1,'amount':2}]})
    handle=saved(tmp_path,{'receipts':[a,b]})
    for selection in [{'fields':['id']}, {'model':'account.move','fields':['invented']}, {'model':'account.move','ids':[88]}]:
        with pytest.raises(ValueError): inspect_result(tmp_path,handle,**selection)


def test_oversized_batch_returns_exact_detail_without_repeating_cursor(tmp_path):
    a=receipt();b=deepcopy(a);b['key']='second'
    a['readbacks'][0]['records'][0]['huge']='x'*15000
    handle=saved(tmp_path,{'receipts':[a,b]})
    result=inspect_result(tmp_path,handle,model='account.move')
    assert result['records']==[] and result['has_more']
    assert result['next_after'] is None and result['next_argv'] is None
    assert result['stopped_at_pointer']=='/receipts/0/readbacks/0/records/0'
    assert result['detail_argv'][-1]==result['stopped_at_pointer']
