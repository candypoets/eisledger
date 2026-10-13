"""Offline FX transport and native operation boundaries; no live Odoo."""
import json
import sys
from datetime import date
from types import SimpleNamespace
import pytest
from eisledger import odoo_cli
from eisledger.workbench_fx import run_fx
from test_native_completion_prerequisites import methods


def args(**values):
    return SimpleNamespace(action='coverage', company_id=1, currency='GBP', fx_date='2025-03-12',
                           date_to=None, request_key=None, move_ids=None, save=None, **values)


@pytest.mark.parametrize('action,method', [('coverage','inspect_coverage'), ('acquire','acquire'), ('status','acquisition_status')])
def test_fx_routes_native_requirements_and_retains_proof(tmp_path, action, method):
    a=args();a.action=action;a.request_key='source-bound-request' if action!='coverage' else None
    a.save=tmp_path/'internal'/'fx.json';calls=[]
    class Client:
        def execute_kw(self,*values):
            calls.append(values);return {'status':'covered','sha256':'a'*64,'snapshot_id':3}
    result=run_fx(a,tmp_path,Client)
    assert calls[0][0:2]==('eisledger.currency.rates',method)
    assert calls[0][2][:2]==[1,[{'currency':'GBP','date_from':'2025-03-12','date_to':'2025-03-12'}]]
    if action!='coverage':assert calls[0][2][2]=='source-bound-request'
    assert json.loads(a.save.read_text())['snapshot_id']==3
    assert result['saved']
    with pytest.raises(FileExistsError):run_fx(a,tmp_path,lambda:pytest.fail('no repeat dispatch'))


@pytest.mark.parametrize('change', [{'company_id':0},{'currency':'gbp'},{'fx_date':'wrong'},
                                  {'date_to':'2025-01-01'},{'action':'acquire'},
                                  {'action':'revalue','currency':None,'fx_date':None,'move_ids':[1,1]}])
def test_fx_invalid_input_never_dispatches(tmp_path,change):
    a=args();a.__dict__.update(change)
    with pytest.raises(ValueError):run_fx(a,tmp_path,lambda:pytest.fail('invalid input dispatched'))


def test_fx_cli_is_discoverable_and_calls_recorded_client(tmp_path,monkeypatch,capsys):
    calls=[]
    monkeypatch.setenv('EISLEDGER_WORKSPACE',str(tmp_path))
    monkeypatch.setattr(odoo_cli,'_recorded_client',lambda **kw:SimpleNamespace(execute_kw=lambda *v:(calls.append(v) or {'status':'missing'})))
    monkeypatch.setattr(sys,'argv',['eisledger-odoo','fx','coverage','--company-id','1','--currency','GBP','--date','2025-03-12'])
    odoo_cli.main();assert json.loads(capsys.readouterr().out)['status']=='missing'
    assert calls[0][1]=='inspect_coverage'


class NativeError(Exception):pass
class Rows(list):
    @property
    def ids(self):return [r.id for r in self]
    def exists(self):return self
    def filtered(self,predicate):return Rows(r for r in self if predicate(r))
    def read(self,fields):return [{'id':r.id,'state':r.state,'amount_total_signed':'native-output'} for r in self]


def native_fx(states=('draft',), coverage='covered'):
    cls=methods('odoo_addons/eisledger_currency_rates/models/currency_rates.py','CurrencyEvidence',
        namespace={'UserError':NativeError,'fields':SimpleNamespace(Date=SimpleNamespace(to_string=str))})
    calls=[];company=SimpleNamespace(id=1,currency_id='EUR')
    currency=SimpleNamespace(name='GBP',_convert=lambda *v:(calls.append(('native_convert',v)) or 'native-balance'))
    moves=Rows()
    for i,state in enumerate(states,1):
        line=SimpleNamespace(id=i,currency_id=currency,amount_currency=4950,display_type='product',
            matched_debit_ids=[],matched_credit_ids=[],_get_rate_date=lambda:date(2025,3,12))
        moves.append(SimpleNamespace(id=i,company_id=company,state=state,currency_id=currency,
            date=date(2025,3,15),invoice_date=date(2025,3,12),line_ids=Rows([line]),
            is_invoice=lambda **kw:True,check_access_rights=lambda *v:None,check_access_rule=lambda *v:None,
            write=lambda values:calls.append(('native_write',values))))
    obj=cls();obj.env={'account.move':SimpleNamespace(browse=lambda ids:Rows(m for m in moves if m.id in ids))}
    obj._company=lambda id:company
    obj.inspect_coverage=lambda id,requested:(calls.append(('coverage',requested)) or {'status':coverage})
    return obj,calls,moves


def test_revalue_uses_native_conversion_and_write_without_posting():
    obj,calls,moves=native_fx();result=obj.revalue_drafts(1,[1])
    assert result['status']=='revalued' and result['moves'][0]['state']=='draft'
    assert calls[-1]==('native_write',{'line_ids':[(1,1,{'balance':'native-balance'})]})
    assert {r['date_from'] for r in calls[0][1]}=={'2025-03-12','2025-03-15'}
    assert calls[1][0]=='native_convert' and calls[1][1][0]==4950


@pytest.mark.parametrize('states,coverage',[(('draft','posted'),'covered'),(('draft',),'missing')])
def test_revalue_validates_entire_selection_before_mutation(states,coverage):
    obj,calls,moves=native_fx(states,coverage)
    with pytest.raises(NativeError):obj.revalue_drafts(1,moves.ids)
    assert not any(c[0] in {'native_convert','native_write'} for c in calls)
