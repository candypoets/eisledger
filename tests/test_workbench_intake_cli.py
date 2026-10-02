import json
import sys
from pathlib import Path

import pytest
from eisledger import odoo_cli, workbench_intake


def test_expected_native_ineligibility_is_not_a_failed_classification_attempt(tmp_path, monkeypatch, capsys):
    (tmp_path/'job').mkdir();(tmp_path/'workspace').mkdir()
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(tmp_path/'job'))
    monkeypatch.setenv('EISLEDGER_WORKSPACE',str(tmp_path/'workspace'))
    marker=object();monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:marker)
    captured=[]
    def prepare(client,job,workspace,destination):
        captured.append((client,job,workspace,destination))
        return {'valid':False,'eligible':False,'fallback':'ordinary_workbench','native':{'counts':{'account.move':1}}}
    monkeypatch.setattr(workbench_intake,'prepare',prepare)
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','intake','--prepare','--output','internal/job/intake'])
    odoo_cli.main()
    result=json.loads(capsys.readouterr().out)
    assert result['fallback']=='ordinary_workbench' and not result['eligible']
    assert captured==[(marker,tmp_path/'job',tmp_path/'workspace',Path('internal/job/intake'))]


def test_intake_compose_dispatch_keeps_result_handoff_and_no_whole_file_output(tmp_path, monkeypatch, capsys):
    (tmp_path/'job').mkdir();(tmp_path/'workspace').mkdir()
    monkeypatch.setenv('EISLEDGER_JOB_DIR',str(tmp_path/'job'))
    monkeypatch.setenv('EISLEDGER_WORKSPACE',str(tmp_path/'workspace'))
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:None)
    def compose(client,job,workspace,bundle,decisions,destination):
        assert bundle==Path('internal/job/intake/bundle.json')
        assert decisions==Path('internal/job/intake/decisions.json')
        assert destination==Path('internal/job/result.json')
        return {'valid':True,'handoff':{'schema_version':1,'result_path':str(destination),'sha256':'a'*64}}
    monkeypatch.setattr(workbench_intake,'compose',compose)
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','intake','internal/job/intake/bundle.json','internal/job/intake/decisions.json','--output','internal/job/result.json'])
    odoo_cli.main()
    result=json.loads(capsys.readouterr().out)
    assert result['valid'] and set(result['handoff'])=={'schema_version','result_path','sha256'}


def test_intake_rejects_conflicting_prepare_inputs_before_native_calls(monkeypatch):
    calls=[];monkeypatch.setattr(odoo_cli,'_recorded_client',lambda:calls.append(True))
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','intake','bundle.json','--prepare','--output','internal/unused'])
    with pytest.raises(SystemExit):odoo_cli.main()
    assert calls==[]
