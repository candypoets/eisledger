"""Completion requires owned native gaps and a fresh native observation."""
from copy import deepcopy
import json
import sys
from types import SimpleNamespace
import pytest
from eisledger import odoo_cli
from eisledger.workbench_commands import WorkCommandError
from eisledger.workbench_decisions import prepare, compose
from eisledger.workbench_prerequisites import validate_current, validate_observation
from test_workbench_decisions import fixture, COMMANDS

# Decisions for a bundle whose native observation has no blockers.
LOCAL_COMMANDS='\n'.join(line for line in COMMANDS.splitlines() if not line.startswith(('native ', 'scope ', 'check ')))


def observation(issues=()):
    return {'schema_version':1,'company_id':1,'fingerprint':'a'*64,'state':'issues' if issues else 'checked',
            'issues':list(issues),'providers':[{'capability':'vat','state':'issues' if issues else 'checked'}],
            'mutations':False,'reports_generated':False}


GAP={'key':'gap001','code':'unmapped_account','capability':'vat','model':'account.account','ids':[372],
     'field':'lu_annual_vat_fields','year':2025,'suggested_owner':'internal_configuration',
     'message':'Configure supported source classification for annual field.'}


def test_native_gap_cannot_be_silently_omitted_and_uses_actual_evidence(tmp_path):
    job,root,_=fixture(tmp_path)
    bundle=prepare(job,root,None,['internal/receipts.json'],'internal/new',prerequisites=observation([GAP]))
    assert bundle['native_blockers']['N1']['ids']==[372]
    assert 'native' in bundle['command_shapes'] and bundle['scopes']=={}
    commands='\n'.join(row for row in COMMANDS.splitlines() if not row.startswith(('scope ','native ','check ')))
    with pytest.raises(WorkCommandError,match='native'):
        compose(job,root,bundle['bundle']['path'],commands.encode(),'internal/missing-native')
    result=compose(job,root,bundle['bundle']['path'],(commands+"\nnative N1 --owner internal_configuration --message 'Retained exact unresolved classification'\n").encode(),'internal/owned-native')
    audit=json.loads((root/result['audit']['path']).read_text())
    issue=next(i for i in audit['exceptions'] if i.get('native_blocker'))
    assert issue['native_blocker']['ids']==[372]
    assert issue['evidence']==bundle['native_prerequisites']['evidence']
    assert 'native-prerequisites.json' in issue['evidence']['path']


def test_native_snapshot_tamper_fails_before_freshness_rpc(tmp_path):
    job,root,_=fixture(tmp_path)
    result=prepare(job,root,None,[],'internal/new',prerequisites=observation())
    (root/result['native_prerequisites']['evidence']['path']).write_text('{}')
    client=SimpleNamespace(execute_kw=lambda *a:pytest.fail('No RPC for tampered evidence'))
    with pytest.raises(ValueError,match='checksum'):validate_current(client,root,result['bundle']['path'])


def test_finish_alias_queries_only_prerequisites_and_returns_executable_compose(tmp_path,monkeypatch,capsys):
    job,root,_=fixture(tmp_path);calls=[]
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(job));monkeypatch.setenv('EISLEDGER_WORKSPACE',str(root))
    def execute(model,method,args,kwargs):
        calls.append(method)
        assert method=='completion_check'
        return observation([GAP])
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:SimpleNamespace(execute_kw=execute))
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','finish','--output','internal/finish'])
    odoo_cli.main();result=json.loads(capsys.readouterr().out)
    assert calls==['completion_check'] and result['compose_argv'][1]=='finish'
    assert result['view']['report_count']==0 and result['native_blockers']['N1']['year']==2025


def test_stale_native_inputs_prevent_final_composition(tmp_path,monkeypatch,capsys):
    job,root,_=fixture(tmp_path)
    result=prepare(job,root,None,[],'internal/new',prerequisites=observation())
    commands=root/'internal/input.txt';commands.write_text(LOCAL_COMMANDS)
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(job));monkeypatch.setenv('EISLEDGER_WORKSPACE',str(root))
    calls=[]
    def execute(model,method,args,kwargs):
        calls.append(method);assert args==['a'*64]
        return {'current':False,'fingerprint':'b'*64}
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:SimpleNamespace(execute_kw=execute))
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','finish',result['bundle']['path'],str(commands),'--output','internal/finish'])
    odoo_cli.main()
    result=json.loads(capsys.readouterr().out)
    assert result['valid'] is False and result['state']=='needs_refresh'
    assert calls==['completion_validate']
    assert not (root/'internal/finish').exists()


@pytest.mark.parametrize('change',['missing_fingerprint','mutation','malformed_issue','duplicate_issue'])
def test_invalid_native_provider_response_cannot_become_a_clean_handoff(change):
    value=observation([deepcopy(GAP)])
    if change=='missing_fingerprint':value.pop('fingerprint')
    elif change=='mutation':value['mutations']=True
    elif change=='malformed_issue':value['issues'][0].pop('code')
    else:value['issues'].append(deepcopy(GAP))
    with pytest.raises(ValueError):validate_observation(value)


def test_successful_native_freshness_read_does_not_veto_its_own_handoff(tmp_path,monkeypatch,capsys):
    from eisledger.odoo_receipts import summaries
    job,root,_=fixture(tmp_path)
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(job));monkeypatch.setenv('EISLEDGER_WORKSPACE',str(root))
    calls=[]
    def execute(model,method,args,kwargs):
        calls.append(method)
        if method=='completion_check':return observation()
        assert method=='completion_validate'
        return {'current':True,'fingerprint':'a'*64,'mutations':False}
    # Exercise the real RPC journal and feedback, not a mocked recorded client.
    monkeypatch.setattr(odoo_cli,'_client',lambda:SimpleNamespace(execute_kw=execute))
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','finish','--output','internal/new'])
    odoo_cli.main();prepared=json.loads(capsys.readouterr().out)
    commands=root/'internal/authored.txt'
    commands.write_text('\n'.join(row for row in COMMANDS.splitlines() if not row.startswith(('scope ','native ','check '))))
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','finish',prepared['bundle']['path'],str(commands),'--output','internal/final'])
    odoo_cli.main();finished=json.loads(capsys.readouterr().out)
    assert finished['valid'] and finished['handoff']
    assert calls==['completion_check','completion_validate']
    assert all(row['state']=='succeeded' for row in summaries(job,root))


def test_incomplete_decisions_fail_locally_before_any_native_call(tmp_path,monkeypatch,capsys):
    job,root,_=fixture(tmp_path)
    result=prepare(job,root,None,[],'internal/new',prerequisites=observation())
    commands=root/'internal/input.txt';commands.write_text('\n'.join(line for line in LOCAL_COMMANDS.splitlines() if not line.startswith('review')))
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(job));monkeypatch.setenv('EISLEDGER_WORKSPACE',str(root))
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:pytest.fail('No native call before local decisions validate'))
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','finish',result['bundle']['path'],str(commands),'--output','internal/finish'])
    with pytest.raises(SystemExit) as exit_info:odoo_cli.main()
    assert exit_info.value.code==2
    error=json.loads(capsys.readouterr().err)
    assert error['error']=='invalid_decision_command' and 'review' in error['reason']
    assert not (root/'internal/finish').exists()
