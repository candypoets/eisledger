import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import evaluate_event_stage as evaluator


def test_only_released_records_are_compared_and_gaps_remain_explicit(tmp_path,monkeypatch):
    source=tmp_path/'scenario';source.mkdir();out=tmp_path/'result';out.mkdir()
    expected={'checks':['bank_reconciliation','payroll_calculation'], 'invoices':{
        key:{'source':{'id':key,'stage':stage,'date':'2025-01-01','due':'2025-01-31','partner':'Supplier','currency':'EUR'},'amount_untaxed':100,'amount_tax':17,'amount_total':117}
        for key,stage in [('CURRENT',1),('FUTURE',2)]},'bank':[
        {'id':'OPEN','stage':0},
        {'id':'PAY','stage':1,'reference':'CURRENT','date':'2025-01-15','currency':'EUR','amount':117},
        {'id':'LATER','stage':2},
    ]}
    (source/'private-expectations.json').write_text(json.dumps(expected))
    monkeypatch.setattr(evaluator,'capture',lambda manifest:{'scope':'complete_tenant_snapshot','invoices':[],'bank':[],'payroll':[]})
    result=evaluator.evaluate_stage({},source,1,out)
    assert result['counts']=={'matched':0,'missing':2,'duplicate':0,'mismatch':0}
    report=json.loads((out/'record-comparison.json').read_text())
    assert {r['identity'] for r in report['results']}=={'CURRENT','PAY'}
    assert report['completeScenarioPass'] is False
    assert len(report['semanticChecks'])==2
    assert report['excludedOpeningRepresentation'] and report['payrollLimit']
