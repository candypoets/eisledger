import json
from pathlib import Path

import pytest

from eisledger.odoo_receipts import CURRENT, summaries
from eisledger.workbench_bootstrap import prepare_operator_inputs


def job_fixture(tmp_path):
    job=tmp_path/'job';job.mkdir();workspace=tmp_path/'workspace';workspace.mkdir()
    (job/'job.json').write_text(json.dumps({'id':'job-bootstrap','tenant':{'id':'tnt-test'},
        'message':{'message_id':'<bootstrap>','text':'Confirm the legal entity before processing unrelated invoices.'}}))
    (job/'document-extraction.json').write_text('{"attachments":[],"version":1,"limits":{}}')
    return job,workspace


class Client:
    def __init__(self,fail=False):self.calls=[];self.fail=fail
    def execute_kw(self,model,method,args,kwargs):
        self.calls.append((model,method,args,kwargs))
        if self.fail:raise TimeoutError('Sensitive transport details must not be exposed')
        if method=='inspect':return {'company':{'id':1,'name':'Native company'},'settlement':{},'has_more':{}}
        assert method=='search_count'
        return 0


def test_eager_prepare_retains_public_facts_templates_and_readonly_receipts(tmp_path):
    job,workspace=job_fixture(tmp_path);client=Client()
    result=prepare_operator_inputs(client,job,workspace,'job-bootstrap')
    assert result['eligible'] and result['native']['counts']['account.move']==0
    assert result['sources']['current_request']['text'].startswith('Confirm the legal entity')
    decisions=json.loads((workspace/result['decisions_template']['path']).read_text())
    assert decisions['no_supported_mutation'] is None and decisions['result']['status'] is None
    assert decisions['audit']['checks'] is None  # Nothing automatically classified or passed.
    assert len(client.calls) == 7 and {c[1] for c in client.calls}=={'inspect','search_count'}
    # The seventh read is the once-per-job official chart menu, nothing else.
    assert client.calls[-1][2][0]['candidate_context']['account_menu'] is True
    rows=summaries(job,workspace)
    assert len(rows)==1 and rows[0]['rpc_succeeded']==7 and not rows[0]['failed_or_uncertain']
    assert CURRENT.get() is None
    evidence=result['entry_projection']['evidence']
    import hashlib
    payload=(workspace/evidence['path']).read_bytes()
    assert hashlib.sha256(payload).hexdigest()==evidence['sha256']
    assert json.loads(payload)['sources']==result['sources']
    native=json.loads(payload)['native_work']
    assert result['native_work']['evidence']==evidence
    assert result['native_work']['exact_pointer']=='/native_work'
    assert len(json.dumps(result['native_work']).encode())<700
    assert native['sources']['manifest']==result['sources']['document_manifest']['evidence']
    mirror=workspace/result['sources']['document_manifest']['evidence']['path']
    assert mirror.read_bytes()==(job/'document-extraction.json').read_bytes()
    from eisledger.workbench_inspect import saved_projection
    assert saved_projection(workspace,mirror,['/attachments'],result['sources']['document_manifest']['evidence']['sha256'])['selected']=={'/attachments':[]}
    assert 'internal/job-bootstrap/bootstrap/native-work/native-records-01.json' in native['commands']['apply_recipes']
    assert not (workspace/'internal/job-bootstrap/bootstrap/native-work').exists()


def test_empty_ledger_native_contract_is_exact_local_selection_not_reprepared(tmp_path,monkeypatch,capsys):
    import sys
    from eisledger import odoo_cli
    job,workspace=job_fixture(tmp_path);client=Client()
    prepared=prepare_operator_inputs(client,job,workspace,'job-bootstrap')
    selection=prepared['native_work']
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(job));monkeypatch.setenv('EISLEDGER_WORKSPACE',str(workspace))
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:pytest.fail('Retained contract selection must not dispatch'))
    monkeypatch.setattr(sys,'argv',selection['inspect_argv'])
    odoo_cli.main()
    native=json.loads(capsys.readouterr().out)['selected']['/native_work']
    retained=json.loads((workspace/selection['evidence']['path']).read_text())
    assert native==retained['native_work'] and len(client.calls) == 7


def test_nonempty_ledger_prepares_same_native_contract_without_extra_dispatch(tmp_path):
    job,workspace=job_fixture(tmp_path)
    class ExistingClient(Client):
        def execute_kw(self,model,method,args,kwargs):
            value=super().execute_kw(model,method,args,kwargs)
            return 7 if method=='search_count' and model=='account.move' else value
    client=ExistingClient()
    result=prepare_operator_inputs(client,job,workspace,'job-bootstrap')
    assert not result['eligible'] and result['fallback']=='ordinary_workbench'
    assert result['native_work']['sources']['manifest']==result['sources']['document_manifest']['evidence']
    assert len(client.calls) == 7 and {c[1] for c in client.calls}=={'inspect','search_count'}
    evidence=result['entry_projection']['evidence']
    retained=json.loads((workspace/evidence['path']).read_text())
    assert retained['native_work']==result['native_work']


def test_prepared_native_text_command_retains_source_and_readback_end_to_end(tmp_path,monkeypatch,capsys):
    import hashlib
    import io
    import sys
    from eisledger import odoo_cli
    job,workspace=job_fixture(tmp_path)
    (workspace/'inbox').mkdir()
    source=workspace/'inbox/identity.txt';source.write_text('Printed legal name: Explicit Source Party')
    source_ref={'source_path':'inbox/identity.txt','sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
        'status':'processed','page_count':None}
    (job/'document-extraction.json').write_text(json.dumps({'attachments':[source_ref]}))
    client=Client()
    prepared=prepare_operator_inputs(client,job,workspace,'job-bootstrap')
    assert prepared['fallback']=='ordinary_workbench'  # No extracted catalog: no inferred no-work lane.
    contract=prepared['native_work']
    sources=[{'reference':source_ref['source_path'],'sha256':source_ref['sha256']}]
    key='identity-source:party-v1'
    argv=contract['commands']['work']
    text=f"record {key} --source 1 --model res.partner --create --text name 'Explicit Source Party'\n"
    monkeypatch.setattr(sys,'stdin',io.StringIO(text))
    calls=[]
    class Native:
        def execute_kw(self,model,method,args,kwargs):
            calls.append((model,method,args,kwargs))
            assert method=='apply' and args[0][0]['sources']==sources
            assert args[0][0]['verify'][0]['expected']=={'name':'Explicit Source Party'}
            return {'receipts':[{'key':key,'state':'verified',
                'sources':sources,'readback':[{'model':'res.partner','id':19,'name':'Explicit Source Party'}]}]}
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:Native())
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(job));monkeypatch.setenv('EISLEDGER_WORKSPACE',str(workspace))
    monkeypatch.chdir(workspace);monkeypatch.setattr(sys,'argv',argv)
    odoo_cli.main();result=json.loads(capsys.readouterr().out)
    payload=(workspace/result['saved']['path']).read_bytes()
    assert hashlib.sha256(payload).hexdigest()==result['saved']['sha256']
    receipt=json.loads(payload)['receipts'][0]
    assert receipt['sources']==sources and receipt['readback'][0]['name']=='Explicit Source Party'
    assert len(calls)==1
    with pytest.raises(FileExistsError):odoo_cli.main()
    assert len(calls)==1 and (workspace/result['saved']['path']).read_bytes()==payload


def test_existing_preparation_is_recovery_signal_with_no_rpc_or_overwrite(tmp_path):
    job,workspace=job_fixture(tmp_path);client=Client()
    directory=workspace/'internal/job-bootstrap/bootstrap';directory.mkdir(parents=True)
    evidence=directory/'bundle.json';evidence.write_text('immutable prior preparation')
    result=prepare_operator_inputs(client,job,workspace,'job-bootstrap')
    assert result['eligible'] is False and result['fallback']=='ordinary_workbench'
    assert client.calls==[] and evidence.read_text()=='immutable prior preparation'


def test_unknown_native_prepare_keeps_uncertain_receipt_and_cannot_select_empty_lane(tmp_path):
    job,workspace=job_fixture(tmp_path);client=Client(fail=True)
    result=prepare_operator_inputs(client,job,workspace,'job-bootstrap')
    assert not result['eligible'] and result['fallback']=='ordinary_workbench'
    assert len(client.calls)==1
    assert summaries(job,workspace)[0]['failed_or_uncertain']
    assert 'Sensitive transport' not in json.dumps(result)
    assert CURRENT.get() is None


def test_local_bootstrap_failure_preserves_zero_dispatch_receipt(tmp_path,monkeypatch):
    from eisledger import workbench_bootstrap
    job,workspace=job_fixture(tmp_path);client=Client()
    def failed(*args,**kwargs):raise ValueError('Private failure text')
    monkeypatch.setattr(workbench_bootstrap,'prepare',failed)
    result=prepare_operator_inputs(client,job,workspace,'job-bootstrap')
    assert not result['eligible'] and result['error_type']=='ValueError'
    assert client.calls==[] and summaries(job,workspace)[0]['ledger_rpc_proven_not_called']
    assert 'Private failure text' not in json.dumps(result)
    assert CURRENT.get() is None


def test_bounded_entry_retains_exact_access_and_original_input():
    from copy import deepcopy
    from eisledger.workbench_bootstrap import bounded_entry, ENTRY_BYTES
    value={'eligible':True,'native':{'counts':{'account.move':0},'company':{'id':1}},
        'contract':{'selection':'Sol selects treatment'},
        'prior_work':{'documents':['prior fact '*10000]},
        'sources':{'source_texts':[{'source_id':i,'text':'current fact '*1500} for i in range(1,21)]}}
    original=deepcopy(value); evidence={'path':'internal/projection.json','sha256':'a'*64}
    result=bounded_entry(value,evidence)
    assert value==original and result['native']==value['native'] and result['contract']==value['contract']
    assert result['eligible'] is True and result['entry_projection']['has_more']
    assert result['prior_work']['exact_pointer']=='/prior_work'
    assert result['sources']['entry_source_selection']['retained_count']==20
    assert result['sources']['entry_source_selection']['evidence']==evidence
    assert len(json.dumps(result,ensure_ascii=False,separators=(',',':')).encode())<=ENTRY_BYTES


def test_oversized_essential_inputs_require_exact_inspection_without_empty_lane():
    from eisledger.workbench_bootstrap import bounded_entry, ENTRY_BYTES
    value={'eligible':True,'native':{'company':{'name':'x'*50000}},'sources':{'source_texts':[]}}
    evidence={'path':'internal/projection.json','sha256':'b'*64}
    result=bounded_entry(value,evidence)
    assert not result['eligible'] and result['fallback']=='ordinary_workbench'
    assert result['entry_projection']['evidence']==evidence and result['entry_projection']['exact_pointer']==''
    assert len(json.dumps(result).encode())<ENTRY_BYTES


class MenuClient(Client):
    def __init__(self, menu):
        super().__init__(); self.menu = menu
    def execute_kw(self, model, method, args, kwargs):
        if method == 'inspect' and 'candidate_context' in args[0]:
            self.calls.append((model, method, args, kwargs))
            return {'candidate_context': {'account_menu': self.menu}}
        return super().execute_kw(model, method, args, kwargs)


def test_official_chart_menu_is_prepared_once_and_retained(tmp_path):
    job, workspace = job_fixture(tmp_path)
    data = json.loads((job / 'job.json').read_text()); data['preparation_context'] = {'current_date': '2026-10-07'}
    (job / 'job.json').write_text(json.dumps(data))
    menu = {'state': 'resolved', 'year': 2026, 'purchase': [['61', 'Other external charges', 71, []]], 'sale': []}
    client = MenuClient(menu)
    result = prepare_operator_inputs(client, job, workspace, 'job-bootstrap')
    request = client.calls[-1][2][0]['candidate_context']
    assert request == {'direction': 'purchase', 'account_menu': True, 'accounting_date': '2026-10-07'}
    assert result['account_menu']['purchase'] == menu['purchase']
    retained = json.loads((workspace / result['account_menu']['evidence']['path']).read_text())
    assert retained == menu


def test_oversized_or_unavailable_menu_never_blocks_preparation(tmp_path):
    job, workspace = job_fixture(tmp_path)
    big = {'state': 'resolved', 'year': 2026, 'purchase': [['61', 'x' * 40000, 1, []]], 'sale': []}
    result = prepare_operator_inputs(MenuClient(big), job, workspace, 'job-bootstrap')
    assert result['eligible'] and result['account_menu']['state'] == 'retained_only'
    (tmp_path / 'second').mkdir(); job2, workspace2 = job_fixture(tmp_path / 'second')
    result = prepare_operator_inputs(MenuClient({'state': 'unknown', 'reason': 'annual_accounts_addon_unavailable'}), job2, workspace2, 'job-bootstrap')
    assert result['eligible'] and result['account_menu']['state'] == 'unknown' and 'fallback' in result['account_menu']
