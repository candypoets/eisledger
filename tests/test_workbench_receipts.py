import json
import sys
import pytest
from eisledger import odoo_cli
from eisledger.workbench_receipts import native_receipts


def receipt():
    return {'key':'exact:source','state':'verified','request_sha256':'a'*64,'sources':[{'reference':'source.pdf','sha256':'b'*64}],
        'readbacks':[{'model':'account.move','records':[{'id':7,'state':'posted'}]}]}


def status(native):
    return {'operations':[{'id':3,'key':native['key'],'state':native['state'],'request_sha256':native['request_sha256'],'receipt':native}],
            'drafts':[{'native_draft_metadata':'Not imported as event history'}]}


def test_apply_exact_status_and_recovered_helper_have_identical_native_receipts():
    value=receipt();assert native_receipts({'receipts':[value]})==[value]
    assert native_receipts(status(value))==[value]
    assert native_receipts({'status':'existing_native_reconciliation','receipt':status(value)['operations'][0]})==[value]
    value['state']='blocked';assert native_receipts(status(value))[0]['state']=='blocked'


@pytest.mark.parametrize('failure',['null','unkeyed','changed_key','changed_hash','duplicate'])
def test_incomplete_or_inconsistent_receipt_envelopes_are_precise_local_failures(failure):
    value=receipt();envelope=status(value)
    if failure=='null':envelope={'receipts':[None]}
    if failure=='unkeyed':envelope['operations'][0]['receipt']=None
    if failure=='changed_key':envelope['operations'][0]['key']='different'
    if failure=='changed_hash':envelope['operations'][0]['request_sha256']='c'*64
    if failure=='duplicate':envelope={'receipts':[value,value]}
    with pytest.raises(ValueError):native_receipts(envelope)


def test_helper_save_retains_exact_receipts_and_existing_destination_never_calls_ledger(tmp_path,monkeypatch,capsys):
    from eisledger import jev_helpers
    job=tmp_path/'job';job.mkdir();workspace=tmp_path/'workspace';workspace.mkdir()
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(job));monkeypatch.setenv('EISLEDGER_WORKSPACE',str(workspace))
    plan=tmp_path/'plan.json';plan.write_text('{}');calls=[]
    native={'receipts':[receipt()],'status':'fully_reconciled_native','mutation_requested':True}
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:calls.append('client'))
    monkeypatch.setattr(jev_helpers,'match_bank',lambda *a:native)
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','match-bank',str(plan),'--save','internal/selected.json'])
    odoo_cli.main();response=json.loads(capsys.readouterr().out)
    assert response['receipt_states']==[{'key':'exact:source','state':'verified'}]
    assert 'receipts' not in response and json.loads((workspace/'internal/selected.json').read_text())==native
    with pytest.raises(FileExistsError):odoo_cli.main()
    assert calls==['client']


def test_saved_apply_collapses_only_native_verified_inputs_and_keeps_new_calculation_outputs():
    from copy import deepcopy
    from eisledger.accounting_workbench import transport_contract
    from eisledger.workbench_receipts import saved_apply_brief
    op={'key':'source:employee','sources':[{'reference':'inbox/employee.pdf','sha256':'b'*64}],
        'steps':[],'verify':[{'model':'hr.payslip','expected':{'employee_id':8,'state':'draft'}}]}
    native={'receipts':[{'key':op['key'],'state':'verified','request_sha256':transport_contract().digest(op),
        'sources':op['sources'],'results':{'record':7},'readbacks':[{'model':'hr.payslip',
            'records':[{'id':7,'employee_id':[8,'Exact native name'],'state':'draft','native_payroll_output':'ODOO ONLY'}]}]}]}
    original=deepcopy(native);ref={'path':'internal/native.json','sha256':'c'*64}
    result=saved_apply_brief(native,[op],ref)
    assert native==original
    row=result['receipt_summaries'][0]['readbacks'][0]
    assert row['records']==[{'id':7,'native_payroll_output':'ODOO ONLY'}]
    assert result['receipt_summaries'][0]['source_refs']==['inbox/employee.pdf']
    assert result['source_hashes']=={'inbox/employee.pdf':'b'*64}
    assert result['saved']==ref
    with pytest.raises(ValueError):native_receipts(result)
    blocked=deepcopy(native);blocked['receipts'][0].update(state='blocked',owner='review',reason='Precise unsupported native calculation')
    assert saved_apply_brief(blocked,[op],ref)['receipt_summaries'][0]==blocked['receipts'][0]
    wrong_digest=deepcopy(native);wrong_digest['receipts'][0]['request_sha256']='a'*64
    wrong_model=deepcopy(native);wrong_model['receipts'][0]['readbacks'][0]['model']='different.native.model'
    missing_checks=deepcopy(native);missing_checks['receipts'][0]['readbacks']=[]
    for bad in [wrong_digest,wrong_model,missing_checks]:
        fallback=saved_apply_brief(bad,[op],ref)
        assert fallback['projection']=='full_evidence_fallback' and fallback['native']==bad
    malformed=deepcopy(native);del malformed['receipts'][0]['readbacks'][0]['records'][0]['state']
    assert saved_apply_brief(malformed,[op],ref)['native']==malformed
    second=deepcopy(op);second['key']='source:another';another=deepcopy(native['receipts'][0])
    another['key']=second['key'];another['request_sha256']=transport_contract().digest(second)
    batch={'receipts':[native['receipts'][0],another]}
    repeated=saved_apply_brief(batch,[op,second],ref)
    assert repeated['source_hashes']=={'inbox/employee.pdf':'b'*64}
    assert all(r['source_refs']==['inbox/employee.pdf'] for r in repeated['receipt_summaries'])
    second['sources'][0]['sha256']='d'*64;another['sources'][0]['sha256']='d'*64
    another['request_sha256']=transport_contract().digest(second)
    assert saved_apply_brief(batch,[op,second],ref)['projection']=='full_evidence_fallback'


def test_apply_save_preserves_full_evidence_before_compact_output(tmp_path,monkeypatch,capsys):
    import hashlib
    from eisledger.accounting_workbench import transport_contract
    job=tmp_path/'job';job.mkdir();workspace=tmp_path/'workspace';workspace.mkdir();(workspace/'inbox').mkdir()
    source=workspace/'inbox/source.txt';source.write_text('Exact source company name')
    op={'key':'source:company','sources':[{'reference':'inbox/source.txt','sha256':hashlib.sha256(source.read_bytes()).hexdigest()}],
        'steps':[{'id':'record','model':'res.company','method':'write','args':[[7],{'name':'Exact source company name'}],'kwargs':{}}],
        'verify':[{'model':'res.company','ids':[7],'fields':['name','native_output'],'expected':{'name':'Exact source company name'}}]}
    plan=tmp_path/'plan.json';plan.write_text(json.dumps({'operations':[op]}));received=[]
    class Client:
        def execute_kw(self,model,method,args,kwargs):
            assert method=='apply'
            item=args[0][0]
            value={'receipts':[{'key':item['key'],'state':'verified','request_sha256':transport_contract().digest(item),
                'sources':item['sources'],'results':{'record':True},'readbacks':[{'model':'res.company',
                'records':[{'id':7,'name':'Exact source company name','native_output':'ODOO ONLY'}]}]}]}
            received.append(value);return value
    monkeypatch.setenv('EISLEDGER_WORKSPACE',str(workspace));monkeypatch.setenv('EISLEDGER_JOB_DIR',str(job))
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:Client())
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','apply',str(plan),'--save','internal/native.json'])
    odoo_cli.main();result=json.loads(capsys.readouterr().out)
    assert json.loads((workspace/'internal/native.json').read_text())==received[0]
    assert result['receipt_summaries'][0]['readbacks'][0]['records']==[{'id':7,'native_output':'ODOO ONLY'}]
    assert result['saved']['sha256']==hashlib.sha256((workspace/'internal/native.json').read_bytes()).hexdigest()
    with pytest.raises(FileExistsError):odoo_cli.main()
    assert len(received)==1
