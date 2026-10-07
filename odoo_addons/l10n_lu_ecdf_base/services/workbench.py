"""Workbench transport contracts. No accounting decisions or calculations."""
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import hashlib
import json
import math
import re


def operation_schema():
    """Public transport schema. Semantic/source checks remain validate_operations."""
    def obj(properties):
        return {'type': 'object', 'properties': properties,
                'required': list(properties), 'additionalProperties': False}
    def array(items, minimum=1):
        return {'type': 'array', 'items': items, 'minItems': minimum, 'maxItems': 100}
    text = {'type': 'string', 'minLength': 1}
    identifier = {'type': 'string', 'pattern': '^[A-Za-z][A-Za-z0-9_.]*$'}
    source = obj({'reference': text, 'sha256': {'type': 'string', 'pattern': '^[a-f0-9]{64}$'}})
    step = obj({'id': text, 'model': identifier, 'method': identifier,
                'args': {'type': 'array'}, 'kwargs': {'type': 'object'}})
    check = obj({'model': identifier, 'ids': {}, 'fields': array(text), 'expected': {'type': 'object'}})
    check['properties']['source_review'] = {'type': 'object', 'properties': {
        'mode': {'enum': ['create', 'update']}, 'groups': {'type': 'object'}},
        'required': ['mode', 'groups'], 'additionalProperties': False}
    operation = obj({'key': {'type': 'string', 'pattern': '^[A-Za-z0-9_.:-]{1,160}$'},
                     'sources': array(source), 'steps': array(step), 'verify': array(check)})
    return {'$schema': 'https://json-schema.org/draft/2020-12/schema', **obj({'operations': array(operation)})}


def contract():
    return {'schema_version': 1, 'operations': ['inspect', 'apply', 'settle', 'status'],
            'apply_schema': operation_schema(),
            'semantics': ['Distinct operation keys and step IDs.',
                '$ref names only an earlier step; optional path selects returned fields.',
                'Expected readback values must use selected fields.',
                'All retained source hashes are checked before dispatch.',
                'Each source operation is atomic; ambiguous/failed work does not block unrelated sources.',
                'Native readback required. Uncertain mutations require status/readback, never blind retry.',
                'Odoo alone calculates; source amounts are transcription/comparison evidence.']}


def _transport(value):
    if isinstance(value, datetime):
        return value.isoformat(sep=' ')
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bytes):
        return value.decode('ascii')
    raise TypeError('Unsupported native transport value')


def canonical(value):
    return json.dumps(value, default=_transport, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def _finite_number(value):
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def compare_readback(record, field_name, actual, wanted):
    """Compare evidence; delegate monetary precision and comparison to Odoo.

    Native column conversion checks that rounding would not change the supplied
    source value. Decimal is used only for exact representation equality: no
    arithmetic, quantization, rate application or independently rounded amount.
    The caller still owns atomic rollback and retaining this comparison evidence.
    Many2one IDs must already be normalized by that existing caller.
    """
    definition = record._fields[field_name]
    if definition.type == 'html':
        record.ensure_one()
        normalized_actual = definition.convert_to_cache(actual, record, validate=True)
        normalized_wanted = definition.convert_to_cache(wanted, record, validate=True)
        return {'equal': normalized_actual == normalized_wanted,
                'method': 'native_html_field_convert_to_cache', 'field': field_name,
                'actual': actual, 'wanted': wanted,
                'normalized_actual': normalized_actual, 'normalized_wanted': normalized_wanted,
                'reason': None if normalized_actual == normalized_wanted else 'native_html_readback_differs'}
    if definition.type != 'monetary':
        normalized = json.loads(canonical(actual))
        return {'equal': normalized == wanted, 'method': 'exact', 'field': field_name,
                'actual': normalized, 'wanted': wanted}
    record.ensure_one()
    audit = {'equal': False, 'method': 'native_currency_compare_amounts',
             'field': field_name, 'model': record._name, 'record_id': record.id,
             'actual': actual if _finite_number(actual) else repr(actual),
             'wanted': wanted if _finite_number(wanted) else repr(wanted),
             'source_precision_method': 'native_currency_round_then_monetary_convert_to_column'}
    if not _finite_number(actual) or not _finite_number(wanted):
        return {**audit, 'reason': 'monetary_readback_requires_finite_numbers'}
    currency_field = definition.get_currency_field(record)
    audit['currency_field'] = currency_field
    if not currency_field or currency_field not in record._fields:
        return {**audit, 'reason': 'native_monetary_currency_field_missing'}
    currency = record[currency_field]
    if not currency or len(currency) != 1:
        return {**audit, 'reason': 'native_monetary_currency_missing_or_ambiguous'}
    audit.update(currency_id=currency.id, currency_rounding=currency.rounding,
                 currency_decimal_places=currency.decimal_places)
    if (not _finite_number(currency.rounding) or currency.rounding <= 0 or
            type(currency.decimal_places) is not int or currency.decimal_places < 0):
        # Keep invalid native metadata serializable for a durable failed receipt.
        audit['currency_rounding'] = repr(currency.rounding)
        audit['currency_decimal_places'] = repr(currency.decimal_places)
        return {**audit, 'reason': 'native_monetary_currency_precision_invalid'}
    # A currency quantum (e.g. 0.05) need not equal its SQL decimal scale.
    # Ask the native currency to round first, then ask the native field for a
    # canonical column representation so binary float tails cannot reject an
    # otherwise exact source literal. Both transformations remain Odoo-owned.
    native_rounded_source = currency.round(wanted)
    audit['native_rounded_source_value'] = (native_rounded_source if _finite_number(native_rounded_source)
                                           else repr(native_rounded_source))
    if not _finite_number(native_rounded_source):
        return {**audit, 'reason': 'native_monetary_source_rounding_invalid'}
    native_column = definition.convert_to_column(native_rounded_source, record)
    audit['native_source_column_value'] = str(native_column)
    try:
        source_literal, native_literal = Decimal(str(wanted)), Decimal(str(native_column))
        valid_source_precision = (source_literal.is_finite() and native_literal.is_finite()
                                  and source_literal == native_literal)
    except (InvalidOperation, ValueError, TypeError):
        valid_source_precision = False
    audit['source_precision_valid'] = valid_source_precision
    if not valid_source_precision:
        return {**audit, 'reason': 'source_monetary_precision_requires_review'}
    comparison = currency.compare_amounts(actual, wanted)
    if type(comparison) is not int or comparison not in (-1, 0, 1):
        return {**audit, 'reason': 'native_monetary_comparison_invalid'}
    audit.update(equal=comparison == 0, native_comparison=comparison)
    if comparison:
        audit['reason'] = 'native_monetary_readback_differs_from_source'
    return audit


def resolve(value, results):
    if isinstance(value, dict):
        if '$ref' in value:
            if set(value) - {'$ref', 'path'}:
                raise ValueError('Invalid result reference')
            result = results[value['$ref']]
            for part in value.get('path', []):
                result = result[part]
            return result
        return {key: resolve(child, results) for key, child in value.items()}
    if isinstance(value, list):
        return [resolve(child, results) for child in value]
    return value


def validate_report_coverage(coverage, sources):
    """Validate literal scope intent only; native company configuration splits it."""
    if not isinstance(coverage, dict) or set(coverage) != {'kind', 'period_start', 'period_end'}:
        raise ValueError('Report coverage needs exactly kind, period_start and period_end')
    if not isinstance(coverage['kind'], str) or coverage['kind'] not in {'vat', 'year_end', 'annual_vat'}:
        raise ValueError('Report coverage kind must be vat, year_end or annual_vat')
    parsed = []
    for field in ('period_start', 'period_end'):
        value = coverage[field]
        if not isinstance(value, str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value):
            raise ValueError('Report coverage requires exact ISO dates')
        try:
            parsed.append(date.fromisoformat(value))
        except ValueError as exc:
            raise ValueError('Report coverage requires valid ISO dates') from exc
    start, end = parsed
    if not 1 <= (end - start).days + 1 <= 367:
        raise ValueError('Report coverage requires an ordered inclusive interval of at most 367 days')
    if not isinstance(sources, list) or not 1 <= len(sources) <= 100:
        raise ValueError('Report coverage requires 1 to 100 retained sources')
    seen = set()
    for source in sources:
        if (not isinstance(source, dict) or set(source) != {'reference', 'sha256'} or
                not isinstance(source['reference'], str) or not source['reference'].strip() or
                not re.fullmatch(r'[^\x00-\x1f\x7f]{1,1024}', source['reference']) or
                not isinstance(source['sha256'], str) or not re.fullmatch(r'[a-f0-9]{64}', source['sha256'])):
            raise ValueError('Report coverage requires bounded source references and SHA-256 hashes')
        if source['reference'] in seen:
            raise ValueError('Report coverage requires distinct source references')
        seen.add(source['reference'])
    return start, end


def validate_operations(operations):
    if not isinstance(operations, list) or not 1 <= len(operations) <= 100:
        raise ValueError('Supply 1 to 100 source-bound operations')
    seen = set()
    for op in operations:
        if not isinstance(op, dict) or set(op) != {'key', 'sources', 'steps', 'verify'}:
            raise ValueError('Operation needs key, sources, steps and verify')
        key = op['key']
        if not isinstance(key, str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,160}', key) or key in seen:
            raise ValueError('Distinct stable operation keys required')
        seen.add(key)
        if not isinstance(op['sources'], list) or not 1 <= len(op['sources']) <= 100:
            raise ValueError('Each operation needs retained source references')
        for source in op['sources']:
            if not isinstance(source, dict) or set(source) != {'reference', 'sha256'} or not isinstance(source['reference'], str) or not source['reference']:
                raise ValueError('Source needs reference and sha256')
            if not isinstance(source['sha256'], str) or not re.fullmatch('[a-f0-9]{64}', source['sha256']):
                raise ValueError('Source SHA-256 required')
        if not isinstance(op['steps'], list) or not 1 <= len(op['steps']) <= 100:
            raise ValueError('Each operation needs 1 to 100 steps')
        prior = set()
        def references(value):
            if isinstance(value, dict):
                if '$ref' in value:
                    if set(value) - {'$ref', 'path'} or value['$ref'] not in prior or not isinstance(value.get('path', []), list):
                        raise ValueError('References must name an earlier step')
                else:
                    for item in value.values():
                        references(item)
            elif isinstance(value, list):
                for item in value:
                    references(item)
        for step in op['steps']:
            if not isinstance(step, dict) or set(step) != {'id', 'model', 'method', 'args', 'kwargs'}:
                raise ValueError('Step needs id, model, method, args, kwargs')
            if not isinstance(step['id'], str) or step['id'] in prior or not step['id']:
                raise ValueError('Distinct step IDs required')
            for name in ('model', 'method'):
                if not isinstance(step[name], str) or not re.fullmatch('[A-Za-z][A-Za-z0-9_.]*', step[name]):
                    raise ValueError('Only public native RPC methods are supported')
            if not isinstance(step['args'], list) or not isinstance(step['kwargs'], dict):
                raise ValueError('Invalid RPC inputs')
            references([step['args'], step['kwargs']])
            if step['model'] == 'eisledger.accounting.workbench' and step['method'] == 'ensure_report_coverage':
                if len(step['args']) != 2 or step['kwargs']:
                    raise ValueError('Report coverage uses literal coverage and enclosing sources as two positional arguments')
                validate_report_coverage(*step['args'])
                if step['args'][1] != op['sources']:
                    raise ValueError('Report coverage sources must exactly match enclosing operation sources')
            prior.add(step['id'])
        if not isinstance(op['verify'], list) or not 1 <= len(op['verify']) <= 100:
            raise ValueError('Native readback required for every operation')
        for check in op['verify']:
            if not isinstance(check, dict) or not {'model', 'ids', 'fields', 'expected'} <= set(check) or set(check) - {'model', 'ids', 'fields', 'expected', 'source_review'}:
                raise ValueError('Readback needs model, ids, fields, expected')
            if not isinstance(check['model'], str) or not re.fullmatch('[A-Za-z][A-Za-z0-9_.]*', check['model']):
                raise ValueError('Invalid readback model')
            if not isinstance(check['fields'], list) or not check['fields'] or not all(isinstance(f, str) for f in check['fields']):
                raise ValueError('Exact readback fields required')
            if not isinstance(check['expected'], dict) or not set(check['expected']) <= set(check['fields']):
                raise ValueError('Expected values must use selected fields')
            if 'source_review' in check:
                validate_source_review(check['model'], check['source_review'])
            references([check['ids'], check['expected']])
    canonical(operations)
    return operations


# Small input contracts, not accounting classifications. Shared by CLI and Odoo.
RECORD_FORMS = {
    'res.partner': {
        'identity': {'fields': ['name', 'company_type', 'is_company'],
                     'required_sets': [['name'], ['company_type', 'is_company']]},
        'address': {'fields': ['street', 'street2', 'zip', 'city', 'state_id', 'country_id'],
                    'required_sets': [['street', 'street2'], ['city'], ['country_id']]},
        'tax_identity': {'fields': ['vat'], 'required_sets': [['vat']]},
    },
}
SOURCE_REVIEW_STATES = ['supported', 'partial', 'unknown', 'conflicting', 'not_applicable']


def record_form_fields(model):
    return list(dict.fromkeys(field for group in RECORD_FORMS.get(model, {}).values() for field in group['fields']))


def validate_source_review(model, review):
    if (model not in RECORD_FORMS or not isinstance(review, dict) or set(review) != {'mode', 'groups'}
            or review['mode'] not in {'create', 'update'} or not isinstance(review['groups'], dict)
            or set(review['groups']) - set(RECORD_FORMS[model])):
        raise ValueError('Source review requires an installed record form, create/update mode and actual group names')
    for name, item in review['groups'].items():
        if (not isinstance(item, dict) or set(item) != {'state', 'reason'}
                or item['state'] not in SOURCE_REVIEW_STATES
                or not isinstance(item['reason'], str) or not 1 <= len(item['reason'].strip()) <= 1000):
            raise ValueError('Each reviewed group requires supported/partial/unknown/conflicting/not_applicable and a bounded source reason')
        if name == 'identity' and item['state'] == 'not_applicable':
            raise ValueError('Counterparty identity cannot be not_applicable')


def source_coverage(check, rows, expected):
    """Compare declared source review with verified inputs, never read documents."""
    model = check['model']
    form = RECORD_FORMS.get(model)
    if not form:
        return []
    review = check.get('source_review', {'mode': 'create', 'groups': {}})
    validate_source_review(model, review)
    result = []
    for row in rows:
        groups = {}
        for name, definition in form.items():
            fields = definition['fields']
            supplied = {field: expected[field] for field in fields if field in expected}
            declared = review['groups'].get(name)
            if review['mode'] == 'update' and not supplied and declared is None:
                continue
            state = declared['state'] if declared else 'unassessed'
            # False is meaningful for is_company. Empty identifiers/addresses are
            # absence, not source-supported values. Expected values passed Odoo's
            # equality checks before this function is called.
            present = {field for field, value in supplied.items()
                       if value not in (None, '', False) or field == 'is_company' and type(value) is bool}
            missing = [alternatives for alternatives in definition['required_sets']
                       if not present.intersection(alternatives)]
            accounted = state == 'supported' and not missing or state == 'not_applicable' and not present
            groups[name] = {'state': 'accounted' if accounted else 'needs_review',
                'source_state': state, 'reason': declared['reason'] if declared else 'Relevant source group was not reviewed',
                'verified_fields': sorted(supplied), 'missing_supported_inputs': missing if state == 'supported' else [],
                'observed_without_source_check': {field: row[field] for field in fields if field in row and field not in supplied},
                'unobserved_fields': [field for field in fields if field not in row]}
            if state == 'not_applicable' and present:
                groups[name]['reason'] = 'not_applicable contradicts nonempty verified inputs: ' + declared['reason']
        if groups:
            result.append({'model': model, 'id': row['id'], 'groups': groups,
                'semantics': 'Operator source-review declaration plus native input equality. Observed defaults/existing values are not source evidence; undiscovered source facts remain outside this check.'})
    return result
