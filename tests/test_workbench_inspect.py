import json
import sys
from pathlib import Path

import pytest
from eisledger import odoo_cli
from eisledger.workbench_inspect import account_field_contract, prepare_sources


def test_actual_field_contract_keeps_absence_and_bounds_custom_fields_without_aliases():
    from types import SimpleNamespace
    calls=[]
    metadata={'code':{'type':'char'},'unrelated':{'type':'float'},'company_ids':{'type':'many2many'}}
    def execute(*args):calls.append(args);return metadata
    client=SimpleNamespace(execute_kw=execute)
    result=account_field_contract(client)
    assert result['pcn_fields_present']==[] and set(result['fields'])=={'code','company_ids'}
    assert calls[0]==('account.account','fields_get',[],{'attributes':['type','string','readonly']})
    metadata.update({f'native_pcn_{i:02d}':{'type':'char','readonly':False} for i in range(30)})
    result=account_field_contract(client)
    assert len(result['pcn_fields_present'])==20 and result['pcn_fields_has_more']
    assert result['fields']['native_pcn_00']==metadata['native_pcn_00']
    assert 'l10n_lu_pcn_code' not in result['fields']


def test_unified_source_projection_preserves_ambiguities_and_bounds_large_documents(tmp_path):
    attachment={'source_path':'inbox/source.pdf','sha256':'a'*64,'status':'partial','warnings':['Conflicting source values'],'page_count':20}
    (tmp_path/'document-extraction.json').write_text(json.dumps({'attachments':[attachment]*25}))
    (tmp_path/'job.json').write_text(json.dumps({'message':{'message_id':'<source-id>','body':'Exact current request'},'preparation_context':{'current_date':'2026-10-01'}}))
    snapshot={'texts':{'s1-embedded':{'source_path':'inbox/source.pdf','source_sha256':'a'*64,'channel':'embedded','page':None,
        'lines':['Mutually exclusive EUR 50 or EUR 80']+['x'*1000]*200}}}
    result=prepare_sources(tmp_path,snapshot)
    assert result['source_texts_has_more'] and len(result['source_texts'])==20
    assert result['source_texts'][0]['text_channels'][0]['lines'][0]['text']=='Mutually exclusive EUR 50 or EUR 80'
    assert result['source_texts'][0]['text_channels'][0]['has_more']
    assert result['trusted_preparation_context']['current_date']=='2026-10-01'
    assert result['runtime_capabilities']['company_research']['service_state'] in {'available','unavailable','unknown'}
    assert sum(len(l['text'].encode()) for d in result['source_texts'] for c in d['text_channels'] for l in c['lines'])<=16000


def test_native_diagnostics_always_use_actual_singleton_ids(tmp_path,monkeypatch,capsys):
    job=tmp_path/'job';job.mkdir();workspace=tmp_path/'workspace';workspace.mkdir()
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(job));monkeypatch.setenv('EISLEDGER_WORKSPACE',str(workspace))
    calls=[]
    class Client:
        def execute_kw(self,model,method,args,kwargs):
            calls.append((model,method,args,kwargs));assert len(args[0])==1
            return {'id':args[0][0],'native_diagnostics':['Precise native configuration gap']}
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:Client())
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','inspect','--preparation','lu.annual.accounts','--ids','7','11','--save','internal/diagnostics.json'])
    odoo_cli.main();result=json.loads(capsys.readouterr().out)
    assert [c[2] for c in calls]==[[[7]],[[11]]]
    assert result['preparations'][1]['native']['native_diagnostics']==['Precise native configuration gap']
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','inspect','--preparation','lu.annual.accounts','--ids','7','7'])
    with pytest.raises(SystemExit):odoo_cli.main()
    assert len(calls)==2


def test_prepare_cli_returns_request_native_state_and_actual_field_contract_even_without_text(tmp_path,monkeypatch,capsys):
    job=tmp_path/'job';job.mkdir();workspace=tmp_path/'workspace';workspace.mkdir()
    (job/'document-extraction.json').write_text('{"attachments":[]}')
    (job/'job.json').write_text(json.dumps({'message':{'message_id':'<missing-text>','body':'Complete supported payroll'},'preparation_context':{'current_date':'2026-10-01'}}))
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(job));monkeypatch.setenv('EISLEDGER_WORKSPACE',str(workspace))
    calls=[]
    class Client:
        def execute_kw(self,*args):
            calls.append(args)
            if args[1]=='fields_get':return {'code':{'type':'char'},'reconcile':{'type':'boolean'},'custom_pcn_leaf':{'type':'char'}}
            return {'company':{'id':7},'ranked_history_candidates':[]}
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:Client())
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','inspect','--prepare','--save','internal/current.json'])
    odoo_cli.main();result=json.loads(capsys.readouterr().out)
    assert len(calls)==2 and result['company']['id']==7
    assert result['native_account_field_contract']['pcn_fields_present']==['custom_pcn_leaf']
    assert result['current_request']['text']=='Complete supported payroll'
    assert result['trusted_preparation_context']['current_date']=='2026-10-01'
    assert result['runtime_capabilities']['company_research']['module_entrypoint']=='python -m eisledger.company_research_cli'
    assert json.loads((workspace/'internal/current.json').read_text())['current_request']==result['current_request']
    calls.clear()
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','inspect','--prepare','--field','/company'])
    odoo_cli.main();result=json.loads(capsys.readouterr().out)
    assert len(calls)==1 and result=={'/company':{'id':7}}
    calls.clear()
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','inspect','--prepare','--field',''])
    odoo_cli.main();result=json.loads(capsys.readouterr().out)
    assert len(calls)==2 and result['']['native_account_field_contract']['pcn_fields_present']==['custom_pcn_leaf']


def test_conventional_read_query_options_preserve_exact_native_arguments(tmp_path,monkeypatch,capsys):
    (tmp_path/'job').mkdir();monkeypatch.setenv('EISLEDGER_JOB_DIR',str(tmp_path/'job'))
    calls=[]
    class Client:
        def execute_kw(self,*args):calls.append(args);return [{'id':7,'code':'0000123'}]
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:Client())
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','search-read','account.account','--domain','[["code","=","0000123"]]','--fields','["code"]'])
    odoo_cli.main();capsys.readouterr()
    assert calls==[('account.account','search_read',[[['code','=','0000123']]],{'fields':['code']})]
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','search-read','account.account','--domain','[]','--kwargs-json','{"fields":["name"]}'])
    with pytest.raises(SystemExit):odoo_cli.main()
    assert len(calls)==1


def test_exact_account_metadata_selection_needs_no_prepare_or_unrelated_intake_reads(tmp_path,monkeypatch,capsys):
    (tmp_path/'job').mkdir()
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(tmp_path/'job'))
    calls=[]
    class Client:
        def execute_kw(self,*args):
            calls.append(args)
            assert args[1]=='fields_get'
            return {'code':{'type':'char'},'tenant_pcn':{'type':'char'}}
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:Client())
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','inspect','--field','/native_account_field_contract/pcn_fields_present'])
    odoo_cli.main()
    assert json.loads(capsys.readouterr().out)=={'/native_account_field_contract/pcn_fields_present':['tenant_pcn']}
    assert calls==[('account.account','fields_get',[],{'attributes':['type','string','readonly']})]
    def failed(*args):raise RuntimeError('Native metadata unavailable')
    monkeypatch.setattr(odoo_cli,'_recorded_client',failed)
    with pytest.raises(RuntimeError,match='Native metadata'):odoo_cli.main()


def test_saved_exact_field_projection_is_hash_bound_local_and_bounded(tmp_path,monkeypatch,capsys):
    import hashlib
    from eisledger.workbench_inspect import saved_projection
    (tmp_path/'internal').mkdir();f=tmp_path/'internal/saved.json'
    f.write_text(json.dumps({'receipts':[{'results':{'record':9},'native_value':'ODOO ONLY'}],'long':'x'*9000}))
    digest=hashlib.sha256(f.read_bytes()).hexdigest()
    monkeypatch.setenv('EISLEDGER_WORKSPACE',str(tmp_path));monkeypatch.setenv('EISLEDGER_JOB_DIR',str(tmp_path))
    def forbidden(*a,**kw):raise AssertionError('No native RPC for saved selection')
    monkeypatch.setattr(odoo_cli,'_recorded_client',forbidden)
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','inspect','--saved','internal/saved.json',
        '--sha256',digest,'--field','/receipts/0/results/record','--field','/receipts/0/native_value'])
    odoo_cli.main();result=json.loads(capsys.readouterr().out)
    assert result['evidence']=={'path':'internal/saved.json','sha256':digest}
    assert result['selected']=={'/receipts/0/results/record':9,'/receipts/0/native_value':'ODOO ONLY'}
    for pointers,sha in [([],digest),(['/missing'],digest),(['/long'],digest),(['/receipts/0/results'], 'a'*64)]:
        with pytest.raises(ValueError):saved_projection(tmp_path,'internal/saved.json',pointers,sha)
    f.unlink();f.symlink_to(tmp_path/'foreign.json')
    with pytest.raises(ValueError,match='symlink|Symlink'):saved_projection(tmp_path,'internal/saved.json',[''])


def test_capability_projection_does_not_infer_service_absence_or_expose_url(monkeypatch):
    from eisledger.workbench_inspect import runtime_capabilities
    monkeypatch.delenv('EISLEDGER_COMPANY_RESEARCH_STATUS',raising=False)
    monkeypatch.delenv('EISLEDGER_COMPANY_RESEARCH_URL',raising=False)
    monkeypatch.setattr('eisledger.workbench_inspect.shutil.which',lambda _:None)
    value=runtime_capabilities()['company_research']
    assert value['service_state']=='unknown' and not value['cli_available']
    assert value['module_entrypoint']=='python -m eisledger.company_research_cli'
    monkeypatch.setenv('EISLEDGER_COMPANY_RESEARCH_STATUS','unavailable')
    monkeypatch.setenv('EISLEDGER_COMPANY_RESEARCH_URL','http://secret-user:secret-password@example.invalid')
    value=runtime_capabilities()['company_research']
    assert value['service_state']=='unavailable'
    assert 'secret-' not in json.dumps(value)
    assert 'internal lookup limitation' in value['next_action']
