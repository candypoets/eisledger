"""Native metadata forms and literal write conversion. No source inference."""
from copy import deepcopy
from .accounting_workbench import transport_contract
from .odoo_query_inputs import metadata_filters

ATTRIBUTES = ['type', 'string', 'required', 'readonly', 'relation', 'selection']


def resolve_literals(plan, client):
    """Resolve only explicit CLI literal markers, once per selected model."""
    result = deepcopy(plan)
    targets = []
    for record in result.get('records', []):
        targets.extend((record['model'], record[key], key == 'expected') for key in ('values', 'expected'))
        for field, child in record.get('children', {}).items():
            targets.extend((child['model'], command[2], False) for command in record['values'][field])
            targets.extend((child['model'], expected, True) for expected in child['expected'])
    selected = {}
    for model, values, _ in targets:
        for field, value in values.items():
            if isinstance(value, dict) and set(value) in ({'$literal'}, {'$clear'}):
                selected.setdefault(model, set()).add(field)
    metadata = {model: client.execute_kw(model, 'fields_get', [sorted(fields)], {'attributes': ATTRIBUTES})
                for model, fields in selected.items()}
    for model, values, expectation in targets:
        for field, value in list(values.items()):
            if not isinstance(value, dict) or set(value) not in ({'$literal'}, {'$clear'}):
                continue
            info = metadata[model].get(field)
            if not info:
                raise ValueError('Unknown native input field: ' + model + '.' + field)
            kind = info.get('type')
            if '$clear' in value:
                literal = [] if kind in {'many2many', 'one2many'} else metadata_filters([(field, '=', None)], metadata[model])[0][2]
            elif kind in {'many2many', 'one2many'}:
                literal = metadata_filters([(field, 'in', value['$literal'].split(','))], metadata[model])[0][2]
                if len(literal) != len(set(literal)) or len(literal) > 100:
                    raise ValueError('Relation input needs at most 100 distinct native IDs')
            else:
                literal = metadata_filters([(field, '=', [value['$literal']])], metadata[model])[0][2]
            if kind == 'one2many' and not expectation:
                raise ValueError('Use explicit child or native relation commands for one-to-many writes')
            values[field] = [[6, 0, literal]] if kind == 'many2many' and not expectation else literal
    return result


def has_literals(plan):
    if isinstance(plan, dict):
        return set(plan) in ({'$literal'}, {'$clear'}) or any(has_literals(v) for v in plan.values())
    return isinstance(plan, list) and any(has_literals(v) for v in plan)


def record_form(client, model, ids=None, fields=None):
    contract = transport_contract()
    groups = contract.RECORD_FORMS.get(model, {})
    selected = fields or contract.record_form_fields(model)
    if not selected or len(selected) > 100 or len(set(selected)) != len(selected):
        raise ValueError('Select 1..100 distinct fields; unprofiled models require --fields')
    if ids and (len(ids) > 20 or len(ids) != len(set(ids)) or any(type(i) is not int or i <= 0 for i in ids)):
        raise ValueError('Select at most 20 distinct positive native IDs')
    metadata = client.execute_kw(model, 'fields_get', [selected], {'attributes': ATTRIBUTES})
    available = [field for field in selected if field in metadata]
    if not available:
        raise ValueError('Selected fields unavailable on native model')
    observed = (client.execute_kw(model, 'read', [ids, available], {}) if ids
                else client.execute_kw(model, 'default_get', [available], {}))
    if ids and {row.get('id') for row in observed} != set(ids):
        raise ValueError('Native form read omitted selected IDs')
    return {'model': model, 'groups': groups, 'fields': metadata,
            'missing_fields': [field for field in selected if field not in metadata],
            'records' if ids else 'native_defaults': observed,
            'input': '--set FIELD LITERAL; --expect FIELD LITERAL; --clear FIELD. Types come from Odoo. Relations use native IDs; many2many uses comma-separated IDs.',
            'review': '--review GROUP supported|partial|unknown|conflicting|not_applicable "SOURCE REASON". Supply supported values; unknowns stay explicit. On create review all groups; on update review changed groups.',
            'semantics': 'Native defaults/existing values are observations, not source evidence. Source review is an operator declaration verified only for explicitly expected inputs; undiscovered facts remain outside the check.'}
