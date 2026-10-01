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
