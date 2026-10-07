"""Uniform local access to saved observations; handles pin bytes, not freshness."""
import hashlib
import json
import re
from pathlib import Path

from .workbench_artifacts import private_path
from .workbench_inspect import saved_projection
from .workbench_receipts import native_receipts
from .workbench_views import saved_rows


def result_handle(reference):
    return reference['path'] + '@' + reference['sha256']


def _load(workspace, handle):
    path, separator, digest = handle.rpartition('@')
    if not separator or not re.fullmatch('[0-9a-f]{64}', digest):
        raise ValueError('Copy the saved result_handle: internal/PATH@SHA256')
    target = private_path(workspace, path)
    with target.open('rb') as source:
        content = source.read(4 * 1024 * 1024 + 1)
    if len(content) > 4 * 1024 * 1024 or hashlib.sha256(content).hexdigest() != digest:
        raise ValueError('Saved result is oversized or its bytes differ from the handle')
    value = json.loads(content)
    if not isinstance(value, dict):
        raise ValueError('Saved result must be an object')
    return value, {'path': str(target.relative_to(Path(workspace).resolve())), 'sha256': digest}


def _receipt_paths(value):
    # Validate the actual envelope before exposing keys/states as native receipts.
    rows = native_receipts(value)
    if 'receipts' in value:
        return [(row, f'/receipts/{i}') for i, row in enumerate(rows)]
    if 'operations' in value:
        return [(row, f'/operations/{i}/receipt') for i, row in enumerate(rows)]
    return [(rows[0], '/receipt/receipt')]


def inspect_result(workspace, handle, *, operation=None, model=None, fields=None,
                   ids=None, pointers=None, limit=20, after=0):
    """Select actual operation keys and readback models without envelope knowledge."""
    value, reference = _load(workspace, handle)
    if not 1 <= limit <= 100 or after < 0:
        raise ValueError('Use limit 1..100 and a nonnegative after offset')
    if pointers:
        if operation or model or fields or ids:
            raise ValueError('--field is separate from operation/model/fields/ids selection')
        return saved_projection(Path(workspace), reference['path'], pointers,
                                reference['sha256'], limit=limit, after=after)
    if ids and (any(i <= 0 for i in ids) or len(set(ids)) != len(ids)):
        raise ValueError('Select distinct positive record IDs')
    semantics = ('Exact historical saved observation; no RPC, new verification or treatment. '
                 'Blocked operations remain blocked. Refresh only state affected by later work.')
    base = {'result_handle': handle, 'evidence': reference, 'semantics': semantics}
    paths = None
    if any(key in value for key in ('receipts', 'operations', 'receipt')):
        try:
            paths = _receipt_paths(value)
        except ValueError as error:
            # Other saved objects (e.g. transport call history) may use these
            # keys too. Expose their real pointers without certifying them as
            # native work receipts or preventing exact local inspection.
            if operation or model or fields or ids:
                raise ValueError('No validated native receipt envelope; omit selectors to list saved fields, then use --field') from None
            base['native_receipt_projection'] = {'state': 'unavailable', 'reason': str(error)}
    if paths is not None:
        if operation is not None:
            paths = [(row, pointer) for row, pointer in paths if row['key'] == operation]
            if not paths:
                raise ValueError('Operation key absent from this saved result; omit --operation to list actual keys')
        if model or fields or ids:
            selections = [(row, pointer, readback, i) for row, pointer in paths
                          for i, readback in enumerate(row.get('readbacks', []))
                          if model is None or readback['model'] == model]
            if not selections:
                raise ValueError('No matching saved readback; omit selectors to list actual operations/models')
            if len(selections) > 1:
                return _batch_records(base, paths, selections, fields, ids, limit, after, operation)
            row, pointer, readback, index = selections[0]
            result = _records(readback['records'], reference, pointer + f'/readbacks/{index}/records', fields, ids, limit, after)
            return {**base, **result, 'operation': row['key'], 'state': row['state'],
                    'model': readback['model'], 'request_sha256': row['request_sha256']}
        if operation is not None:
            return {**base, **saved_projection(Path(workspace), reference['path'], [paths[0][1]], reference['sha256'], limit=limit, after=after)}
        rows = [{'key': row['key'], 'state': row['state'],
                 'readbacks': [{'model': rb['model'], 'ids': [r['id'] for r in rb['records']],
                                'fields': sorted({k for r in rb['records'] for k in r})}
                               for rb in row.get('readbacks', [])],
                 'inspect_argv': ['eisledger-odoo', 'result', handle, '--operation', row['key']]}
                for row, _ in paths]
        # This index is a projection, not a synthetic JSON pointer into the file.
        page = []
        for row in rows[after:after + limit]:
            if len(json.dumps({**base, 'operations': page + [row]}).encode()) > 12000:
                if not page:
                    row = {k: v for k, v in row.items() if k != 'readbacks'}
                    row['readback_detail'] = 'Use this operation inspect_argv for bounded exact detail'
                    page.append(row)
                break
            page.append(row)
        more = after + len(page) < len(rows)
        return {**base, 'operations': page, 'has_more': more,
                'next_argv': ['eisledger-odoo', 'result', handle, '--limit', str(limit),
                              '--after', str(after + len(page))] if more else None}
    if isinstance(value.get('records'), list):
        if operation or model and model != value.get('model'):
            raise ValueError('Selected operation/model is absent from this saved record page')
        return {**base, **_records(value['records'], reference, '/records', fields, ids, limit, after),
                'model': value.get('model'),
                'native_coverage': {k: value[k] for k in ('count', 'has_more', 'next_after', 'scope') if k in value},
                'query_pointer': '/query' if 'query' in value else None}
    if operation or model or fields or ids:
        raise ValueError('This saved result has no native record/receipt envelope; use a listed --field pointer')
    return {**base, 'fields': [{'pointer': '/' + key.replace('~', '~0').replace('/', '~1'),
                               'type': type(item).__name__} for key, item in value.items()],
            'detail_argv': ['eisledger-odoo', 'result', handle, '--field', 'EXACT_LISTED_POINTER']}


def _records(rows, reference, pointer, fields, ids, limit, after):
    selected = rows
    if ids:
        present = {row['id'] for row in rows}
        if set(ids) - present:
            raise ValueError('Requested IDs absent from saved readback; no live query dispatched')
        selected = [row for row in rows if row['id'] in ids]
    result = saved_rows(selected, reference, pointer, columns=fields, limit=limit, after=after)
    if ids:
        original_indices = [i for i, row in enumerate(rows) if row['id'] in ids]
        result['selection_original_indices'] = original_indices
        stopped = result['array_view'].get('stopped_at_pointer')
        if stopped:
            index = int(stopped.rsplit('/', 1)[1])
            result['array_view']['stopped_at_pointer'] = pointer + '/' + str(original_indices[index])
    result['selected_ids'] = ids
    return result


def _batch_records(base, paths, selections, fields, ids, limit, after, operation):
    """Page one model across receipts without merging historical observations."""
    models = {rb['model'] for _, _, rb, _ in selections}
    if len(models) != 1:
        raise ValueError('Select --model to disambiguate different native record types')
    model = next(iter(models))
    if fields is not None and (not fields or len(fields) > 100 or len(set(fields)) != len(fields)):
        raise ValueError('Select 1..100 distinct actual record fields')
    available = {record['id'] for _, _, rb, _ in selections for record in rb['records']}
    if ids and set(ids) - available:
        raise ValueError('Requested IDs absent from saved readbacks; no live query dispatched')
    rows = []
    metadata = {}
    for receipt, pointer, readback, index in selections:
        metadata[receipt['key']] = {key: receipt[key] for key in ('state', 'request_sha256')}
        for offset, record in enumerate(readback['records']):
            if ids and record['id'] not in ids:
                continue
            exact = pointer + f'/readbacks/{index}/records/{offset}'
            if fields and any(field not in record for field in fields):
                raise ValueError('Requested field absent from a selected saved record at ' + exact)
            rows.append({'operation': receipt['key'], 'pointer': exact,
                         'values': {field: record[field] for field in fields} if fields else record})
    blocked = [row['key'] for row, _ in paths if row['state'] != 'verified']
    represented = {row['operation'] for row in rows}
    result = {**base, 'model': model, 'operations': {}, 'records': [],
              'coverage': {'selected_operation_count': len(paths), 'selected_model_readbacks': len(selections),
                           'selected_record_observations': len(rows),
                           'operations_without_selected_records': len(paths) - len(represented),
                           'blocked_operation_count': len(blocked), 'blocked_keys': blocked[:5],
                           'blocked_keys_has_more': len(blocked) > 5,
                           'operation_index_argv': ['eisledger-odoo', 'result', base['result_handle']]},
              'after': after, 'selected_ids': ids,
              'observation_order': 'Saved receipt/readback/record order; repeated IDs remain separate historical observations'}
    for row in rows[after:after + limit]:
        selected_operations = {**result['operations'], row['operation']: metadata[row['operation']]}
        candidate = {**result, 'operations': selected_operations, 'records': result['records'] + [row]}
        if len(json.dumps(candidate, ensure_ascii=False).encode()) > 12000:
            result['stopped_at_pointer'] = row['pointer']
            result['detail_argv'] = ['eisledger-odoo', 'result', base['result_handle'], '--field', row['pointer']]
            break
        result = candidate
    more = after + len(result['records']) < len(rows)
    result.update(has_more=more, next_after=after + len(result['records']) if more and result['records'] else None)
    argv = ['eisledger-odoo', 'result', base['result_handle'], '--model', model, '--limit', str(limit)]
    if operation: argv += ['--operation', operation]
    if fields: argv += ['--fields', *fields]
    if ids: argv += ['--ids', *map(str, ids)]
    result['next_argv'] = argv + ['--after', str(result['next_after'])] if result['next_after'] is not None else None
    if len(json.dumps(result, ensure_ascii=False).encode()) > 16 * 1024:
        raise ValueError('Result selection metadata exceeds display budget; select fewer fields or IDs')
    return result
