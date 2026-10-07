"""Compile operator-selected native inputs into ordinary atomic workbench batches.

No RPC, classifications, accounting defaults, calculations or retry loops. The
invoice child checks reuse JEV's exact source/native line identity invariant;
the recipe remains usable for any native model and supported lifecycle action.
"""
from copy import deepcopy
import json
import re

from .accounting_workbench import validate_operations, transport_contract


def _name(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_.]*', value):
        raise ValueError('Select an actual public native model/method/field')
    return value


def _echo(values):
    result = {}
    for name, value in values.items():
        _name(name)
        if value is None or isinstance(value, (str, int, float, bool, dict)):
            result[name] = value
        elif (isinstance(value, list) and len(value) == 1 and isinstance(value[0], list)
              and len(value[0]) == 3 and value[0][:2] == [6, 0]
              and isinstance(value[0][2], list) and all(type(i) is int and i > 0 for i in value[0][2])):
            # Preserve explicit native relation order; do not invent memberships.
            result[name] = value[0][2]
        elif isinstance(value,list) and not any(isinstance(v,list) and len(v)==3 and type(v[0]) is int and v[0] in range(7) for v in value):
            result[name]=deepcopy(value)
    return result


def compile_records(plan):
    """Factor repeated envelopes/readback code, leaving native inputs with Sol.

    Sol must inspect existing business/source identities before choosing create.
    Creation is explicit through ids=null; existing IDs always mean write.
    Supplied children describe native one-to-many create inputs and per-line
    expectations, never inferred accounting lines or aggregate values.
    """
    if not isinstance(plan, dict) or set(plan) != {'records'} or not isinstance(plan['records'], list) or not 1 <= len(plan['records']) <= 100:
        raise ValueError('Supply records: 1..100 explicit source-bound native record recipes')
    operations = []
    for recipe in plan['records']:
        required = {'key', 'sources', 'model', 'ids', 'values', 'actions', 'expected'}
        if not isinstance(recipe, dict) or not required <= set(recipe) or set(recipe) - required - {'fields', 'children', 'related', 'source_review'}:
            raise ValueError('Record recipe needs key,sources,model,ids,values,actions,expected; optional fields,children')
        model = _name(recipe['model'])
        values, expected = deepcopy(recipe['values']), recipe['expected']
        if not isinstance(values, dict) or not isinstance(expected, dict):
            raise ValueError('Supply native input values and explicit final source/output expectations')
        create = recipe['ids'] is None
        deadline_readback = []
        if model == 'account.move' and (values.get('move_type') in {'in_invoice', 'out_invoice', 'in_refund', 'out_refund'}
                or {'invoice_date_due', 'invoice_payment_term_id'} & set(values)):
            due, term = values.get('invoice_date_due'), values.get('invoice_payment_term_id')
            if due and term:
                raise ValueError('Select an evidenced deadline or payment term, not both')
            if any(name.startswith('lu_source_') or name == 'lu_due_date_sources_json' for name in values):
                raise ValueError('Deadline provenance is helper-owned; select the native source date or payment term')
            if due:
                # A source deadline takes precedence over inherited partner terms.
                values['invoice_payment_term_id'] = False
            if due or term:
                values.update(lu_source_due_date=due or False,
                              lu_source_payment_term_id=term or False,
                              lu_due_date_sources_json=json.dumps(recipe['sources'], sort_keys=True))
            elif create or {'invoice_date_due', 'invoice_payment_term_id'} & set(values):
                values.update(lu_source_due_date=False, lu_source_payment_term_id=False,
                              lu_due_date_sources_json='[]')
            expected = {**expected, 'lu_due_date_basis': 'date' if due else 'payment_term' if term else 'unknown'}
            if not due and not term:
                expected['lu_verified_due_date'] = False
            deadline_readback = ['invoice_date_due', 'invoice_payment_term_id', 'lu_verified_due_date']
        ids = [{'$ref': 'record'}] if create else recipe['ids']
        if not create and (not isinstance(ids, list) or not ids or any(type(i) is not int or i <= 0 for i in ids) or len(ids) != len(set(ids))):
            raise ValueError('Use ids=null for creation or distinct actual native IDs for write')
        steps, related_checks = [], []
        related = recipe.get('related', {})
        if not isinstance(related, dict):
            raise ValueError('Related creates are explicit selected relation fields and native inputs')
        for field, relation in related.items():
            _name(field)
            if field in values or not isinstance(relation, dict) or set(relation) != {'model', 'values', 'expected'}:
                raise ValueError('Related creation needs model,values,expected; cannot override selected inputs')
            if not isinstance(relation['values'],dict) or not isinstance(relation['expected'],dict):
                raise ValueError('Related native values and expected readback must be objects')
            name='related_'+field
            steps.append({'id':name,'model':_name(relation['model']),'method':'create',
                          'args':[deepcopy(relation['values'])],'kwargs':{}})
            wanted={**_echo(relation['values']),**deepcopy(relation['expected'])}
            if set(relation['values'])-set(wanted):
                raise ValueError('Every related source input needs exact native readback; use generic apply for unsupported relation commands')
            related_checks.append({'model':relation['model'],'ids':[{'$ref':name}],
                                   'fields':list(wanted),'expected':wanted})
            values[field]={'$ref':name}
        steps.append({'id': 'record', 'model': model, 'method': 'create' if create else 'write',
                  'args': [deepcopy(values)] if create else [ids, deepcopy(values)], 'kwargs': {}})
        if not isinstance(recipe['actions'], list):
            raise ValueError('Actions are explicit public native method names, without guessed variants')
        for index, action in enumerate(recipe['actions']):
            method = _name(action)
            steps.append({'id': 'action'+str(index), 'model': model, 'method': method, 'args': [ids], 'kwargs': {}})
        final = {**_echo(values), **deepcopy(expected)}
        if not isinstance(recipe.get('fields',[]),list):
            raise ValueError('Readback fields must be an explicit array of native field names')
        fields = list(dict.fromkeys([*final, *recipe.get('fields', []), *deadline_readback]))
        for name in fields:
            _name(name)
        if not fields:
            raise ValueError('Readback needs actual selected fields/expected source inputs')
        checks = [{'model': model, 'ids': ids, 'fields': fields, 'expected': final}]
        contract = transport_contract()
        if model in contract.RECORD_FORMS:
            checks[0]['fields'] = list(dict.fromkeys([*fields, *contract.record_form_fields(model)]))
            checks[0]['source_review'] = {'mode': 'create' if create else 'update', 'groups': recipe.get('source_review', {})}
        elif recipe.get('source_review'):
            raise ValueError('Source review groups require an installed record form')
        children = recipe.get('children', {})
        if not isinstance(children, dict) or children and not create:
            raise ValueError('Child-input recipe describes explicit native creation only; use generic apply for existing line corrections')
        if set(values)-set(final)-set(children):
            raise ValueError('Every source input needs an explicit child/expected readback; generic apply supports other relation shapes')
        if children:
            for field in children:
                _name(field)
            steps.append({'id': 'children', 'model': model, 'method': 'read', 'args': [ids, list(children)], 'kwargs': {}})
        for field, child in children.items():
            if not isinstance(child, dict) or set(child) != {'model', 'expected', 'fields'}:
                raise ValueError('Child contract needs actual model, per-line expected array and fields')
            _name(child['model'])
            if not isinstance(child['fields'],list):
                raise ValueError('Child readback fields must be an explicit array')
            commands = values.get(field)
            if (not isinstance(commands, list) or not commands or not isinstance(child['expected'], list)
                    or len(commands) != len(child['expected'])
                    or any(not isinstance(c, list) or len(c) != 3 or c[:2] != [0, 0] or not isinstance(c[2], dict) for c in commands)):
                raise ValueError('Every explicitly created source line needs exactly one expected readback; no aggregation')
            for index, (command, wanted) in enumerate(zip(commands, child['expected'])):
                if not isinstance(wanted, dict):
                    raise ValueError('Child expectations are explicit selected native fields')
                inputs = {**_echo(command[2]), **deepcopy(wanted)}
                child_fields = list(dict.fromkeys([*inputs, *child['fields']]))
                for name in child_fields:
                    _name(name)
                checks.append({'model': child['model'],
                    'ids': [{'$ref': 'children', 'path': [0, field, index]}],
                    'fields': child_fields, 'expected': inputs})
            # Exact cardinality is checked inside Odoo, not just in a client
            # comparator after commit: additional native lines block atomically.
            checks[0]['fields'].append(field)
            checks[0]['expected'][field] = [{'$ref': 'children', 'path': [0, field, index]} for index in range(len(commands))]
        for check in related_checks:
            if check['model'] in contract.RECORD_FORMS:
                check['fields'] = list(dict.fromkeys([*check['fields'], *contract.record_form_fields(check['model'])]))
                check['source_review'] = {'mode': 'create', 'groups': {}}
        checks.extend(related_checks)
        operations.append({'key': recipe['key'], 'sources': deepcopy(recipe['sources']), 'steps': steps, 'verify': checks})
    validate_operations(operations)
    return operations
