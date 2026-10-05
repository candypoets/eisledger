"""Projection/recovery regressions; no Odoo, model or accounting calculations."""
from copy import deepcopy
import hashlib
import json
import sys

import pytest

from eisledger import odoo_cli
from eisledger.workbench_inspect import saved_projection
from eisledger.workbench_views import candidate_view, pending_view


REF = {'path':'internal/native.json', 'sha256':'a' * 64}


def test_saved_arrays_page_exact_cells_and_explicit_columns_without_native_query(tmp_path, monkeypatch, capsys):
    (tmp_path / 'internal').mkdir()
    rows = [{'id': i, 'ref': '000'+str(i), 'amount': '0.123456789', 'active': False, 'notes': 'x'*2000} for i in range(30)]
    path = tmp_path / 'internal/page.json'; path.write_text(json.dumps({'records': rows, 'has_more': False}))
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    first = saved_projection(tmp_path, 'internal/page.json', ['/records'], sha, rows=True, limit=3)
    assert first['array_view']['rows'] == rows[:3] and first['array_view']['next_after'] == 3
    second = saved_projection(tmp_path, 'internal/page.json', ['/records'], sha, rows=True, after=3, limit=2, columns=['id', 'amount', 'active'])
    assert second['array_view']['rows'] == [{k:r[k] for k in ['id','amount','active']} for r in rows[3:5]]
    assert second['array_view']['omitted_columns'] == ['ref', 'notes']
    assert json.loads(path.read_text())['has_more'] is False and first['array_view']['has_more']
    monkeypatch.setenv('EISLEDGER_WORKSPACE',str(tmp_path))
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:pytest.fail('Saved rows must not dispatch'))
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','inspect','--saved','internal/page.json','--sha256',sha,'--field','/records','--rows','--columns','id','ref','--limit','2','--after','29'])
    odoo_cli.main();view=json.loads(capsys.readouterr().out)['array_view']
    assert view['rows'] == [{'id':29,'ref':'00029'}] and not view['has_more'] and view['next_after'] is None


def test_saved_array_byte_budget_never_clips_cells_or_loops_on_oversized_row(tmp_path):
    from eisledger.workbench_views import saved_rows
    rows = [{'id':1,'value':'x'*5000},{'id':2,'value':'y'*5000},{'id':3,'value':'z'*10000}]
    result = saved_rows(rows, REF, '/records', limit=20)
    view=result['array_view']
    assert view['rows']==rows[:2] and view['next_after']==2 and view['has_more']
    huge=saved_rows([{'id':1,'value':'x'*20000}],REF,'/records')['array_view']
    assert huge['rows']==[] and huge['has_more'] and huge['next_after'] is None
    assert huge['stopped_at_pointer']=='/records/0'
    small=saved_rows([{'id':1,'value':'x'*20000}],REF,'/records',columns=['id'])
    assert small['array_view']['rows']==[{'id':1}] and small['array_view']['omitted_columns']==['value']


@pytest.mark.parametrize('options', [{'limit':0}, {'after':-1}, {'columns':['absent']}, {'columns':['id','id']}])
def test_invalid_saved_array_selections_are_local_failures(tmp_path, options):
    (tmp_path/'internal').mkdir();p=tmp_path/'internal/rows.json';p.write_text('{"records":[{"id":1}]}')
    with pytest.raises(ValueError):saved_projection(tmp_path,'internal/rows.json',['/records'],rows=True,**options)
    with pytest.raises(ValueError,match='hash'):saved_projection(tmp_path,'internal/rows.json',['/records'],'0'*64,rows=True)


def candidate():
    return {'candidate_context':{
        'company_id':7, 'selection':{'direction':'purchase','tax_ids':[23]},
        'observation_sha256':'b' * 64,
        'history':{'state':'observed','votes':[{'account_id':9,'invoice_votes':3},
                                            {'account_id':2,'invoice_votes':1}], 'votes_has_more':False},
        'taxes':{'state':'observed','has_more':False,'missing_fields':['country_id'],
                 'native_query':{'large':'retained original query'}, 'fields':['id','amount'],
                 'records':[{'id':23,'amount':17.0,'amount_type':'percent','price_include':False,
                             'children_tax_ids':[24,25],'invoice_repartition_line_ids':[81,82]},
                            {'id':24,'amount':'0.123456789','amount_type':'division','price_include':True,
                             'children_tax_ids':[],'invoice_repartition_line_ids':[83]}]},
        'fiscal_mappings':{'state':'unknown','reason':'selected_tax_metadata_unreturned',
                           'coverage':{'state':'unknown','limits':['native_positions_unavailable']},
                           'uninspected_linked_tax_ids':[24,25,26], 'records':[]}}}


def test_candidate_native_order_cells_ranks_unknowns_and_original_are_preserved():
    native=candidate();before=deepcopy(native)
    view=candidate_view(native,REF,2)
    tax=view['candidate_context']['taxes'];table=tax['record_view']
    restored=[dict(zip(table['columns'],row)) for row in table['rows']]
    assert restored == native['candidate_context']['taxes']['records']
    assert not table['has_more'] and tax['has_more'] is False
    assert tax['missing_fields'] == ['country_id']
    assert tax['retained_detail_fields'] == ['native_query','fields']
    assert table['exact_pointer'] == '/candidate_context/taxes/records'
    assert view['candidate_context']['history']['votes'] == native['candidate_context']['history']['votes']
    unknown=view['candidate_context']['fiscal_mappings']
    assert unknown['state'] == unknown['coverage']['state'] == 'unknown'
    assert unknown['uninspected_linked_tax_ids'] == {'items':[24,25], 'observed_count':3,
        'has_more':True,'exact_pointer':'/candidate_context/fiscal_mappings/uninspected_linked_tax_ids'}
    assert native == before and view['saved'] == REF


def test_display_truncation_never_changes_native_completeness_or_invents_cells():
    native=candidate();native['candidate_context']['taxes']['records'][1]['novel_native_field']=None
    full=candidate_view(native,REF,2)['candidate_context']['taxes']['record_view']
    assert full['encoding']=='native_rows' and full['columns'] is None
    assert full['rows']==native['candidate_context']['taxes']['records']
    one=candidate_view(native,REF,1)['candidate_context']['taxes']
    assert one['has_more'] is False and one['record_view']['has_more'] is True
    assert one['record_view']['observed_record_count']==2


def test_oversized_or_unknown_candidate_shape_never_dumps_or_clips_native_cells():
    native=candidate();native['candidate_context']['taxes']['records'][0]['note']='x' * 20000
    view=candidate_view(native,REF,1)
    assert view['projection']=='bounded_detail_required' and 'candidate_context' not in view
    assert len(native['candidate_context']['taxes']['records'][0]['note'])==20000
    assert candidate_view({'unknown':True},REF)['projection']=='native_shape_unavailable'
    for limit in (0,21,True):
        with pytest.raises(ValueError):candidate_view(native,REF,limit)


def receipt(identity, *, failed=True, local=False, review=None, at=1):
    return {'id':identity, 'failed_or_uncertain':failed,'ledger_rpc_proven_not_called':local,
            'observed_at_ns':at,'rpc_started':0 if local else 1,
            'rpc_succeeded':0 if failed else 1,'operations':['account.move.write'], 'review':review}


def test_pending_native_outcomes_include_unresolved_and_missing_verification():
    rows=[receipt('local',local=True),receipt('unreviewed'),
          receipt('unresolved',review={'outcome':'unresolved'}),
          receipt('not-applicable',review={'outcome':'not-applicable','audit':'internal/audit.json'}),
          receipt('corrected',review={'outcome':'corrected','verified_by':'later'}),
          receipt('later',failed=False,at=3),
          receipt('missing',review={'outcome':'corrected','verified_by':'absent'}),
          receipt('stale',review={'outcome':'corrected','verified_by':'old'},at=3),
          receipt('old',failed=False,at=2)]
    before=deepcopy(rows);result=pending_view(rows,REF,2)
    assert [r['id'] for r in result['pending']]==['unreviewed','unresolved']
    assert result['pending_count']==4 and result['has_more'] and result['next_after']==2
    assert result['proven_local_no_rpc_failures']==1
    assert result['pending'][1]['review']['outcome']=='unresolved'
    assert result['pending'][1]['exact_pointer']=='/receipts/2'
    assert [r['id'] for r in pending_view(rows,REF,2,2)['pending']]==['missing','stale']
    assert rows==before


def test_candidate_cli_saves_exact_full_native_values_and_reads_omitted_fields_locally(tmp_path,monkeypatch,capsys):
    job=tmp_path/'job';job.mkdir()
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(job));monkeypatch.setenv('EISLEDGER_WORKSPACE',str(tmp_path))
    native=candidate();calls=[]
    class Client:
        def execute_kw(self,*args):calls.append(args);return deepcopy(native)
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:Client())
    argv=['eisledger-odoo','inspect','--candidates','purchase','--tax-ids','23','--limit','1']
    monkeypatch.setattr(sys,'argv',argv)
    with pytest.raises(SystemExit):odoo_cli.main()
    assert not calls
    monkeypatch.setattr(sys,'argv',argv+['--save','internal/native.json'])
    odoo_cli.main();view=json.loads(capsys.readouterr().out)
    raw=(tmp_path/'internal/native.json').read_bytes()
    assert json.loads(raw)==native and hashlib.sha256(raw).hexdigest()==view['saved']['sha256']
    assert len(calls)==1 and view['candidate_context']['taxes']['record_view']['has_more']
    selected=saved_projection(tmp_path,'internal/native.json',['/candidate_context/taxes/records/1'],view['saved']['sha256'])
    assert selected['selected']['/candidate_context/taxes/records/1']==native['candidate_context']['taxes']['records'][1]
    with pytest.raises(FileExistsError):odoo_cli.main()
    assert len(calls)==1


def test_pending_cli_retains_full_receipts_and_never_dispatches_native_call(tmp_path,monkeypatch,capsys):
    job=tmp_path/'job';job.mkdir()
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(job));monkeypatch.setenv('EISLEDGER_WORKSPACE',str(tmp_path))
    rows=[receipt('ok',failed=False),receipt('uncertain',review={'outcome':'unresolved'})]
    monkeypatch.setattr(odoo_cli,'summaries',lambda *args:deepcopy(rows))
    monkeypatch.setattr(odoo_cli,'_client',lambda:pytest.fail('No RPC or authentication'))
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','receipts','--pending','--save','internal/receipts.json'])
    odoo_cli.main();value=json.loads(capsys.readouterr().out)
    assert value['pending_count']==1 and value['pending'][0]['id']=='uncertain'
    assert json.loads((tmp_path/'internal/receipts.json').read_text())=={'receipts':rows}
    with pytest.raises(FileExistsError):odoo_cli.main()
