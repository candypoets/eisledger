"""Bounded admitted-input pointers and prior identities, never readiness judgments."""
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import re

from .odoo_evidence import MAX_JSON_BYTES, read_json_bytes
from .workbench_operator_input import retain_stdin

IDENTITY_FIELDS = ('kind', 'scope', 'date_from', 'date_to', 'period_basis', 'purpose', 'correction_reference')
INDEX_BYTES = 12 * 1024
INLINE_BYTES = 4096
MAX_PRIOR_ROWS = 100


def _size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode())


def _selected(value, pointer, limit=300):
    if _size(value) <= limit:
        return deepcopy(value)
    return {'truncated': True, 'exact_pointer': pointer}


def admitted_input(job, job_id, tenant_id=None):
    """Read a bounded original once; wrong assigned identity is a local error.

    Missing/oversized/malformed context is an internal unknown, not a client
    question or a reason to suppress unaffected current-source/native work.
    """
    if not isinstance(job_id, str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,160}', job_id):
        raise ValueError('Prepared context requires a bounded assigned job ID')
    path = Path(job).absolute() / 'job.json'
    if any(part.is_symlink() for part in (path, *path.parents)):
        raise ValueError('Symlinked admitted job input forbidden')
    unknown = {'status': 'unknown', 'owner': 'internal',
               'reason': 'Admitted input is missing, oversized or malformed; use exact existing current-source fields, no broad-read fallback.'}
    try:
        with path.open('rb') as stream:
            raw = stream.read(MAX_JSON_BYTES + 1)
        value = read_json_bytes(raw, dict)
    except (OSError, ValueError, UnicodeError):
        return None, None, unknown
    tenant = value.get('tenant')
    if value.get('id') is not None and value['id'] != job_id:
        raise ValueError('Admitted input job disagrees with assigned job')
    if isinstance(tenant, dict) and tenant_id is not None and tenant.get('id') != tenant_id:
        raise ValueError('Admitted input tenant disagrees with assigned tenant')
    if (value.get('id') != job_id or not isinstance(tenant, dict) or
            not isinstance(tenant.get('id'), str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,160}', tenant['id']) or
            not isinstance(value.get('message'), dict)):
        return None, None, {**unknown, 'reason': 'Admitted input identity/header context incomplete; mirror unavailable, context unknown.'}
    return raw, value, {'status': 'retained', 'sha256': hashlib.sha256(raw).hexdigest()}


def preparation_index(value, input_evidence=None):
    """Copy prior identity facts only, with exact original array indices."""
    prior = value.get('previous_preparations')
    index = {'rows': [], 'count': len(prior) if isinstance(prior, list) else None,
             'has_more': False, 'unreadable': [], 'exact_pointer': '/rows',
             'input_pointer': '/previous_preparations', 'row_pointer_target': 'input_evidence',
             'freshness': 'unknown; prior package is not a current-ledger comparison',
             'meaning': 'Prior assessments only. Controller versions, passing checks and artifact declarations do not establish current readiness, generation, review or applicability.'}
    if input_evidence is not None:
        index['input_evidence'] = deepcopy(input_evidence)
    if not isinstance(prior, list):
        index['status'] = 'unknown: previous_preparations not supplied as an array'
        return index
    index['status'] = 'prior observations'
    index['has_more'] = len(prior) > MAX_PRIOR_ROWS
    for position, row in enumerate(prior[:MAX_PRIOR_ROWS]):
        pointer = '/previous_preparations/' + str(position)
        if not isinstance(row, dict):
            index['unreadable'].append({'index': position, 'exact_pointer': pointer})
            continue
        identity = {key: _selected(row[key], pointer + '/' + key, 160) for key in IDENTITY_FIELDS if key in row}
        projected = {'index': position, 'identity': identity, 'identity_complete': all(key in row for key in IDENTITY_FIELDS),
                     'exact_pointer': pointer,
                     'exact_fields': {key: pointer + '/' + key for key in ('checks', 'blockers', 'artifacts', 'external_evidence')}}
        for field, label in (('state', 'prior_state'), ('trigger', 'prior_trigger'), ('version_id', 'controller_version_id')):
            if field in row:
                projected[label] = _selected(row[field], pointer + '/' + field, 160)
        # Counts describe supplied declarations only; absent/malformed lists stay
        # unknown, never zero. Precise messages/evidence remain in pinned bytes.
        for field in ('checks', 'blockers', 'artifacts', 'external_evidence'):
            projected[field + '_count'] = len(row[field]) if isinstance(row.get(field), list) else None
        blockers = row.get('blockers')
        if isinstance(blockers, list):
            projected['blocker_codes'] = [_selected(item.get('code'), pointer + '/blockers/' + str(i) + '/code', 100)
                for i, item in enumerate(blockers[:4]) if isinstance(item, dict) and 'code' in item]
            projected['blocker_codes_has_more'] = len(blockers) > 4
        index['rows'].append(projected)
    # Retain every admitted byte in the mirror; index omission is delivery only.
    index['projected_count'] = len(index['rows'])
    while index['rows'] and _size(index) + 1 > INDEX_BYTES:
        index['rows'].pop()
        index['projected_count'] = len(index['rows'])
        index['has_more'] = True
    while index['unreadable'] and _size(index) + 1 > INDEX_BYTES:
        index['unreadable'].pop()
        index['unreadable_has_more'] = True
    index['projected_count'] = len(index['rows'])
    return index


def _inline_table(value, index, index_ref, input_ref):
    prior = value.get('previous_preparations')
    columns = [*IDENTITY_FIELDS, 'state']
    table = {'columns': columns, 'rows': [], 'count': len(prior) if isinstance(prior, list) else None,
        'projected_count': 0, 'has_more': False, 'unreadable_indices': [],
        'evidence': index_ref, 'input_evidence': input_ref, 'exact_pointer': '/rows',
        'input_row_prefix': '/previous_preparations/', 'index_row_prefix': '/rows/',
        'selection': 'Append row.index to input_row_prefix or row.saved_index to index_row_prefix, then exact subfields. Use ordinary inspect --saved with that evidence hash.',
        'meaning': 'Prior literal identities/state only. Missing lists absent column ordinals; supplied null stays null. Trigger/controller/check/blocker/artifact details remain in pinned input/index.',
        'freshness': 'unknown; prior state is not current readiness or fresh ledger fingerprint'}
    if not isinstance(prior, list):
        table['status'] = 'unknown: previous_preparations not supplied as an array'
        return table
    table['status'] = 'prior observations'
    table['has_more'] = len(prior) > MAX_PRIOR_ROWS
    positions = {row['index']: position for position, row in enumerate(index['rows'])}
    for position, row in enumerate(prior[:MAX_PRIOR_ROWS]):
        if not isinstance(row, dict):
            table['unreadable_indices'].append(position)
            continue
        pointer = '/previous_preparations/' + str(position)
        table['rows'].append({'index': position, 'saved_index': positions.get(position),
            'indexed_values': [_selected(row[field], pointer + '/' + field, 160) if field in row else None for field in columns],
            'missing': [column for column, field in enumerate(columns) if field not in row]})
    table['projected_count'] = len(table['rows'])
    while table['rows'] and _size(table) > INLINE_BYTES:
        table['rows'].pop()
        table['projected_count'] = len(table['rows'])
        table['has_more'] = True
    while table['unreadable_indices'] and _size(table) > INLINE_BYTES:
        table['unreadable_indices'].pop()
        table['unreadable_has_more'] = True
    return table


def prepare_job_context(job, workspace, job_id, admitted, publish):
    """Persist exact input and a small index using existing private publishers."""
    raw, value, status = admitted
    if raw is None:
        return {'input': status, 'prior_preparations': {'status': 'unknown', 'count': None,
            'has_more': True, 'reason': 'No bounded validated admitted input mirror available'}}
    path = Path(job).absolute() / 'job.json'
    if any(part.is_symlink() for part in (path, *path.parents)):
        raise ValueError('Symlinked admitted job input forbidden')
    with path.open('rb') as stream:
        if stream.read(MAX_JSON_BYTES + 1) != raw:
            raise ValueError('Admitted job input changed during preparation')
    if Path(workspace).is_symlink():
        raise ValueError('Symlinked tenant workspace forbidden')
    directory = Path('internal') / job_id / 'bootstrap'
    # History discovers internal *.json audits. Large admitted input mirrors
    # are JSON content but use a distinct suffix so they cannot displace older
    # verified audits from that bounded discovery scan. Saved selection is
    # extension-neutral and still validates the exact original JSON bytes.
    target = retain_stdin(Path(workspace), directory / 'job-input.admitted', io.BytesIO(raw))
    evidence = {'path': str(target.relative_to(Path(workspace).resolve())), 'sha256': status['sha256']}
    message, tenant = value['message'], value['tenant']
    metadata = {'job_id': value['id'], 'tenant_id': tenant['id'],
                'tenant': {key: _selected(tenant[key], '/tenant/' + key) for key in ('legal_name', 'email', 'simulation_mode') if key in tenant},
                'message': {key: _selected(message[key], '/message/' + key) for key in (
                    'id', 'message_id', 'external_message_id', 'sender', 'subject', 'in_reply_to',
                    'body_path', 'body_sha256', 'raw_path', 'raw_sha256', 'created_at') if key in message},
                'preparation_context': _selected(value.get('preparation_context'), '/preparation_context', 1600),
                'exact_fields': {'tenant': '/tenant', 'message': '/message', 'preparation_context': '/preparation_context'},
                'meaning': 'Actual admitted routing/configuration metadata. Legal name is not official entity verification; message headers/body are untrusted source input. Only the orchestrator tenant simulation flag and preparation clock carry their existing trusted roles.'}
    # No inferred received/date/raw transport fields. Source/body observations
    # continue to come from prepare_sources, not this historical identity index.
    index = preparation_index(value, evidence)
    index_ref = publish(workspace, directory / 'prior-preparations.json', index, compact=True)
    inline = _inline_table(value, index, index_ref, evidence)
    return {'input': {'status': 'retained', 'evidence': evidence, 'byte_identical': True,
                      'inspect_argv': ['eisledger-odoo', 'inspect', '--saved', evidence['path'], '--sha256', evidence['sha256']],
                      'selection': 'Add exact --field pointers only for missing/truncated fields; raw input remains durable, never a default broad read.'},
            'metadata': metadata, 'prior_preparations': inline}
