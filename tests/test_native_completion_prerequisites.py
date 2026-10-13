"""Exercise native provider methods and real downstream validators, offline."""
import ast
import importlib
import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace
import pytest
from test_ecdf_generators import services
from eisledger.accounting_workbench import transport_contract

ROOT=Path(__file__).parents[1]


def methods(path, class_name, base=object, namespace=None):
    tree=ast.parse((ROOT/path).read_text())
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name==class_name)
    funcs=[n for n in cls.body if isinstance(n,ast.FunctionDef)]
    for f in funcs:f.decorator_list=[]
    cls.body=funcs;cls.bases=[ast.Name(id='Base',ctx=ast.Load())];cls.decorator_list=[]
    ns={'Base':base,**(namespace or {})}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[cls],type_ignores=[])),str(path),'exec'),ns)
    return ns[class_name]


@pytest.mark.parametrize('year',range(2023,2027))
def test_standard_identity_defaults_use_effective_leaf_fields(services,year):
    module=importlib.import_module('odoo.addons.l10n_lu_ecdf_base.services.reporting_defaults')
    for identity,(code,kind,field) in module.STANDARD.items():
        assert module.standard_fields('account.1_'+identity,code.ljust(6,'0'),kind,year)==[field]
        assert module.standard_fields('custom.'+identity,code,kind,year)==[]
        assert module.standard_fields('account.1_'+identity,code+'9',kind,year)==[]
        assert module.standard_fields('account.1_'+identity,code,'asset_current',year)==[]
        assert module.standard_fields('account.1_'+identity,code,kind,year,'TVA_DECAS')==[]
    assert module.standard_fields('account.1_lu_2011_account_6121','612100','expense',year)==[]
    with pytest.raises(ValueError,match='Unsupported'):
        module.standard_fields('account.1_lu_2020_account_7033','703300','income',2027)


def test_explicit_override_and_disabled_defaults_survive(services):
    cls=methods('odoo_addons/l10n_lu_ecdf_base/models/account_reporting.py','AccountReporting',
                namespace={'__name__':'odoo.addons.l10n_lu_ecdf_base.models.account_reporting',
                           '__package__':'odoo.addons.l10n_lu_ecdf_base.models'})
    class Accounts(cls):
        def __iter__(self):return iter(self.rows)
        def get_external_id(self):return {r.id:'account.1_lu_2020_account_7033' for r in self.rows}
    accounts=Accounts()
    def row(id,explicit='',enabled=True,country='LU'):
        value = SimpleNamespace(id=id, name='Sales of services not mentioned above',lu_annual_vat_fields=explicit,lu_annual_vat_override_set=bool(explicit),lu_standard_reporting_defaults=enabled,
            code='703300',account_type='income',company_id=SimpleNamespace(country_id=SimpleNamespace(code=country)))
        value.with_context=lambda **kw:value
        return value
    accounts.rows=[row(1),row(2,'002'),row(3,enabled=False),row(4,country='DE')]
    assert accounts._lu_annual_reporting_fields(2025)=={1:['004'],2:['002'],3:[],4:[]}
    accounts.rows[0].name='Repurposed account'
    assert accounts._lu_annual_reporting_fields(2025)[1]==[]


class Lines:
    def __init__(self,days):self.days=days
    def mapped(self,field):
        # Custom-account placement is exercised on real Odoo; this fake has no used accounts.
        if field=='account_id':return []
        assert field=='date';return self.days


class Known(list):
    def read(self,fields):return []


class Annual:
    def __init__(self,entries,known=()):self.entries=entries;self.known=Known(known)
    def search(self,domain):return self.known
    def _ledger_reporting_inputs(self,year,form):return self.entries,[]


def vat_native(services,entries,regime='quarterly',known=(),year=2025):
    mapper=importlib.import_module('odoo.addons.l10n_lu_ecdf.services.annual_ledger')
    class Base:
        def _completion_providers(self,company,lines):return []
    cls=methods('odoo_addons/l10n_lu_ecdf/models/completion.py','VatCompletion',Base,
                {'json':json,'derive_annual_fields':mapper.derive_annual_fields})
    native=cls();native.env={'lu.annual.vat.declaration':Annual(entries,known)}
    company=SimpleNamespace(id=1,l10n_lu_vat_filing_regime=regime)
    result=native._completion_providers(company,Lines([date(year,3,1)]))[-1]
    return result,mapper


def test_missing_inputs_group_per_account_and_match_downstream_then_clear(services):
    entries=[{'id':i,'account_id':372,'account_type':'expense','balance':'350','annual_fields':[]} for i in (1,2,3)]
    result,mapper=vat_native(services,entries)
    _,report_issues,_=mapper.derive_annual_fields(2025,entries)
    assert len(report_issues)==3
    assert len(result['issues'])==1 and result['issues'][0]['ids']==[372]
    assert result['issues'][0]['line_ids']==[1,2,3]
    assert result['issues'][0]['field']=='lu_annual_vat_fields'
    for row in entries:row['annual_fields']=['332']
    result,_=vat_native(services,entries)
    assert result['issues']==[]
    assert mapper.derive_annual_fields(2025,entries)[1]==[]


def test_known_default_does_not_resolve_cash_recognition_or_unknown_regime(services):
    entry={'id':1,'account_id':601,'account_type':'income','balance':'-1750','annual_fields':['004']}
    known=[SimpleNamespace(form_type='TVA_DECA',choice_fields_json='{"205":true}')]
    result,_=vat_native(services,[entry],regime='unknown',known=known)
    assert {i['code'] for i in result['issues']}=={'vat_filing_regime_missing','cash_account_classification'}
    assert result['issues'][1]['line_ids']==[1]


def test_unknown_purchase_purpose_and_unsupported_year_remain_native_gaps(services):
    entry={'id':9,'account_id':77,'account_type':'asset_current','balance':'17','tags':[{'field':'458','sign':1}]}
    result,_=vat_native(services,[entry])
    assert result['issues'][0]['code']=='purchase_category_missing'
    assert result['issues'][0]['field']=='lu_vat_purchase_category'
    result,_=vat_native(services,[entry],year=2027)
    assert result['issues'][0]['code']=='vat_input_profile_unavailable'


def test_pcn_provider_reuses_report_validator_and_native_aggregation(services):
    class Base:
        def _completion_providers(self,c,l):return []
    cls=methods('odoo_addons/l10n_lu_ecdf_annual_accounts/models/completion.py','AnnualCompletion',Base,
                {'pcn_mapping_issues':services[1].pcn_mapping_issues, 'UserError': ValueError})
    calls=[]
    accounts=[SimpleNamespace(id=1,code='703300',name='Services',lu_pcn_code=False,lu_default_pcn_code=False),
              SimpleNamespace(id=2,code='CUSTOM',name='Custom',lu_pcn_code=False,lu_default_pcn_code=False)]
    def read_group(domain,fields,groupby,lazy):
        calls.append((domain,fields,groupby));return [{'account_id':[r.id,r.name],'balance':10} for r in accounts]
    native=cls();native.env={'account.move.line':SimpleNamespace(read_group=read_group),
                             'account.account':SimpleNamespace(browse=lambda ids:accounts),
                             'lu.annual.accounts':SimpleNamespace(search=lambda domain:[])}
    company=SimpleNamespace(id=1,compute_fiscalyear_dates=lambda day:{'date_from':date(day.year,1,1),'date_to':date(day.year,12,31)})
    result=native._completion_providers(company,Lines([date(2025,1,2)]))[-1]
    assert len(result['issues'])==1 and result['issues'][0]['ids']==[2]
    assert calls[0][1]==['account_id','balance:sum']
    accounts[1].lu_pcn_code='7033'
    assert native._completion_providers(company,Lines([date(2025,1,2)]))[-1]['issues']==[]


def test_actual_completion_fingerprint_detects_unregistered_input_change():
    contract=transport_contract()
    cls=methods('odoo_addons/l10n_lu_ecdf_base/models/completion.py','Completion',namespace={'digest':contract.digest,'UserError':ValueError})
    class Rows:
        def read(self,fields):return [{'id':1,'write_date':self.version}]
        version='one'
    lines=Rows();accounts=Rows();lines.account_id=accounts
    company=Rows();company.id=1
    native=cls();native._company=lambda:company
    native.env={'account.move.line':SimpleNamespace(search=lambda *a,**k:lines)}
    native._completion_providers=lambda *a:[{'capability':'vat','state':'checked','issues':[]}]
    first=native.completion_check()
    assert native.completion_validate(first['fingerprint'])['current']
    accounts.version='two'
    assert native.completion_validate(first['fingerprint'])['current'] is False
    assert not first['mutations'] and not first['reports_generated']


def test_payroll_preserves_actual_issue_ownership_and_missing_attempt():
    cls=methods('odoo_addons/eisledger_lu_payroll/models/completion.py','PayrollCompletion')
    actual={'code':'tax_card_missing','category':'client_document','required_fact_or_document':'Current tax card', 'blocks_finalization':True}
    cases=[SimpleNamespace(id=1,_name='eisledger.lu.payroll.case',write_date='one',_inspection_payload=lambda:{'latest_attempt':{'issues':[actual]}}),
           SimpleNamespace(id=2,_name='eisledger.lu.payroll.case',write_date='one',_inspection_payload=lambda:{'latest_attempt':None})]
    native=cls();native.env={'eisledger.lu.payroll.case':SimpleNamespace(search=lambda *a,**k:cases)}
    result=native._eisledger_completion_inputs(SimpleNamespace(id=1),None)
    assert result['issues'][0]['suggested_owner']=='client' and result['issues'][0]['message']=='Current tax card'
    assert result['issues'][1]['code']=='payroll_not_prepared'
    assert result['issues'][1]['ids']==[2]


def test_expanded_defaults_classify_named_purposes_but_never_guess_ambiguous_accounts(services):
    module=importlib.import_module('odoo.addons.l10n_lu_ecdf_base.services.reporting_defaults')
    defaults=importlib.import_module('odoo.addons.l10n_lu_ecdf_base.services.account_reporting')
    for code,field in [('6135','188'),('6146','331'),('61845','287'),('61853','345')]:
        identity=next(k for k,v in module.STANDARD.items() if v[0]==code)
        assert defaults.account_defaults(code.ljust(6,'0'),'expense',year=2025,xmlid='account.1_'+identity)[0]==field
        assert defaults.account_defaults(code.ljust(6,'0'),'expense')[0]==''
    for code in module.AMBIGUOUS:
        assert defaults.account_defaults(code.ljust(6,'0'),'expense',year=2025,
            xmlid='account.1_lu_2011_account_'+code)[0]==''
    assert module.CHART_SHA256 and module.CHART_SOURCE.endswith('account.account-lu.csv')


@pytest.mark.parametrize('year',range(2023,2027))
def test_annual_eu_service_tag_has_explicit_leaf_and_preserves_sign_override_and_unknowns(services,year):
    mapper=importlib.import_module('odoo.addons.l10n_lu_ecdf.services.annual_ledger')
    entry={'id':1,'account_id':10,'account_type':'income','balance':'-100.00',
           'annual_fields':['004'],'tax_tag_invert':True,'tags':[{'field':'423','sign':1}]}
    values,issues,trace=mapper.derive_annual_fields(year,[entry])
    assert values=={'004':'100.00','423':'100.00'} and not issues
    assert len(trace)==2
    entry['tags']=[{'field':'424','sign':1}]
    values,issues,_=mapper.derive_annual_fields(year,[entry])
    assert values=={'004':'100.00'} and issues[0]['kind']=='unmapped_tax_tag'
    entry['tags']=[{'field':'423','sign':1}]
    values,issues,_=mapper.derive_annual_fields(year,[entry],{'tags':{'423':{'field':None,'reason':'Explicit evidenced omission'}}})
    assert values=={} and issues[0]['kind']=='unmapped_account'
