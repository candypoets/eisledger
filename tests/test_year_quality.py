import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'acceptance'))
from year_scenarios.quality import duplicate_invoices, preparation_observations, capability_failures
from year_scenarios.quality import comparative_observation
import json


def test_comparatives_require_actual_odoo_calculation_not_opening_entry():
    expected={'period':['2025-01-01','2025-12-31'],
              'forms':{'CA_BILANABR':{'202':'50000','406':'50000'},'CA_COMPPABR':{'670':'0'}}}
    ledger={'moves':[{'date':'2025-01-01','amount_total':50000,'state':'posted'}]}
    assert comparative_observation(expected,ledger)['status']=='failed'
    snapshot={'period_start':'2025-01-01','period_end':'2025-12-31',
              'forms':{'CA_BILANABR':{'202':'50000.00','406':'50000.00'},'CA_COMPPABR':{'670':'0.00'}}}
    ledger['annual_versions']=[{'id':1,'snapshot_json':json.dumps(snapshot)}]
    assert comparative_observation(expected,ledger)['status']=='passed'
    snapshot['forms']['CA_BILANABR']['202']='0'
    ledger['annual_versions'].append({'id':2,'snapshot_json':json.dumps(snapshot)})
    assert comparative_observation(expected,ledger)['status']=='failed'  # latest, not stale success


def test_comparative_check_missing_malformed_and_wrong_period_fail_closed():
    expected={'period':['2025-01-01','2025-12-31'],'forms':{'CA_BILANABR':{'202':'50000'}}}
    for rows in ({'unavailable':'Error'},[{'id':1,'snapshot_json':'bad'}],
                 [{'id':1,'snapshot_json':json.dumps({'period_start':'2024-01-01','period_end':'2024-12-31'})}]):
        assert comparative_observation(expected,{'annual_versions':rows})['status']=='failed'
    assert comparative_observation(None,{})['status']=='not_evaluated'


def test_duplicates_ignore_cancelled_and_distinct_counterparties():
    row={'id':1,'state':'posted','move_type':'in_invoice','ref':'EXACT-01',
         'invoice_date':'2025-01-01','partner_id':[2,'Supplier'],'currency_id':[1,'EUR']}
    assert duplicate_invoices({'moves':[row,dict(row,id=2,state='cancel')]}) == []
    assert duplicate_invoices({'moves':[row,dict(row,id=2,partner_id=[3,'Other'])]}) == []
    assert duplicate_invoices({'moves':[row,dict(row,id=2)]}) == [
        {'reference':'EXACT-01','record_ids':[1,2]}]


def test_blocker_is_not_automatically_justified():
    rows=preparation_observations({'filing_preparations':[{'kind':'year_end',
        'blockers':[{'code':'missing','message':'Claim only'}]}]})
    assert rows[0]['blocker_justification']=='requires_source_review'


def test_capabilities_fail_closed():
    assert capability_failures({'yes':True,'no':False,'unknown':None})==['no','unknown']
