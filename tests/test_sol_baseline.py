import json
from pathlib import Path
from types import SimpleNamespace
import pytest

from eisledger.sol_baseline import baseline_prompt, run_sol_baseline_job


def test_full_sol_comparison_requires_trusted_simulation_before_touching_workspace(tmp_path):
    with pytest.raises(ValueError, match='live Odoo simulation'):
        run_sol_baseline_job({}, tmp_path/'job.json', tmp_path, {'company_id':1}, {'simulation':{'enabled':False}})
    assert not (tmp_path/'AGENTS.md').exists()


def test_baseline_completes_native_work_without_delegating_to_tree(tmp_path, monkeypatch):
    import eisledger.sol_baseline as baseline
    job={'id':'job_test','tenant':{'id':'tenant'},'message':{'body':'Book the invoices'},'vault_requests':[{'kind':'vat'}]}
    result={'schema_version':2,'status':'needs_client_input','filing_preparations':[],
            'reply':{'subject':'Accounts','body':'Please send the source bank balance.'},
            'summary':{'actions':[],'missing_information':[],'odoo_records':[],'risks':[],'payroll_work':False,
                       'payroll_case_ids':[],'payroll_client_document_issues':[],'payroll_review_packages':[],'odoo_context':{}}}
    monkeypatch.setattr(baseline, 'prepare_document_inputs', lambda *args: SimpleNamespace(manifest_path=tmp_path/'manifest.json', image_paths=(tmp_path/'page.png',)))
    calls=[]
    def execute(command, **kwargs):
        calls.append((command,kwargs))
        (tmp_path/'sol-baseline-final.json').write_text(json.dumps(result))
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(baseline.subprocess,'run',execute)
    output=run_sol_baseline_job(job,tmp_path/'job.json',tmp_path,{'company_id':1},{'simulation':{'enabled':True}})
    assert output['summary']['agent_runtime']=='sol-native-baseline'
    command,kwargs=calls[0]
    assert command[command.index('--model')+1]=='gpt-6.1-sol'
    assert command[command.index('--image')+1]==str(tmp_path/'page.png')
    assert 'without JS workflow delegation' in kwargs['input']
    assert '/usr/local/bin/eisledger-odoo' in kwargs['input']
    assert '/opt/eisledger/skills/odoo-accounting/SKILL.md' in kwargs['input']
    assert '"kind": "vat"' in kwargs['input']
    assert 'eisledger-workflow run' not in kwargs['input']
    # A completed result retry reuses the receipt, not another accounting run.
    run_sol_baseline_job(job,tmp_path/'job.json',tmp_path,{'company_id':1},{'simulation':{'enabled':True}})
    assert len(calls)==1
