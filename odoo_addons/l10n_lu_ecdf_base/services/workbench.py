"""Workbench transport contracts. No accounting decisions or calculations."""
from datetime import date, datetime
import hashlib
import json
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
            prior.add(step['id'])
        if not isinstance(op['verify'], list) or not 1 <= len(op['verify']) <= 100:
            raise ValueError('Native readback required for every operation')
        for check in op['verify']:
            if not isinstance(check, dict) or set(check) != {'model', 'ids', 'fields', 'expected'}:
                raise ValueError('Readback needs model, ids, fields, expected')
            if not isinstance(check['model'], str) or not re.fullmatch('[A-Za-z][A-Za-z0-9_.]*', check['model']):
                raise ValueError('Invalid readback model')
            if not isinstance(check['fields'], list) or not check['fields'] or not all(isinstance(f, str) for f in check['fields']):
                raise ValueError('Exact readback fields required')
            if not isinstance(check['expected'], dict) or not set(check['expected']) <= set(check['fields']):
                raise ValueError('Expected values must use selected fields')
            references([check['ids'], check['expected']])
    canonical(operations)
    return operations
