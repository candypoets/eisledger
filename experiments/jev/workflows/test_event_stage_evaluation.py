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


def test_wrong_pos_treatment_stops_stage_even_when_source_totals_match(tmp_path,monkeypatch):
    source=tmp_path/'retail';source.mkdir();out=tmp_path/'result';out.mkdir()
    definition={'id':'POS-A','stage':1,'date':'2025-01-04','due':'2025-01-28','partner':'Walk-in customer',
                'currency':'EUR','pos':True,'kind':'sale','tax':'17','description':'Bicycle accessory sale; POS receipt'}
    totals={'amount_untaxed':250,'amount_tax':42.5,'amount_total':292.5}
    expected={'checks':['pos_not_double_revenue'],'invoices':{'POS-A':{'source':definition,**totals}},'bank':[]}
    (source/'private-expectations.json').write_text(json.dumps(expected))
    snapshot={'scope':'complete_tenant_snapshot','companyId':1,'bank':[],'payroll':[],
              'invoices':[{'id':1,'ref':'POS-A','invoice_date':definition['date'],'invoice_date_due':definition['due'],
                           'partner_name':'Walk-in customer','currency_name':'EUR','move_type':'out_receipt','state':'posted',**totals}],
              'accounts':[{'id':8,'code':'706100','account_type':'income','company_id':[1,'Shop']}],
              'taxBindings':[{'module':'account','name':'1_lu_2015_tax_VB-PA-17','res_id':177}],
              'journalItems':[{'id':3,'move_id':[1,'POS-A'],'account_id':[8,'Goods'],'tax_ids':[198]}]}
    monkeypatch.setattr(evaluator,'capture',lambda manifest:snapshot)
    result=evaluator.evaluate_stage({},source,1,out)
    assert result['counts']['matched']==1
    assert result['counts']['mismatch']==1
    report=json.loads((out/'record-comparison.json').read_text())
    assert report['posTreatmentChecks'][0]['issues']==['native_tax_template_mismatch']
    snapshot['journalItems'][0]['tax_ids']=[177]
    assert evaluator.evaluate_stage({},source,1,out)['counts']['mismatch']==0
