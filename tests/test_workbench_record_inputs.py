"""Native literal handling and source completeness, without live Odoo."""
from copy import deepcopy
import json
from types import SimpleNamespace
import pytest
from eisledger.accounting_workbench import transport_contract
from eisledger.workbench_commands import compile_commands, run_commands, WorkCommandError
from eisledger.workbench_recipes import compile_records
from eisledger.workbench_record_inputs import resolve_literals, record_form
from eisledger.workbench_source_coverage import unresolved_coverage
from test_workbench_commands import SOURCE, setup_job, Client
from test_workbench_decisions import fixture, COMMANDS
from eisledger.workbench_decisions import prepare, compose

META = {'name': {'type':'char'}, 'zip': {'type':'char'}, 'country_id': {'type':'many2one'},
        'company_type': {'type':'selection','selection':[['person','Person'],['company','Company']]},
        'is_company': {'type':'boolean'}, 'vat':{'type':'char'}, 'street':{'type':'char'},
        'city':{'type':'char'}, 'category_id':{'type':'many2many'}, 'credit_limit':{'type':'float'}}


class MetadataClient(Client):
    def execute_kw(self, model, method, args, kwargs):
        if method == 'fields_get':
            self.calls.append((model, method, args, kwargs))
            return {k:v for k,v in META.items() if k in args[0]}
        return super().execute_kw(model, method, args, kwargs)


def test_batch_literals_preserve_text_false_and_relations_once_per_model(tmp_path):
    job, _ = setup_job(tmp_path); client=MetadataClient()
    text='''record p --source 7 --model res.partner --create --set name 'Source Co' --set company_type company --set zip 00123 --set country_id 17 --set category_id 2,3 --review identity supported 'Printed corporation'
record q --source 7 --model res.partner --ids 9 --set is_company false --expect name 'Source Person' --clear vat
'''
    result=run_commands(text.encode(),job,tmp_path,'internal/work',lambda:client,lambda v:v)
    assert [call[1] for call in client.calls]==['fields_get','apply']
    operations=client.calls[-1][2][0]
    values=operations[0]['steps'][0]['args'][0]
    assert values['zip']=='00123' and values['country_id']==17 and values['category_id']==[[6,0,[2,3]]]
    assert operations[0]['verify'][0]['expected']['category_id']==[2,3]
    assert operations[1]['steps'][0]['args'][1]['is_company'] is False
    assert operations[1]['steps'][0]['args'][1]['vat'] is False
    assert operations[0]['verify'][0]['source_review']['groups']['identity']['state']=='supported'
    assert result['receipt_summaries'][0]['state']=='verified'


@pytest.mark.parametrize('field,value',[('country_id','no'),('company_type','made-up'),('is_company','yes'),
    ('credit_limit','1+2'),('credit_limit','17.0000000000000001'),('missing','1')])
def test_invalid_literals_read_metadata_but_never_mutate(tmp_path,field,value):
    job,_=setup_job(tmp_path);client=MetadataClient()
    with pytest.raises(WorkCommandError) as error:
        run_commands(f'record p --source 7 --model res.partner --create --set {field} {value}'.encode(),
                     job,tmp_path,'internal/work',lambda:client,lambda v:v)
    assert [c[1] for c in client.calls]==['fields_get']
    assert error.value.ledger_dispatch=='metadata_only'
    assert json.loads((tmp_path/'internal/work/failure.json').read_text())['ledger_dispatch']=='metadata_only'


def test_later_invalid_source_is_rejected_before_metadata(tmp_path):
    job,_=setup_job(tmp_path)
    with pytest.raises(WorkCommandError):
        run_commands(b'record p --source 7 --model res.partner --create --set name First\nrecord q --source 88 --model res.partner --create --set name Later',
                     job,tmp_path,'internal/work',lambda:pytest.fail('No metadata or mutation'),lambda v:v)


def test_form_reports_actual_defaults_without_certifying_sources():
    calls=[]
    def execute(model,method,args,kwargs):
        calls.append(method)
        return META if method=='fields_get' else {'company_type':'person','country_id':False}
    form=record_form(SimpleNamespace(execute_kw=execute),'res.partner')
    assert calls==['fields_get','default_get']
    assert form['native_defaults']['company_type']=='person'
    assert 'not source evidence' in form['semantics']
    assert set(form['groups'])=={'identity','address','tax_identity'}
    assert 'street2' in form['missing_fields']


def coverage(values,groups,mode='create'):
    check={'model':'res.partner','source_review':{'mode':mode,'groups':{k:{'state':v,'reason':'Source fact or precise uncertainty'} for k,v in groups.items()}}}
    defaults={'id':7,'company_type':'person','is_company':False,'country_id':[17,'Country']}
    return transport_contract().source_coverage(check,[{**defaults,**values}],values)[0]


def test_defaults_do_not_cover_omitted_source_groups_and_person_false_is_explicit():
    row=coverage({'name':'Printed company'}, {})
    assert all(r['state']=='needs_review' for r in row['groups'].values())
    assert 'company_type' in row['groups']['identity']['observed_without_source_check']
    row=coverage({'name':'Person','is_company':False},{'identity':'supported'})
    assert row['groups']['identity']['state']=='accounted'


@pytest.mark.parametrize('state',['partial','unknown','conflicting'])
def test_partial_information_preserves_supplied_values_without_claiming_completeness(state):
    row=coverage({'street':'Printed street'},{'address':state})
    assert row['groups']['address']['state']=='needs_review'
    assert row['groups']['address']['verified_fields']==['street']


def test_supported_address_needs_country_city_and_street_but_does_not_invent_postcode():
    row=coverage({'street':'10 Source Street','city':'Dublin','country_id':17},{'address':'supported'})
    assert row['groups']['address']['state']=='accounted'
    assert 'zip' in row['groups']['address']['unobserved_fields']
    row=coverage({'street':'10 Source Street','city':'Dublin'},{'address':'supported'})
    assert row['groups']['address']['missing_supported_inputs']==[['country_id']]
    assert row['groups']['address']['state']=='needs_review'


def observation(seq,values,groups,mode='create',state='verified'):
    return ({'key':'p'+str(seq),'state':state,'operation_id':seq,'source_coverage':[coverage(values,groups,mode)]}, {'path':'internal/r'+str(seq)+'.json','sha256':'a'*64})


def test_correction_order_is_native_not_receipt_registration_and_groups_are_independent():
    original=observation(10,{'name':'Source'}, {})
    fixed=observation(11,{'street':'Source street','city':'Source city','country_id':17},{'address':'supported'},'update')
    for rows in ([original,fixed],[fixed,original]):
        issues=unresolved_coverage(rows)
        assert {r['group'] for r in issues}=={'identity','tax_identity'}
    blocked=observation(12,{'name':'Source','company_type':'company'},{'identity':'supported'},'update','blocked')
    assert {r['group'] for r in unresolved_coverage([fixed,original,blocked])}=={'identity','tax_identity'}
    # No native sequence: do not silently certify a historical correction.
    fixed[0].pop('operation_id')
    assert 'address' in {r['group'] for r in unresolved_coverage([original,fixed])}


def test_source_issue_requires_owned_completion_outcome_without_downgrading_native_write(tmp_path):
    job,root,_=fixture(tmp_path)
    path=root/'internal/receipts.json';data=json.loads(path.read_text())
    receipt=data['receipts'][0]
    receipt['operation_id']=4
    receipt['source_coverage']=[coverage({'street':'Some street'},{'address':'partial'},'update')]
    path.write_text(json.dumps(data))
    bundle=prepare(job,root,'internal/settlement.json',['internal/receipts.json'],'internal/coverage')
    outcome=bundle['outcomes']['O1']
    assert outcome['state']=='verified' and outcome['kind']=='source_completeness' and outcome['group']=='address'
    with pytest.raises(WorkCommandError,match='outcomes'):
        compose(job,root,bundle['bundle']['path'],COMMANDS.encode(),'internal/missing-coverage')
    result=compose(job,root,bundle['bundle']['path'],(COMMANDS+'outcome O1 --exception fees\n').encode(),'internal/owned-coverage')
    audit=json.loads((root/result['audit']['path']).read_text())
    assert audit['exceptions'][-1]['native_outcome']['review']['source_state']=='partial'
    assert audit['exceptions'][-1]['native_outcome']['receipt']['state']=='verified'


def test_actual_native_apply_keeps_supported_write_and_emits_ordered_coverage():
    import ast
    from contextlib import nullcontext
    from pathlib import Path
    contract=transport_contract()
    tree=ast.parse((Path(__file__).parents[1]/'odoo_addons/l10n_lu_ecdf_base/models/accounting_workbench.py').read_text())
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='AccountingWorkbench')
    methods=[n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name in {'apply','status'}]
    for node in methods: node.decorator_list=[]
    module=ast.Module(body=[ast.ClassDef(name='Workbench',bases=[],keywords=[],body=methods,decorator_list=[])],type_ignores=[])
    namespace={name:getattr(contract,name) for name in ('canonical','digest','resolve','validate_operations','source_coverage')}
    namespace.update(json=json,UserError=ValueError,ValidationError=ValueError,
        models=SimpleNamespace(BaseModel=type('BaseModel',(),{})),
        call_kw=lambda target,method,args,kwargs:getattr(target,method)(*args,**kwargs))
    exec(compile(ast.fix_missing_locations(module),'<actual native workbench>','exec'),namespace)
    class Operations:
        def __init__(self): self.rows=[]
        def search(self,domain,limit=None,order=None):
            rows=self.rows
            for field,op,value in domain:
                if field=='key' and op=='=': rows=[r for r in rows if r.key==value]
                elif field=='key' and op=='in': rows=[r for r in rows if r.key in value]
                elif field=='id': rows=[r for r in rows if r.id>value]
            return (rows[0] if rows else None) if limit==1 else rows[:limit]
        def create(self,values):
            row=SimpleNamespace(id=len(self.rows)+1,**values); self.rows.append(row);return row
    class Partner:
        def __init__(self):
            self.data={};self._fields={k:SimpleNamespace(type=v['type']) for k,v in META.items()}
            self.ids=[7]
        def with_company(self,c):return self
        def create(self,values):self.data={'company_type':'person','is_company':False,**values};return 7
        def write(self,ids,values):self.data.update(values);return True
        def browse(self,ids):return self
        def exists(self):return self
        def read(self,fields):return [{'id':7,**{f:self.data.get(f,False) for f in fields}}]
    partner=Partner();ops=Operations()
    class Env(dict):pass
    env=Env({'res.partner':partner,'eisledger.accounting.operation':ops,'eisledger.accounting.draft':Operations()})
    env.cr=SimpleNamespace(savepoint=lambda:nullcontext())
    native=namespace['Workbench']();native.env=env
    native._lock=native._company=lambda:SimpleNamespace(id=1)
    plan=compile_records(compile_commands('record p --source 7 --model res.partner --create --text name Printed',[SOURCE]))
    receipt=native.apply(plan)['receipts'][0]
    assert receipt['state']=='verified' and receipt['operation_id']==1 and partner.data['name']=='Printed'
    assert receipt['source_coverage'][0]['groups']['identity']['state']=='needs_review'
    reused=native.apply(plan)['receipts'][0]
    assert reused['reused'] and reused['operation_id']==1 and len(ops.rows)==1
    assert native.status(keys=['p'])['operations'][0]['receipt']==receipt
    correction=compile_records(compile_commands('record fix --source 7 --model res.partner --ids 7 --text company_type company --expect-text name Printed --review identity supported "Source corporation"',[SOURCE]))
    fixed=native.apply(correction)['receipts'][0]
    assert fixed['state']=='verified' and fixed['operation_id']==2
    assert fixed['source_coverage'][0]['groups']['identity']['state']=='accounted'
    assert set(fixed['source_coverage'][0]['groups'])=={'identity'}
