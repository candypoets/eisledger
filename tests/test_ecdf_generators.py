"""Pure filing services: no Odoo connection or private client fixtures."""
import hashlib
import importlib
import json
import sys
import types
from datetime import date
from decimal import Decimal
from pathlib import Path
import xml.etree.ElementTree as ET
import pytest

ROOT=Path(__file__).resolve().parents[1]
ADDONS=ROOT/'odoo_addons'

@pytest.fixture
def services():
    old={k:v for k,v in sys.modules.items() if k=='odoo' or k.startswith('odoo.')}
    for name,path in [('odoo',ADDONS),('odoo.addons',ADDONS)]+[(f'odoo.addons.{m}{s}',ADDONS/m/('services' if s else '')) for m in ('l10n_lu_ecdf_base','l10n_lu_ecdf','l10n_lu_ecdf_annual_accounts') for s in ('','.services')]:
        module=types.ModuleType(name);module.__path__=[str(path)];sys.modules[name]=module
    modules=[importlib.import_module(n) for n in ('odoo.addons.l10n_lu_ecdf.services.tva_form','odoo.addons.l10n_lu_ecdf_annual_accounts.services.annual_xml','odoo.addons.l10n_lu_ecdf_base.services.profiles')]
    yield modules
    for k in list(sys.modules):
        if k=='odoo' or k.startswith('odoo.'):
            del sys.modules[k]
    sys.modules.update(old)

@pytest.fixture
def transport():
    party={'MatrNbr':'20210000000','RCSNbr':'B123456','VATNbr':'12345678'}
    return dict(file_reference='ABCDEFX20260602T11120801',interface='ABCDEF',agent=party,declarer=party)

@pytest.mark.parametrize('year',range(2023,2027))
@pytest.mark.parametrize('base,tax,rate',[('701','702','17'),('901','902','16'),('703','704','14'),('903','904','13'),('705','706','8'),('905','906','7'),('031','040','3')])
def test_effective_rate_fields_and_credit_notes(services,transport,year,base,tax,rate):
    q,*_=services
    # Domestic sale and reversing credit note use matching signed leaf fields.
    for sign in (1,-1):
        amount=Decimal('100.00')*sign
        xml,values=q.build_tva_xml(**transport,year=year,period=1,fields={'472':amount,base:amount,tax:Decimal(rate)*sign})
        assert values[tax]==Decimal(rate)*sign
        assert values['103']==Decimal(rate)*sign
        assert q.validate_tva_xml(xml)==[]

@pytest.mark.parametrize('year',[2022,2027,1999])
def test_unpinned_year_rejected(services,transport,year):
    with pytest.raises(ValueError,match='Unsupported'):
        services[0].build_tva_xml(**transport,year=year,period=1,fields={})

@pytest.mark.parametrize('field',['9999','freetext'])
def test_unknown_even_zero_is_not_silently_omitted(services,transport,field):
    with pytest.raises(ValueError,match='Unknown'):
        services[0].build_tva_xml(**transport,year=2026,period=1,fields={field:0})

def test_reverse_charge_deduction_is_independent(services,transport):
    xml,values=services[0].build_tva_xml(**transport,year=2026,period=1,fields={'751':'100','752':'17'})
    assert values['410']==17
    assert values['461']==0
    assert values['105']==17
    xml,values=services[0].build_tva_xml(**transport,year=2026,period=1,fields={'751':'100','752':'17','461':'8.50'})
    assert values['105']==Decimal('8.50')

def test_totals_reject_inconsistent_domestic_base(services,transport):
    with pytest.raises(ValueError,match='022'):
        services[0].build_tva_xml(**transport,year=2026,period=1,fields={'701':'100','702':'17'})

def test_zero_deterministic_and_rounding(services,transport):
    q=services[0]
    args=dict(**transport,year=2026,period=1,fields={})
    assert q.build_tva_xml(**args)==q.build_tva_xml(**args)
    _,v=q.build_tva_xml(**{**args,'fields':{'741':'20.65','742':'3.51','751':'3.01','752':'0.51'}})
    assert v['410']==Decimal('4.02')

def test_no_nonzero_selection_drop(services,transport):
    with pytest.raises(ValueError,match='cannot be omitted'):
        services[0].build_tva_xml(**transport,year=2026,period=1,fields={'751':'100','752':'17'},field_selection=['751'])


def account_args():
    return dict(year=2024,period_start='2024-01-01',period_end='2024-12-31',as_of='2026-09-08',accounts=[{'code':'101','current':'-100','previous':'-50'},{'code':'5131','current':'100','previous':'50'}],average_staff=0,small_entity_confirmed=True,source_evidence=[{'reference':'synthetic','sha256':'a'*64}])


@pytest.mark.parametrize('evidence', [None, [], 'DO_NOT_ECHO', {'sources': []},
    ['DO_NOT_ECHO'], [{'path':'source.pdf','sha256':'a'*64}],
    [{'reference':'source.pdf','sha256':'z'*64}], [{'reference':' ','sha256':'a'*64}],
    [{'reference':17,'sha256':'a'*64}], [{'reference':'source.pdf','sha256':False}]])
def test_annual_evidence_shape_has_actionable_non_echoing_error(services, evidence):
    args=account_args();args['source_evidence']=evidence
    with pytest.raises(ValueError, match='JSON array') as error:
        services[1].annual_snapshot(**args)
    assert 'reference' in str(error.value) and 'sha256' in str(error.value)
    assert 'DO_NOT_ECHO' not in str(error.value)


def test_audited_snapshot_can_add_its_own_references_but_not_accept_wrapper(services):
    assert services[1].validate_source_evidence([],allow_empty=True)==[]
    with pytest.raises(ValueError):
        services[1].validate_source_evidence({'sources':[]},allow_empty=True)

def test_pcn_standard_mapping_comparatives_and_group(services,transport):
    a=services[1];snapshot=a.annual_snapshot(**account_args())
    b=snapshot['forms']['CA_BILANABR']
    assert b['201']==b['405']=='100.00'
    assert b['202']==b['406']=='50.00'
    xml=a.build_annual_accounts_xml(snapshot=snapshot,**transport)
    root=ET.fromstring(xml)
    assert len(root.findall('.//{*}DeclarationGroup'))==1
    assert len(root.findall('.//{*}Declaration'))==3
    assert root.find('.//{*}MappingTable').get('mapping')=='standard'
    assert a.build_annual_accounts_xml(snapshot=snapshot,**transport)==xml
    assert not root.findall('.//{*}NumericField[@id="2955"]')

def test_pcn_result_and_expense_mapping(services):
    args=account_args();args['accounts'] += [{'code':'7021','current':'-200','previous':0},{'code':'601','current':'30','previous':0},{'code':'5131','current':'170','previous':0}]
    s=services[1].annual_snapshot(**args)
    assert s['forms']['CA_COMPPABR']['669']=='170.00'
    assert s['forms']['CA_BILANABR']['321']=='170.00'
    assert s['forms']['CA_BILANABR']['201']=='270.00'

@pytest.mark.parametrize('code',['999999','142','703'])
def test_pcn_unmapped_closed_and_parent_balances_fail(services,code):
    args=account_args();args['accounts'][0]['code']=code
    with pytest.raises(ValueError):services[1].annual_snapshot(**args)

def test_pcn_unbalanced_and_future_dates_fail(services):
    args=account_args();args['accounts'][0]['current']='-99'
    with pytest.raises(ValueError,match='Unbalanced'):services[1].annual_snapshot(**args)
    args=account_args();args['as_of']='2024-01-01'
    with pytest.raises(ValueError,match='dates'):services[1].annual_snapshot(**args)

def test_official_resource_checksums():
    resources=ADDONS/'l10n_lu_ecdf_base/resources/forms'
    for item in json.loads((resources/'sources.json').read_text()):
        assert hashlib.sha256((resources/item['file']).read_bytes()).hexdigest()==item['sha256']

def test_variable_rate_is_explicit_and_fractional(services,transport):
    q=services[0]
    with pytest.raises(ValueError,match='Explicit rate'):
        q.build_tva_xml(**transport,year=2024,period=1,fields={'472':'100','033':'100','042':'5.50'})
    xml,v=q.build_tva_xml(**transport,year=2024,period=1,fields={'472':'100','033':'100','042':'5.50','403':'5.50'})
    assert v['042']==Decimal('5.50')
    assert q.validate_tva_xml(xml)==[]

def test_other_xml_invalid_inputs_fail_without_validator_crash(services,transport):
    q=services[0]
    xml,_=q.build_tva_xml(**transport,year=2024,period=1,fields={})
    assert q.validate_tva_xml(xml.replace('id="105"','id="9999"'))
    assert q.validate_tva_xml(xml.replace('<Period>1</Period>','<Period>13</Period>'))
    assert q.validate_tva_xml(xml.replace('<Choice id="205">0','<Choice id="205">1'))

def test_annual_xml_rejects_unknown_and_tampered_totals(services,transport):
    a=services[1];s=a.annual_snapshot(**account_args())
    s['forms']['CA_BILANABR']['9999']='1'
    with pytest.raises(ValueError,match='Unknown'):a.build_annual_accounts_xml(snapshot=s,**transport)
    del s['forms']['CA_BILANABR']['9999'];s['forms']['CA_BILANABR']['201']='99'
    with pytest.raises(ValueError,match='arithmetic'):a.build_annual_accounts_xml(snapshot=s,**transport)

def test_explicit_pcn_mapping_preserves_source_codes(services):
    args=account_args();args['accounts'][1]['code']='513003';args['accounts'][1]['pcn_code']='5131'
    s=services[1].annual_snapshot(**args)
    assert s['accounts'][1]['code']=='513003'
    assert s['forms']['CA_BILANABR']['201']=='100.00'


def test_mapping_diagnostics_report_all_nonzero_gaps_without_guessing(services):
    accounts = [
        {'code': '513001', 'name': 'Bank', 'current': '100', 'previous': '0'},
        {'code': '703001', 'name': 'Services', 'current': '-100', 'previous': '-50'},
        {'code': '703', 'name': 'Parent', 'current': '0', 'previous': '20'},
        {'code': '999', 'name': 'Unused', 'current': '0', 'previous': '0'},
    ]
    issues = services[1].pcn_mapping_issues(2025, accounts)
    assert [x['source_code'] for x in issues] == ['513001', '703001', '703']
    assert issues[1]['columns'] == ['current', 'previous']
    assert issues[-1]['problem'] == 'leaf_allocation_or_unclosed_balance_required'
    accounts[0]['pcn_code'] = '5131'
    accounts[1]['pcn_code'] = '7033'
    accounts[2]['pcn_code'] = '7033'
    assert services[1].pcn_mapping_issues(2025, accounts) == []

@pytest.mark.parametrize('year', range(2023, 2027))
@pytest.mark.parametrize('month', range(1, 13))
def test_monthly_profile_periods_determinism_and_schema(services, transport, year, month):
    q = services[0]
    xml, values = q.build_monthly_tva_xml(**transport, year=year, period=month, fields={})
    assert q.validate_monthly_tva_xml(xml) == []
    assert q.build_monthly_tva_xml(**transport, year=year, period=month, fields={})[0] == xml
    root = ET.fromstring(xml)
    ns = {'e': q.ECDF_NAMESPACE}
    assert root.find('.//e:Declaration', ns).attrib['type'] == 'TVA_DECM'
    assert root.find('.//e:Period', ns).text == str(month)
    assert values['105'] == 0
    assert q.validate_tva_xml(xml)  # Quarterly validator must reject monthly XML.
    from odoo.addons.l10n_lu_ecdf_base.services.ecdf import validate_xsd
    assert validate_xsd(xml, (ADDONS/'l10n_lu_ecdf_base/resources/ecdf-envelope-v1.1.xsd').read_bytes()) == []

@pytest.mark.parametrize('year', range(2023, 2027))
@pytest.mark.parametrize('base,tax,rate', [('701','702','17'),('901','902','16'),('703','704','14'),('903','904','13'),('705','706','8'),('905','906','7'),('031','040','3')])
def test_monthly_effective_rates_credit_notes_and_rounding(services, transport, year, base, tax, rate):
    q = services[0]
    for sign in (1, -1):
        amount = Decimal('100.05') * sign
        expected = Decimal(rate) * sign  # Explicit fixture VAT, not recomputed from base.
        xml, values = q.build_monthly_tva_xml(**transport, year=year, period=2, fields={'472':amount, base:amount, tax:expected})
        assert values[tax] == values['103'] == expected
        assert q.validate_monthly_tva_xml(xml) == []

@pytest.mark.parametrize('period', [0, 13, -1, True, 1.0, '2'])
def test_monthly_invalid_period(services, transport, period):
    with pytest.raises(ValueError, match='calendar-month'):
        services[0].build_monthly_tva_xml(**transport, year=2024, period=period, fields={})

@pytest.mark.parametrize('start,end,valid', [
    ('2024-02-01','2024-02-29',True), ('2023-02-01','2023-02-28',True),
    ('2026-04-01','2026-04-30',True), ('2025-12-01','2025-12-31',True),
    ('2024-02-01','2024-02-28',False), ('2024-02-02','2024-02-29',False),
    ('2024-01-01','2024-03-31',False), ('2024-12-01','2025-12-31',False)])
def test_exact_calendar_month_dates(services,start,end,valid):
    fn = services[0].calendar_month_number
    if valid:
        assert fn(date.fromisoformat(start),date.fromisoformat(end)) == date.fromisoformat(start).month
    else:
        with pytest.raises(ValueError, match='exact calendar-month'):
            fn(date.fromisoformat(start),date.fromisoformat(end))


def test_monthly_unsupported_fields_regime_and_tampering(services, transport):
    q = services[0]
    with pytest.raises(ValueError, match='Unknown'):
        q.build_monthly_tva_xml(**transport,year=2026,period=12,fields={'9999':'1'})
    with pytest.raises(ValueError, match='Unsupported'):
        q.build_monthly_tva_xml(**transport,year=2022,period=12,fields={})
    xml, values=q.build_monthly_tva_xml(**transport,year=2024,period=12,fields={'751':'100','752':'17','461':'8.50'})
    assert values['410'] == 17 and values['105'] == Decimal('8.50')
    assert q.validate_monthly_tva_xml(xml.replace('id="205">0','id="205">1'))
    assert q.validate_monthly_tva_xml(xml.replace('<Period>12</Period>','<Period>13</Period>'))
    assert q.validate_monthly_tva_xml(xml.replace('type="TVA_DECM"','type="TVA_DECT"'))
    assert q.validate_monthly_tva_xml(xml.replace('id="105">8,50','id="105">0,00'))


def test_monthly_independently_pinned_controls_match_periodic_calculations(services):
    for year in range(2023,2027):
        monthly=services[2].load_profile('TVA_DECM',year)
        quarterly=services[2].load_profile('TVA_DECT',year)
        assert monthly['type'] == 'TVA_DECM' and monthly['sha256'] != quarterly['sha256']
        for key in ('fields','formulas','aliases','required','ranges','forbidden','rates'):
            assert monthly[key] == quarterly[key]


@pytest.mark.parametrize('form_type', ['TVA_DECT', 'TVA_DECM'])
@pytest.mark.parametrize('supplied', ['16.99', '17.01', '0.00', '-16.99'])
def test_periodic_preserves_supplied_tax_not_rate_product(services, transport, form_type, supplied):
    q = services[0]
    base = '-100' if supplied.startswith('-') else '100'
    xml, values = q.build_tva_xml(**transport, year=2024, period=1,
        form_type=form_type, fields={'472':base, '701':base, '702':supplied})
    assert values['702'] == values['103'] == Decimal(supplied)
    assert q.validate_tva_xml(xml, form_type=form_type) == []


@pytest.mark.parametrize('form_type', ['TVA_DECT', 'TVA_DECM'])
@pytest.mark.parametrize('base,tax', [('701','702'), ('901','902'), ('751','752'), ('033','042'), ('416','417'), ('451','452')])
def test_periodic_missing_tax_is_not_inferred(services, transport, form_type, base, tax):
    with pytest.raises(ValueError, match='tax amount ' + tax):
        services[0].build_tva_xml(**transport, year=2024, period=1,
            form_type=form_type, fields={base:'100'})


@pytest.mark.parametrize('form_type', ['TVA_DECT', 'TVA_DECM'])
@pytest.mark.parametrize('regime', ['cash', 'accrual'])
def test_periodic_explicit_regime_roundtrip(services, transport, form_type, regime):
    q = services[0]
    xml, _ = q.build_tva_xml(**transport, year=2024, period=1, fields={},
                           form_type=form_type, accounting_regime=regime)
    assert q.validate_tva_xml(xml, form_type=form_type, accounting_regime=regime) == []
    opposite = 'cash' if regime == 'accrual' else 'accrual'
    assert q.validate_tva_xml(xml, form_type=form_type, accounting_regime=opposite)
    with pytest.raises(ValueError, match='regime'):
        q.build_tva_xml(**transport, year=2024, period=1, fields={}, accounting_regime='auto')


@pytest.mark.parametrize('engine,formula,subformula', [
    ('python','0',''), ('domain','[]',''), ('tax_tags','701 + 702',''),
    ('aggregation','LUTAX_701.balance * 2',''),
    ('aggregation','LUTAX_701.balance + 100',''),
    ('aggregation','LUTAX_701.balance garbage',''),
    ('aggregation','LUTAX_701.balance LUTAX_702.balance',''),
    ('aggregation','LUTAX_701.balance','if_above(EUR(0))'),
    ('external','most_recent','editable'),
])
def test_periodic_report_parser_rejects_unsupported_even_overridden(services, engine, formula, subformula):
    definitions = {'701':('tax_tags','701',''), '702':('tax_tags','702',''),
                   '472':(engine,formula,subformula)}
    with pytest.raises(ValueError, match='Unsupported'):
        services[0].evaluate_report_definitions(definitions, {'701':'100'}, {'472':'100'})


def test_periodic_report_parser_references_cycles_and_signed_sums(services):
    evaluate = services[0].evaluate_report_definitions
    definitions = {'701':('tax_tags','701',''), '702':('tax_tags','702',''),
        '472':('aggregation','LUTAX_701.balance - LUTAX_702.balance','cross_report')}
    assert evaluate(definitions, {'701':'100','702':'16.99'}, {})['472'] == Decimal('83.01')
    definitions['472'] = ('aggregation','LUTAX_999.balance','')
    with pytest.raises(ValueError, match='Unknown'):
        evaluate(definitions, {}, {})
    definitions['472'] = ('aggregation','LUTAX_472.balance','')
    with pytest.raises(ValueError, match='Circular'):
        evaluate(definitions, {}, {})



















@pytest.mark.parametrize('year', range(2023, 2027))
@pytest.mark.parametrize('amount', ['16.99', '-16.99', '0.00'])
def test_restored_annual_preserves_supplied_tax(services, transport, year, amount):
    annual = importlib.import_module('odoo.addons.l10n_lu_ecdf.services.annual_tva')
    # Deliberately differs from aggregate base * rate: accounting is authoritative.
    args = dict(**transport, year=year, fields={'004':'100', '701':'100', '702':amount},
                regime='annual_only', choices={'999':1}, as_of='2027-01-01')
    xml, snapshot = annual.build_annual_tva_xml(**args)
    assert snapshot['fields']['702'] == amount
    assert snapshot['fields']['103'] == amount
    assert not any(item['field'] == '702' for item in snapshot['rounding_adjustments'])
    assert annual.build_annual_tva_xml(**args) == (xml, snapshot)
    root = ET.fromstring(xml)
    assert root.find('.//{*}NumericField[@id="702"]').text.replace(",", ".") == amount


def test_restored_annual_missing_tax_is_not_calculated(services, transport):
    annual = importlib.import_module('odoo.addons.l10n_lu_ecdf.services.annual_tva')
    with pytest.raises(ValueError, match='tax amount 702 required'):
        annual.build_annual_tva_xml(**transport, year=2024, fields={'004':100,'701':100},
                                   regime='annual_only', choices={'999':1})


@pytest.mark.parametrize('regime,count,form', [('monthly',12,'TVA_DECM'),('quarterly',4,'TVA_DECT')])
def test_restored_annual_reconciles_all_periods(services, transport, regime, count, form):
    annual = importlib.import_module('odoo.addons.l10n_lu_ecdf.services.annual_tva')
    periods = [{'type':form,'year':2024,'period':n,'source_sha256':'a'*64,
                'fields':{'103':'1.23','104':'0.23','105':'1.00'}} for n in range(1,count+1)]
    args = dict(**transport,year=2024,fields={},regime=regime,choices={'999':1},periodic=periods)
    _, snapshot = annual.build_annual_tva_xml(**args)
    assert Decimal(snapshot['reconciliation']['105']['difference']) == -count
    with pytest.raises(ValueError, match='Missing periodic'):
        annual.build_annual_tva_xml(**{**args,'periodic':periods[:-1]})
    with pytest.raises(ValueError, match='distinct'):
        annual.build_annual_tva_xml(**{**args,'periodic':periods+[periods[0]]})


def test_restored_annual_supplementary_annex_and_exceptions(services, transport):
    annual = importlib.import_module('odoo.addons.l10n_lu_ecdf.services.annual_tva')
    args = dict(**transport,year=2024,fields={},regime='annual_only',choices={'999':1},
                expense_rows=[{'411':'Synthetic expense','412':'30','413':'5.09'}])
    xml, snapshot = annual.build_annual_tva_xml(**args)
    assert '<Table>' in xml and snapshot['expense_rows'][0]['413'] == '5.09'
    for fields, message in [({'9999':1},'Unknown'),({'233':2},'full calendar')]:
        with pytest.raises(ValueError, match=message):
            annual.build_annual_tva_xml(**{**args,'fields':fields})


def test_restored_annual_mapper_transfers_amounts_without_tax_calculation(services):
    mapper = importlib.import_module('odoo.addons.l10n_lu_ecdf.services.annual_ledger')
    entries = [{'id':1,'balance':'-16.99','account_id':10,'account_type':'liability_current',
                'tax_tag_invert':True,'tags':[{'field':'702','sign':1}]}]
    values, issues, trace = mapper.derive_annual_fields(2024,entries,{})
    assert values == {'702':'16.99'} and not issues
    assert trace[0]['line_id'] == 1
    entries[0].update(account_type='income',tags=[])
    values, issues, _ = mapper.derive_annual_fields(2024,entries,{'accounts':{'10':{
        'fields':['004'],'sign':-1,'reason':'Synthetic income mapping'}}},cash_basis=True)
    assert values == {} and issues[0]['kind'] == 'cash_account_classification'

@pytest.mark.parametrize('configured,expected', [(None, 'ZILFMC'), (False, 'ZILFMC'),
                                                   ('', 'ZILFMC'), ('  ', 'ZILFMC'),
                                                   (' CUSTOM1 ', 'CUSTOM1')])
@pytest.mark.parametrize('prefix', [None, 'ABCDEF'])
def test_operator_interface_default_across_exporters(services, transport, configured, expected, prefix):
    ecdf = importlib.import_module('odoo.addons.l10n_lu_ecdf_base.services.ecdf')
    annual = importlib.import_module('odoo.addons.l10n_lu_ecdf.services.annual_tva')
    transport = dict(transport, interface=ecdf.resolve_ecdf_interface(configured),
                     file_reference=ecdf.next_file_reference(ecdf.resolve_ecdf_file_prefix(prefix),
                                                            __import__('datetime').datetime(2026, 9, 15, 12, 0)))
    q, accounts, _ = services
    outputs = [
        q.build_tva_xml(**transport, year=2024, period=1, fields={})[0],
        q.build_monthly_tva_xml(**transport, year=2024, period=2, fields={})[0],
        annual.build_annual_tva_xml(**transport, year=2024, fields={},
                                   regime='annual_only', choices={'999': 1}, as_of='2027-01-01')[0],
        accounts.build_annual_accounts_xml(snapshot=accounts.annual_snapshot(**account_args()), **transport),
    ]
    for xml in outputs:
        root = ET.fromstring(xml)
        assert root.find('.//{*}Interface').text == expected
        provenance = ecdf.transport_provenance(xml)
        assert provenance['test_only'] is (prefix is None)
        assert provenance['submission_ready'] is False
        assert provenance['ctie_assignment_verified'] is False
        assert provenance['ctie_activation_verified'] is False
        assert root.find('.//{*}FileReference').text == transport['file_reference']
        assert root.find('.//{*}Agent/{*}MatrNbr').text == transport['agent']['MatrNbr']


def test_reference_stream_rollover_and_clock_regression(services):
    from datetime import datetime
    ecdf = importlib.import_module('odoo.addons.l10n_lu_ecdf_base.services.ecdf')
    instant = datetime(2026, 9, 15, 12, 0, 0)
    previous = None
    references = []
    for _ in range(205):
        previous = ecdf.next_file_reference('000000', instant, previous)
        references.append(previous)
    assert len(set(references)) == 205
    assert references[98] == '000000X20260915T12000099'
    assert references[99] == '000000X20260915T12000101'
    assert ecdf.next_file_reference('000000', datetime(2020, 1, 1), previous) > previous

@pytest.mark.parametrize('deposited,selected', [(True, '998'), (False, '999')])
def test_2025_rcs_deposit_choice_means_completed_deposit(services, transport, deposited, selected):
    annual = importlib.import_module('odoo.addons.l10n_lu_ecdf.services.annual_tva')
    choices = annual.rcs_deposit_choice(deposited)
    xml, snapshot = annual.build_annual_tva_xml(**transport, year=2025, fields={},
        regime='annual_only', choices=choices, as_of='2026-09-15')
    root = ET.fromstring(xml)
    assert root.find('.//{*}Choice[@id="%s"]' % selected).text == '1'
    assert choices['998'] + choices['999'] == 1


@pytest.mark.parametrize('unknown', [None, 'unknown', 'no', 0, 1])
def test_rcs_status_never_defaults_unknown_to_no(services, transport, unknown):
    annual = importlib.import_module('odoo.addons.l10n_lu_ecdf.services.annual_tva')
    with pytest.raises(ValueError, match='unknown is not no'):
        annual.rcs_deposit_choice(unknown)
    with pytest.raises(ValueError, match='already been deposited'):
        annual.build_annual_tva_xml(**transport, year=2025, fields={}, regime='annual_only',
                                  as_of='2026-09-15')


def test_pinned_2025_fieldlist_supports_actual_rcs_deposit_semantics():
    text = (ADDONS / 'l10n_lu_ecdf_base/resources/forms/TVA_DECA-2025.fieldlist').read_text()
    assert 'Dépôt effectué au Registre de Commerce et des Sociétés (RCS)' in text
    assert 'oui;998;non;999' in text


@pytest.mark.parametrize('year', range(2023, 2027))
def test_pcn_presentation_names_the_official_statement_lines(services, year):
    _, annual, _ = services
    lines = annual.pcn_presentations(year, {'4011', '4015', '485', '6132', '70'})
    debtors = {(l['form'], l['field']) for l in lines['4011']}
    assert ('CA_BILANABR', '203') in debtors
    assert ('CA_BILANABR', '453') in {(l['form'], l['field']) for l in lines['4015']}
    assert ('CA_BILANABR', '203') not in {(l['form'], l['field']) for l in lines['4015']}
    assert lines['485'] and all(l['label'] for l in lines['485'])
    assert {l['form'] for l in lines['6132']} == {'CA_COMPPABR'}
    assert lines['70'] == [] or {l['form'] for l in lines['70']} == {'CA_COMPPABR'}
    assert 'Debtors' in lines['4011'][0]['label'] and 'Creditors' in lines['4015'][0]['label']
    assert 'Deferred income' in lines['485'][0]['label'] and 'TOTAL' not in lines['485'][0]['label']


@pytest.mark.parametrize('year', range(2023, 2027))
def test_pcn_tree_is_the_official_hierarchy_with_posting_roles(services, year):
    _, annual, _ = services
    tree = annual.pcn_tree(year)
    assert sorted(c for c, n in tree.items() if n['parent'] is None) == list('1234567')
    for code, node in tree.items():
        assert node['label']['EN'] and node['label']['FR']
        if node['parent']:
            assert code.startswith(node['parent']) and code in tree[node['parent']]['children']
            assert node['level'] > tree[node['parent']]['level']
        # Leaves are the only valid classification targets, except the excluded 106*/142.
        assert node['postable'] == (not node['children'] and not code.startswith('106') and code != '142')
    assert tree['613']['children'] == ['6131', '6132', '6133', '6134', '6135', '6138']
    assert tree['6132']['label'] == {'EN': 'IT services', 'FR': 'Services informatiques'}
    assert not tree['613']['postable'] and not tree['6134']['postable'] and tree['61341']['postable']
    # Each leaf the annual exporter accepts is a postable tree leaf, and vice versa.
    nodes = {code: {} for code in tree}
    assert {c for c in tree if annual._pcn_leaf(nodes, c)[1] is None} == {c for c, n in tree.items() if n['postable']}
    heading = annual.pcn_presentations(year, {'61'})['61']
    assert heading and {line['form'] for line in heading} == {'CA_COMPPABR'}



@pytest.mark.parametrize('year', range(2023, 2027))
def test_annual_vat_field_labels_carry_their_official_outline(services, year):
    *_, profiles = services
    labels = profiles.field_labels('TVA_DECA', year, ['004', '188', '115', '332', '155'])
    assert labels['332'] == 'A. Total frais généraux > 30. Frais de bureau'
    assert labels['188'] == 'A. Total frais généraux > 34. b) Dépenses pour autres travaux exécutés par des tiers'
    assert labels['115'].endswith('34. a) Dépenses pour travaux exécutés par des tiers en sous-traitance')
    assert labels['004'].startswith("A. Chiffre d'affaires global > ") and 'Total des Ventes' in labels['004']
    assert labels['004'].endswith('b) Prestations de services')
    assert labels['155'].endswith('dont destinées à la revente en état')
    every = profiles.field_labels('TVA_DECA', year, list(profiles.load_profile('TVA_DECA', year)['fields']))
    assert len(every) >= len(profiles.load_profile('TVA_DECA', year)['fields']) - 5
    assert profiles.field_labels('TVA_DECA', year, []) == {}
