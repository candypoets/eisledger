"""Bounded views of retained native observations; no RPC or accounting decisions.

Full values remain in the selected hash-bound private file. Tables preserve
native order and cell values; view coverage is separate from native coverage.
"""
from copy import deepcopy
import json


MAX_PUBLIC_BYTES = 16 * 1024
_DETAIL_FIELDS = {'native_query', 'fallback_query', 'fields', 'meaning', 'continuation'}
CANDIDATE_SECTIONS = {
    'partners': {'partners'}, 'accounts': {'accounts'}, 'history': {'history'},
    # Tax rates alone do not establish reporting or fiscal-position meaning.
    'taxes': {'taxes', 'repartition_field', 'repartitions', 'signed_tags',
              'reporting', 'fiscal_positions', 'fiscal_mappings', 'fallback'},
}


def _pointer(parent, key):
    return parent + '/' + str(key).replace('~', '~0').replace('/', '~1')


def _candidate_node(value, pointer, limit):
    if isinstance(value, dict):
        result = {}
        omitted = []
        for key, child in value.items():
            if key in _DETAIL_FIELDS:
                omitted.append(key)
                continue
            target = _pointer(pointer, key)
            if key == 'records' and isinstance(child, list):
                selected = child[:limit]
                columns = list(selected[0]) if selected and isinstance(selected[0], dict) else []
                uniform = bool(columns) and all(isinstance(row, dict) and set(row) == set(columns)
                                                for row in selected)
                result['record_view'] = {
                    'exact_pointer': target, 'observed_record_count': len(child),
                    'displayed_record_count': len(selected), 'has_more': len(child) > len(selected),
                    'encoding': 'columns_and_rows' if uniform else 'native_rows',
                    'columns': columns if uniform else None,
                    'rows': [[deepcopy(row[c]) for c in columns] for row in selected] if uniform else deepcopy(selected)}
            else:
                result[key] = _candidate_node(child, target, limit)
        if omitted:
            result['retained_detail_fields'] = omitted
            result['exact_detail_pointer'] = pointer
        return result
    if isinstance(value, list) and len(value) > limit:
        return {'items': deepcopy(value[:limit]), 'observed_count': len(value),
                'has_more': True, 'exact_pointer': pointer}
    return deepcopy(value)


def candidate_view(value, reference, limit=10, sections=None):
    if type(limit) is not int or not 1 <= limit <= 20:
        raise ValueError('Candidate view limit must be 1..20')
    if sections is not None and (not sections or any(s not in CANDIDATE_SECTIONS for s in sections)):
        raise ValueError('Select actual candidate sections: partners, accounts, history, taxes')
    result = {'saved': deepcopy(reference), 'projection': 'bounded_native_candidates',
              'semantics': 'Native order/ranks/cells unchanged. A record_view has_more is display truncation; native has_more/state/coverage remain separate. Inspect the saved hash and exact pointers for omitted detail. No identity, treatment, completeness or freshness inferred.'}
    context = value.get('candidate_context') if isinstance(value, dict) else None
    if not isinstance(context, dict):
        return result | {'projection': 'native_shape_unavailable',
                         'reason': 'Native candidate_context object absent; inspect exact retained response fields.'}
    displayed = context
    if sections:
        keys = {'company_id', 'direction', 'move_type', 'selection', 'observation_sha256'}
        keys.update(*(CANDIDATE_SECTIONS[s] for s in sections))
        displayed = {k: v for k, v in context.items() if k in keys}
        result['selected_sections'] = list(dict.fromkeys(sections))
        result['missing_selected_sections'] = [s for s in sections if s not in context]
        result['omitted_sections'] = [{'section': k, 'exact_pointer': _pointer('/candidate_context', k)}
                                      for k in context if k not in keys]
    result['candidate_context'] = _candidate_node(displayed, '/candidate_context', limit)
    if len(json.dumps(result, ensure_ascii=False, separators=(',', ':')).encode()) > MAX_PUBLIC_BYTES:
        # Never fall back to a monolithic payload or clip native financial cells.
        return {k: v for k, v in result.items() if k != 'candidate_context'} | {
            'projection': 'bounded_detail_required',
            'reason': 'Selected native candidate view exceeds 16KiB; use narrower native selectors or exact saved fields.',
            'exact_pointer': '/candidate_context'}
    return result


def pending_view(rows, reference, limit=20, after=0):
    if type(limit) is not int or not 1 <= limit <= 100 or type(after) is not int or after < 0:
        raise ValueError('Pending view requires limit1..100 and nonnegative after')
    by_id = {row['id']: row for row in rows}
    pending = []
    local = 0
    for index, row in enumerate(rows):
        if not row['failed_or_uncertain']:
            continue
        if row['ledger_rpc_proven_not_called']:
            local += 1
            continue
        review = row.get('review') or {}
        resolved = review.get('outcome') == 'not-applicable'
        if review.get('outcome') == 'corrected':
            verification = by_id.get(review.get('verified_by'), {})
            resolved = (bool(verification.get('rpc_succeeded')) and
                        not verification.get('failed_or_uncertain', True) and
                        verification.get('observed_at_ns', 0) > row['observed_at_ns'])
        if not resolved:
            pending.append({'id': row['id'], 'operations': deepcopy(row['operations']),
                            'rpc_started': row['rpc_started'], 'rpc_succeeded': row['rpc_succeeded'],
                            'review': deepcopy(row.get('review')),
                            'exact_pointer': '/receipts/' + str(index)})
    selected = pending[after:after + limit]
    result = {'saved': deepcopy(reference), 'pending': selected, 'pending_count': len(pending),
              'has_more': after + len(selected) < len(pending),
              'next_after': after + len(selected) if after + len(selected) < len(pending) else None,
              'proven_local_no_rpc_failures': local,
              'semantics': 'Only failed/uncertain native calls with no proven reviewed resolution. Explicit unresolved reviews remain visible. Successful history and proven local zeroRPC rejections stay in the full saved file. No retry, correction or accounting outcome inferred.'}
    if len(json.dumps(result, ensure_ascii=False, separators=(',', ':')).encode()) > MAX_PUBLIC_BYTES:
        raise ValueError('Pending selection exceeds 16KiB; select a smaller limit; full snapshot remains retained')
    return result
