"""Read-only CLI presentation, never accounting or immutable-evidence mutation.

Generic RPC remains available. These projections omit bulky payloads explicitly,
retain exceptions and provenance, and provide an escape hatch to full evidence.
"""
from __future__ import annotations

from copy import deepcopy
import re


def _sections(text):
    # Ignore heading-looking lines inside fenced examples. Each section is an
    # exact, non-overlapping slice; no prose is silently truncated.
    lines = text.splitlines(keepends=True)
    starts, fence = [0], None
    for index, line in enumerate(lines):
        marker = re.match(r"^\s{0,3}(`{3,}|~{3,})", line)
        if marker:
            value = marker.group(1)
            if fence is None:
                fence = value
            elif value[0] == fence[0] and len(value) >= len(fence):
                fence = None
        elif fence is None and index and re.match(r"^#{1,6}\s+", line):
            starts.append(index)
    sections = []
    for number, start in enumerate(starts):
        end = starts[number + 1] if number + 1 < len(starts) else len(lines)
        content = ''.join(lines[start:end])
        heading = re.match(r"^#{1,6}\s+(.+)", lines[start]) if lines else None
        sections.append({'section': number + 1,
                         'heading': heading.group(1).strip() if heading else 'Introduction',
                         'text': content, 'characters': len(content)})
    return sections


def knowledge_view(result, *, full=False, document=None, section=None):
    if full:
        return result
    output = deepcopy(result)
    found = False
    for topic in output.get('topics', []):
        for doc in topic.get('documents', []):
            sections = _sections(doc['text'])
            selected = document == doc['resource']
            found |= selected
            doc['characters'] = len(doc['text'])
            doc['sections'] = [{k: v for k, v in item.items() if k != 'text'}
                               for item in sections]
            if not selected:
                del doc['text']
            elif section is not None:
                if not 1 <= section <= len(sections):
                    raise ValueError('Unknown section; use the section numbers in the topic overview')
                doc['text'] = sections[section - 1]['text']
                doc['selected_section'] = section
        for model in topic.get('models', {}).values():
            if 'fields' in model:
                model['field_names'] = list(model.pop('fields'))
    if document is not None and not found:
        raise ValueError('Unknown document; use its exact resource path from the topic overview')
    output['view'] = 'selected_document' if document else 'overview'
    output['detail_hint'] = ('knowledge TOPIC --document RESOURCE [--section NUMBER]; '
                             'knowledge TOPIC --full for all text and field metadata; '
                             'fields MODEL FIELD for specific live field contracts')
    return output


def payroll_view(result):
    """Only shorten known bulky subtrees; keep unknown/new diagnostics visible."""
    output = deepcopy(result)
    for case in output.get('cases', []):
        slip = case.get('payslip')
        if not isinstance(slip, dict):
            continue
        omitted = []
        for key in ('calculation_trace', 'statutory_input', 'statutory_result', 'subject_snapshot'):
            value = slip.get(key)
            if not isinstance(value, dict) or 'payload' not in value:
                continue
            payload = value.pop('payload')
            omitted.append('payslip.' + key + '.payload')
            if isinstance(payload, dict):
                if key == 'statutory_input':
                    slip['effective_inputs'] = {k: payload[k] for k in (
                        'date', 'paid_hours', 'theoretical_hours', 'contract_scheduled_hours',
                        'social_scheme', 'minimum_wage_status') if k in payload}
                elif key == 'statutory_result':
                    # Retain ALL non-calculation result data, including future
                    # warnings/issues. Only the known verbose trace is omitted.
                    slip['result'] = {k: v for k, v in payload.items() if k != 'trace'}
        # Top-level exception_payload/details, finalization_blockers, all salary
        # lines, accounting, declarations, authority evidence and case issues stay.
        slip['omitted_detail'] = omitted
    output['view'] = 'summary'
    output['detail_hint'] = ('call eisledger.lu.payroll.case inspect --args-json \'[[CASE_ID]]\' '
                             '--full returns all calculation/source payloads; '
                             'Odoo immutable evidence is unchanged')
    return output


def records_page(client, model, fields, domain, limit=40, after=0, *, include_inactive=False, selectors=None):
    """Keyset pagination; never silently call an incomplete page the full set."""
    if not fields or not 1 <= limit <= 100 or after < 0:
        raise ValueError('Select fields, a limit from 1 to 100, and a nonnegative --after ID')
    requested = list(dict.fromkeys([*fields, *(row[0] for row in selectors or [])]))
    attributes = ['type', 'relation', 'selection'] if selectors else ['type', 'relation']
    metadata=client.execute_kw(model,'fields_get',[requested],{'attributes':attributes})
    if not isinstance(metadata,dict):raise ValueError('Native field metadata is unavailable; record query was not dispatched')
    missing=[name for name in requested if name not in metadata]
    if missing:
        return {'model':model,'state':'blocked','query_executed':False,'records':None,'count':None,
            'has_more':None,'next_after':None,
            'blocker':{'owner':'internal_query_input','reason':'requested_native_fields_unavailable','missing_fields':missing},
            'supported_requested_fields':{name:metadata[name] for name in fields if name in metadata},
            'scope':'Native metadata checked; original record query never dispatched. No fields substituted, retry, completeness or accounting-capability inference.',
            'hint':'Choose actual supported names explicitly; fields MODEL --match TEXT exposes other native names. This is an invalid query input, not a client missing fact.'}
    if selectors:
        from .odoo_query_inputs import metadata_filters
        try:
            domain = [*domain, *metadata_filters(selectors, metadata)]
        except ValueError as error:
            return {'model': model, 'state': 'blocked', 'query_executed': False,
                    'records': None, 'count': None, 'has_more': None, 'next_after': None,
                    'blocker': {'owner': 'internal_query_input', 'reason': 'invalid_native_filter', 'detail': str(error)},
                    'scope': 'Metadata read only; search_read never dispatched',
                    'help_argv': ['eisledger-odoo', 'records', '--help']}
    page_domain = ['&', ['id', '>', after], *domain] if domain else [['id', '>', after]]
    kwargs = {'fields': fields, 'order': 'id asc', 'limit': limit + 1}
    if include_inactive:
        kwargs['context'] = {'active_test': False}
    rows = client.execute_kw(model, 'search_read', [page_domain], kwargs)
    if (not isinstance(rows, list) or len(rows) > limit + 1 or
            any(type(row.get('id')) is not int for row in rows) or
            any(row['id'] <= after for row in rows) or
            [row['id'] for row in rows] != sorted({row['id'] for row in rows})):
        raise ValueError('Record page did not respect the requested ordered ID boundary')
    more = len(rows) > limit
    page = rows[:limit]
    return {**({'resolved_domain': domain} if selectors else {}), 'model': model, 'records': page, 'count': len(page), 'has_more': more,
            'next_after': page[-1]['id'] if more else None,
            'scope': 'One page of a live query, not a transaction snapshot or total count'}
