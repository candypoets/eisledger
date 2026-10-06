"""Source/native identity and failure boundaries for reusable operation recipes."""
import copy
import pytest
from eisledger.accounting_workbench import transport_contract
from eisledger.workbench_recipes import compile_records


def invoice():
    return {'key':'source:credit-v1','sources':[{'reference':'inbox/credit.pdf','sha256':'a'*64}],
        'model':'account.move','ids':None,'values':{'move_type':'out_refund','ref':{'$source':'exact-credit-ref'},
            'partner_id':17,'currency_id':126,'invoice_date':'2025-02-10',
            'invoice_line_ids':[[0,0,{'name':'First printed line','quantity':2,'price_unit':15,'account_id':23,'tax_ids':[[6,0,[5]]]}],
                                [0,0,{'name':'Second printed line','quantity':1,'price_unit':8,'account_id':24,'tax_ids':[[6,0,[6]]]}]]},
        'actions':['action_post'],'expected':{'state':'posted'},
        'children':{'invoice_line_ids':{'model':'account.move.line','fields':['price_total'],'expected':[{},{}]}}}


def test_multiline_refund_preserves_every_source_input_and_native_readback():
    value=invoice();before=copy.deepcopy(value)
    operation,=compile_records({'records':[value]})
    assert value==before
    inputs=operation['steps'][0]['args'][0]
    assert all(inputs[key]==item for key,item in value['values'].items())
    assert checks_unknown_deadline(operation)
    assert operation['steps'][1]['method']=='action_post'
    checks=operation['verify']
    assert checks[0]['expected']['ref']=={'$source':'exact-credit-ref'}
    assert checks[0]['expected']['state']=='posted'
    assert len(checks[0]['expected']['invoice_line_ids'])==2
    assert [c['expected']['quantity'] for c in checks[1:]]==[2,1]
    assert [c['expected']['tax_ids'] for c in checks[1:]]==[[5],[6]]
    assert 'amount_total' not in checks[0]['expected']  # No invented/derived total.


def checks_unknown_deadline(operation):
    expected=operation['verify'][0]['expected']
    return expected['lu_due_date_basis']=='unknown' and expected['lu_verified_due_date'] is False


def test_generic_invoice_term_correction_binds_actual_evidence_without_date_arithmetic():
    source=invoice()['sources']
    recipe={'key':'correct-term','sources':source,'model':'account.move','ids':[42],
            'values':{'invoice_payment_term_id':4},'actions':[],'expected':{}}
    operation,=compile_records({'records':[recipe]})
    inputs=operation['steps'][0]['args'][1]
    assert inputs['lu_source_payment_term_id']==4
    assert inputs['lu_source_due_date'] is False
    import json
    assert json.loads(inputs['lu_due_date_sources_json'])==source
    assert operation['verify'][0]['expected']['lu_due_date_basis']=='payment_term'
    assert 'invoice_date_due' not in inputs
    assert 'lu_verified_due_date' in operation['verify'][0]['fields']


def test_explicit_related_create_is_verified_in_same_native_transaction():
    value=invoice();del value['values']['partner_id']
    value['related']={'partner_id':{'model':'res.partner','values':{'name':'Explicit source party'},'expected':{}}}
    op,=compile_records({'records':[value]})
    assert op['steps'][0]['model']=='res.partner'
    assert op['steps'][1]['args'][0]['partner_id']=={'$ref':'related_partner_id'}
    assert op['verify'][0]['expected']['partner_id']=={'$ref':'related_partner_id'}
    assert op['verify'][-1]['expected']=={'name':'Explicit source party'}


def test_generic_report_configuration_and_payroll_use_same_contract_without_calculation():
    report={'key':'source:annual-inputs','sources':invoice()['sources'],'model':'lu.annual.accounts','ids':[9,10],
            'values':{'average_staff':0,'average_staff_confirmed':True},'actions':[],'expected':{}}
    payroll={'key':'source:payroll-inputs','sources':invoice()['sources'],'model':'hr.payslip','ids':[21],
             'values':{'name':'Explicit payroll source period'},'actions':['compute_sheet'],'expected':{},'fields':['state']}
    ops=compile_records({'records':[report,payroll]})
    assert ops[0]['steps'][0]['args'][0]==[9,10]
    assert ops[0]['verify'][0]['expected']==report['values']
    assert ops[1]['steps'][1]['method']=='compute_sheet'
    assert not any('amount' in key for op in ops for key in op['verify'][0]['expected'])


@pytest.mark.parametrize('change', ['missing_line','aggregate','existing_children','duplicate_key','private_action'])
def test_invalid_or_unproven_recipe_is_rejected_locally_without_repair_variants(change):
    value=invoice();plan={'records':[value]}
    if change=='missing_line':value['children']['invoice_line_ids']['expected'].pop()
    if change=='aggregate':value['values']['invoice_line_ids'][0]=[6,0,[12]]
    if change=='existing_children':value['ids']=[1]
    if change=='duplicate_key':plan['records'].append(copy.deepcopy(value))
    if change=='private_action':value['actions']=['_compute_totals']
    with pytest.raises(ValueError):compile_records(plan)


def test_exact_cardinality_check_blocks_extra_native_lines_atomically():
    op,=compile_records({'records':[invoice()]})
    results={'record':31,'children':[{'id':31,'invoice_line_ids':[7,8,9]}]}
    checks=transport_contract().resolve(op['verify'],results)
    assert checks[0]['expected']['invoice_line_ids']==[7,8]
    assert checks[0]['expected']['invoice_line_ids']!=results['children'][0]['invoice_line_ids']


def test_native_json_inputs_are_read_back_and_unverified_relation_commands_fail_locally():
    recipe={'key':'source:generic-json','sources':invoice()['sources'],'model':'eisledger.lu.payroll.case','ids':[12],
            'values':{'source_payload':{'employee':17,'period':'2026-08','unresolved':['exact missing fact']}},
            'actions':[],'expected':{}}
    op,=compile_records({'records':[recipe]})
    assert op['verify'][0]['expected']['source_payload']==recipe['values']['source_payload']
    value=invoice();del value['children']
    with pytest.raises(ValueError,match='Every source input'):
        compile_records({'records':[value]})
