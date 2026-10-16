import json
import sys
import pytest
from eisledger import odoo_cli
from eisledger.workbench_help import help_contract, TOPICS
from eisledger.accounting_workbench import transport_contract


def test_helper_discovery_and_exact_schema_need_no_authentication_or_rpc(monkeypatch, capsys):
    monkeypatch.setattr(sys, 'argv', ['eisledger-odoo', 'workbench-help', 'apply'])
    def forbidden(*args, **kwargs):
        raise AssertionError('Contract discovery must not authenticate or mutate')
    monkeypatch.setattr(odoo_cli, '_client', forbidden)
    monkeypatch.setattr(odoo_cli, '_recorded_client', forbidden)
    odoo_cli.main()
    result = json.loads(capsys.readouterr().out)
    assert result['request_schema'] == transport_contract().operation_schema()
    operation = result['request_schema']['properties']['operations']['items']
    assert set(operation['properties']['steps']['items']['required']) == {'id','model','method','args','kwargs'}
    assert operation['properties']['verify']['minItems'] == 1


def test_each_contract_is_bounded_and_unknown_topics_are_not_silently_classified():
    for topic in TOPICS:
        value = help_contract(topic)
        assert len(json.dumps(value).encode()) < 8000
    assert set(help_contract()['topics']) == set(TOPICS)


def test_explicit_topic_option_matches_positional_without_rpc(monkeypatch,capsys):
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:(_ for _ in ()).throw(AssertionError('No RPC')))
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','workbench-help','--topic','audit'])
    odoo_cli.main();assert json.loads(capsys.readouterr().out)==help_contract('audit')
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','workbench-help','inspect','records','bank','audit'])
    odoo_cli.main();assert json.loads(capsys.readouterr().out)=={'topics':{t:help_contract(t) for t in ['inspect','records','bank','audit']}}


@pytest.mark.parametrize('topics,pointers', [
    (['records'], ['/request/children', '/request/ids']),
    (['audit'], ['/fact_selections/native']),
    (['bank', 'reconcile'], ['/topics/bank/request', '/topics/reconcile/request_schema']),
])
def test_exact_public_help_fields_preserve_actual_contract_without_auth(monkeypatch,capsys,topics,pointers):
    from eisledger.accounting_workbench import select_fields
    def forbidden(*args,**kwargs):pytest.fail('Public help must not authenticate or dispatch')
    monkeypatch.setattr(odoo_cli,'_client',forbidden)
    monkeypatch.setattr(odoo_cli,'_recorded_client',forbidden)
    argv=['eisledger-odoo','workbench-help',*topics]
    for pointer in pointers:argv.extend(['--field',pointer])
    monkeypatch.setattr(sys,'argv',argv)
    odoo_cli.main()
    full=help_contract(topics[0]) if len(topics)==1 else {'topics':{t:help_contract(t) for t in topics}}
    assert json.loads(capsys.readouterr().out)==select_fields(full,pointers)


def test_missing_public_help_field_returns_bounded_actual_paths_no_payload(monkeypatch,capsys):
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:pytest.fail('No RPC'))
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','workbench-help','records','--field','/request/fictional'])
    with pytest.raises(SystemExit) as error:odoo_cli.main()
    assert error.value.code == 2
    output=capsys.readouterr()
    response=json.loads(output.err)
    diagnostic=json.loads(response['reason'].split('; diagnostics=')[1])
    assert diagnostic['parent_pointer']=='/request'
    assert '/request/children' in diagnostic['available_child_pointers']
    assert len(response['reason'].encode())<=1024 and output.out==''
    assert response['ledger_dispatch']=='not_called' and 'Traceback' not in output.err
    assert response['help_argv']==['eisledger-odoo','workbench-help','records','--brief']


def test_oversized_exact_help_projection_is_explicit_not_truncated(monkeypatch,capsys):
    from eisledger import workbench_help
    monkeypatch.setattr(workbench_help,'help_contract',lambda topic:{'large':'sensitive'*2000})
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:pytest.fail('No RPC'))
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','workbench-help','records','--field','/large'])
    with pytest.raises(SystemExit):odoo_cli.main()
    output=capsys.readouterr()
    assert output.out=='' and 'exceed 8KiB' in output.err and 'Traceback' not in output.err


def test_cli_recipe_preflight_then_native_apply_and_private_receipt(monkeypatch,tmp_path,capsys):
    import hashlib
    source=tmp_path/'source.txt';source.write_text('Explicit source party: Synthetic recipe party')
    plan={'records':[{'key':'source:party','sources':[{'reference':'source.txt','sha256':hashlib.sha256(source.read_bytes()).hexdigest()}],
          'model':'res.partner','ids':None,'values':{'name':'Synthetic recipe party'},'actions':[],'expected':{}}]}
    (tmp_path/'plan.json').write_text(json.dumps(plan))
    monkeypatch.setenv('EISLEDGER_WORKSPACE',str(tmp_path))
    (tmp_path/'job').mkdir()
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(tmp_path/'job'))
    calls=[]
    class Client:
        def execute_kw(self,model,method,args,kwargs):
            calls.append((model,method,args,kwargs))
            assert method=='apply' and args[0][0]['verify'][0]['expected']=={'name':'Synthetic recipe party'}
            return {'receipts':[{'key':'source:party','state':'verified'}]}
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda **kw:Client())
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','apply',str(tmp_path/'plan.json'),'--recipes','--save','internal/receipt.json'])
    odoo_cli.main()
    assert len(calls)==1
    output=json.loads(capsys.readouterr().out)
    assert output['saved']['path']=='internal/receipt.json'
    assert json.loads((tmp_path/'internal/receipt.json').read_text())['receipts'][0]['state']=='verified'
    source.write_text('changed evidence')
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','apply',str(tmp_path/'plan.json'),'--recipes','--save','internal/changed-receipt.json'])
    import pytest
    with pytest.raises(ValueError,match='mismatch'):odoo_cli.main()
    assert len(calls)==1


def test_cli_decision_template_is_compact_unknown_and_needs_no_rpc(monkeypatch,tmp_path,capsys):
    monkeypatch.setenv('EISLEDGER_WORKSPACE',str(tmp_path))
    (tmp_path/'job').mkdir()
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(tmp_path/'job'))
    (tmp_path/'settlement.json').write_text('{"reports":[]}')
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','result-scaffold',str(tmp_path/'settlement.json'),
        '--output','internal/scaffold.json','--decisions-output','internal/decisions.json'])
    def forbidden(*args,**kw):raise AssertionError('Templates must not authenticate or call Odoo')
    monkeypatch.setattr(odoo_cli,'_recorded_client',forbidden)
    odoo_cli.main()
    output=json.loads(capsys.readouterr().out)
    assert output['decisions_template']['path']=='internal/decisions.json'
    contract=output['decision_contract']
    assert len(json.dumps(contract).encode())<3500
    assert contract['status']==TOPICS['result']['decisions_contract']['status_values']
    assert contract['state']==TOPICS['result']['decisions_contract']['state_values']
    assert contract['checks']['status']==['passed','blocked','unknown']
    assert contract['summary_types']['odoo_context'].startswith('Strict empty object')
    assert '$text' in contract['reply'] and 'unknown' in contract['readiness']
    decisions=json.loads((tmp_path/'internal/decisions.json').read_text())
    assert all(c=='unknown' for c in decisions['case_defaults']['checks'].values())
    assert decisions['case_defaults']['check_evidence']==[]
    assert decisions['cases']==[]
