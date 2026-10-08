"""Tenant-local tools for an accounting operator delegating to the JS runner."""
from __future__ import annotations
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess

from .agent_runner import _load_job, _verified_odoo_context
from .tenant_workflow import ROOT, _save


def event_key(event_id):
    return hashlib.sha256(event_id.encode()).hexdigest()[:12]


def mutation_revision(job_directory):
    """Reads do not dirty reports. Unknown RPCs remain conservative mutations."""
    read_methods = {'read', 'search', 'search_read', 'search_count', 'read_group',
                    'fields_get', 'name_get', 'name_search', 'get_param',
                    'default_get', 'check_access_rights', 'check_access_rule'}
    changes = []
    for path in sorted((job_directory / 'odoo-calls').glob('*.jsonl')):
        for line in path.read_text().splitlines():
            row = json.loads(line)
            operation = row.get('operation', '')
            if row.get('status') != 'rpc_started':
                continue
            if operation == 'company_context' or operation.rsplit('.', 1)[-1] in read_methods:
                continue
            # Include uncertain dispatches: they may have written before losing a response.
            changes.append((path.name, row))
    return hashlib.sha256(json.dumps(changes, sort_keys=True).encode()).hexdigest()


def exception_brief(case):
    """A work item, never an embedded document or diagnostics transcript."""
    detail, content = case.get('detail', {}), case.get('content', {})
    return {'key': event_key(case['eventId']), 'kind': case['kind'],
            'reason': case.get('reason'), 'owner': case.get('owner'),
            'missing': detail.get('missing'), 'request': detail.get('request'),
            'references': {k: content[k] for k in ('documentId', 'sourceHash', 'journalId', 'moveId') if k in content},
            'sources': [{k: s[k] for k in ('documentId', 'sourceHash', 'document_id', 'source_hash', 'filename') if k in s}
                        | ({'sourcePath': s['provenance']['sourcePath']}
                           if s.get('provenance', {}).get('sourcePath') else {})
                        for s in case.get('sources', [])],
            'next': 'inspect this key; resolve supported evidence or preserve the precise blocker'}


def refresh_exception_worklist(batch, events):
    """Read current durable buckets; publication can complete cases after a batch."""
    snapshot = dict(batch['snapshot'])
    previous = {case['eventId']: case for case in snapshot.get('blockedCases', [])}
    cases = []
    for row in events:
        if row['bucket'] not in {'replayable', 'failed'}:
            continue
        case = dict(previous.get(row['id'], {}))
        case.update(eventId=row['id'], kind=row['kind'], reason=row.get('reason'),
                    content=json.loads(row['content']), detail=json.loads(row.get('detail') or '{}'))
        cases.append(case)
    snapshot['events'] = [dict(row, content=json.loads(row['content'])) for row in events]
    snapshot['blockedCases'] = cases
    snapshot['clientRequests'] = [case for case in snapshot.get('clientRequests', [])
                                  if case['eventId'] in {row['eventId'] for row in cases}]
    return dict(batch, snapshot=snapshot)


def batch_brief(batch, offset=0):
    result = compact_batch_result(batch)
    result['cases'] = _page([exception_brief(r) for r in batch['snapshot'].get('blockedCases', [])], offset)
    result['contract'] = 'Completed items need no rereading. Open one exception; batch native changes; record; settle.'
    return result


def select_case_fields(content, detail, pointers):
    """JSON Pointer projection: no inference, truncation or evidence rewriting."""
    selected = {}
    for pointer in pointers:
        if not pointer.startswith('/'):
            raise ValueError('Case fields use JSON Pointers, e.g. /content/statement')
        value = {'content': content, 'detail': detail}
        for part in pointer[1:].split('/'):
            part = part.replace('~1', '/').replace('~0', '~')
            if isinstance(value, dict) and part in value:
                value = value[part]
            elif isinstance(value, list) and part.isdigit() and int(part) < len(value):
                value = value[int(part)]
            else:
                raise ValueError('Case field is absent: ' + pointer)
        selected[pointer] = value
    return selected


def expand_source_selection(attachments, selection):
    selected = set(selection)
    while True:
        expanded = selected | {a['sha256'] for a in attachments
                               if a.get('archive_parent_sha256') in selected}
        if expanded == selected:
            return sorted(selected)
        selected = expanded


def compact_batch_result(result):
    snapshot = result['snapshot']
    groups = Counter((item['kind'], item.get('reason'), item.get('owner'))
                     for item in snapshot.get('blockedCases', []))
    posted = [e for e in snapshot.get('events', [])
              if e.get('bucket') == 'finalized' and e.get('kind', '').endswith('.posted')]
    reconciled = [e for e in snapshot.get('events', [])
                  if e.get('bucket') == 'finalized' and e.get('kind', '').endswith('.reconciled')]
    direct = {(r['model'], r['id']) for e in snapshot.get('events', [])
              if e.get('bucket') == 'finalized' and e.get('kind') == 'accounting.operator_recorded'
              for r in e.get('content', {}).get('records', [])}
    return {'complete': result['execution']['complete'],
            'stopped': result['execution'].get('stopped'),
            'delivery': snapshot.get('delivery'),
            'outcomes': {'posted_events': len(posted), 'reconciled_events': len(reconciled),
                         'direct_verified_records': len(direct),
                         'received_sources': len(snapshot.get('sourceInventory', [])),
                         'archived_sources': sum(bool(s.get('archived')) for s in snapshot.get('sourceInventory', []))},
            'exceptions': [{'kind': kind, 'reason': reason, 'owner': owner, 'count': count}
                           for (kind, reason, owner), count in groups.items()],
            'exception_count': len(snapshot.get('blockedCases', [])),
            'client_requests': [{'key': event_key(r['eventId']), 'question': r['request']}
                                for r in snapshot.get('clientRequests', [])],
            'detail': 'Use eisledger-workflow status or inspect KEY for selected exceptions.'}


def _job():
    job_path = Path(os.getenv('EISLEDGER_HYBRID_JOB', '/run/job/job.json')).resolve()
    job, workspace, profile = _load_job(job_path)
    return job_path, job, workspace, profile


def _registry(workspace):
    path = workspace / 'internal/workflows/registry.sqlite'
    return sqlite3.connect('file:' + str(path) + '?mode=ro', uri=True)


def _events(workspace):
    with _registry(workspace) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute('SELECT * FROM domain_events ORDER BY rowid')]


def _resolve_event(workspace, key):
    matches = [row for row in _events(workspace) if row['id'] == key or event_key(row['id']) == key]
    if len(matches) != 1:
        raise ValueError('Exception key is absent or ambiguous in this tenant')
    return matches[0]


def _config(job_path, job, workspace, profile, plan):
    context = _verified_odoo_context(job)
    if not context:
        raise ValueError('Hybrid accounting requires explicitly enabled live tenant Odoo')
    # A direct native operation changes the settlement epoch. Receipt hashing
    # is provenance, not an independent accounting calculation.
    revision = mutation_revision(job_path.parent)
    operator_plan = dict(plan, receipt_revision=revision)
    config = {'jobPath': str(job_path), 'workspace': str(workspace), 'liveOdoo': True,
              'company': {**context.get('company_details', {}), 'name': context['company'], 'vat': context.get('vat'),
                          'source': 'verified_odoo_context', 'fiscalYearEnd': context.get('fiscal_year_end'),
                          'fiscalPeriods': context.get('fiscal_periods', [])},
              'simulationMode': profile.get('simulation', {}).get('enabled') is True,
              'identity': {'tenantId': job['tenant']['id'], 'ledgerId': context['ledger_id'],
                           'companyId': context['company_id']},
              'operatorPlan': operator_plan, 'finalizeCorrespondence': False,
              'outputPath': str(job_path.parent / 'hybrid-batch-result.json')}
    return config


def run_batch(plan, *, final_reply=None):
    job_path, job, workspace, profile = _job()
    if not isinstance(plan, dict) or not isinstance(plan.get('hints', []), list):
        raise ValueError('Batch plan must be a JSON object with a hints array')
    selection = plan.get('document_hashes')
    known = {a['sha256'] for a in job['message'].get('attachments', [])}
    if selection is not None and (not isinstance(selection, list) or set(selection) - known):
        raise ValueError('Batch source selection must belong to the current verified intake')
    if selection is not None:
        plan = dict(plan, document_hashes=expand_source_selection(job['message'].get('attachments', []), selection))
    config = _config(job_path, job, workspace, profile, plan)
    if final_reply is not None:
        config['finalizeCorrespondence'] = True
        config['operatorReply'] = dict(final_reply, outcome='drafted',
                                       goal_document_requests=[], clarification_requests=[])
    path = job_path.parent / 'hybrid-workflow-config.json'
    _save(path, config)
    _save(job_path.parent / 'hybrid-plan.json', plan)
    with (job_path.parent / 'hybrid-batch-events.log').open('a') as out, \
            (job_path.parent / 'hybrid-batch-stderr.log').open('a') as err:
        completed = subprocess.run(['node', '--experimental-sqlite',
                                    str(ROOT / 'packages/tenant-workflows/run.mjs'), str(path)],
                                   stdout=out, stderr=err, timeout=1700, check=False)
    if completed.returncode:
        raise RuntimeError('Delegated batch failed; retained state and private logs remain available')
    result = json.loads(Path(config['outputPath']).read_text())
    if not result['execution']['complete']:
        raise RuntimeError('Delegated runner stopped before settlement: ' + str(result['execution'].get('stopped')))
    return result


def _page(rows, offset):
    expanded = []
    for index, row in enumerate(rows):
        text = json.dumps(row, ensure_ascii=False)
        if len(text.encode()) < 12000:
            expanded.append(row)
        else:
            parts = [text[i:i+900] for i in range(0, len(text), 900)]
            expanded.extend({'record': index, 'part': part, 'parts': len(parts), 'json_fragment': value}
                            for part, value in enumerate(parts))
    if offset < 0 or offset > len(expanded):
        raise ValueError('Invalid reader offset')
    selected = []
    next_offset = offset
    while next_offset < len(expanded):
        candidate = {'rows': selected + [expanded[next_offset]], 'next': next_offset + 1,
                     'total': len(expanded)}
        if len(json.dumps(candidate, ensure_ascii=False).encode()) > 15000:
            break
        selected.append(expanded[next_offset])
        next_offset += 1
    return {'rows': selected, 'next': next_offset if next_offset < len(expanded) else None,
            'total': len(expanded)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    run = sub.add_parser('run'); run.add_argument('plan', type=Path)
    status = sub.add_parser('status'); status.add_argument('--offset', type=int, default=0)
    brief = sub.add_parser('brief'); brief.add_argument('--offset', type=int, default=0)
    sources = sub.add_parser('sources'); sources.add_argument('--offset', type=int, default=0)
    inspect = sub.add_parser('inspect'); inspect.add_argument('key')
    inspect.add_argument('--section', choices=['overview', 'content', 'detail', 'sources'], default='overview')
    inspect.add_argument('--offset', type=int, default=0)
    inspect.add_argument('--field', action='append', help='Select an exact JSON Pointer, e.g. /content/statement; repeat for independent fields')
    for command in ['record', 'replay']:
        tool = sub.add_parser(command); tool.add_argument('input')
    args = parser.parse_args()
    job_path, job, workspace, profile = _job()
    if args.command == 'run':
        result = batch_brief(run_batch(json.loads(args.plan.read_text())))
    elif args.command == 'sources':
        result = _page([{'filename': a['filename'], 'sha256': a['sha256'],
                         'content_type': a.get('content_type'),
                         'archive_parent_sha256': a.get('archive_parent_sha256')}
                        for a in job['message'].get('attachments', [])], args.offset)
    elif args.command in {'status', 'brief'}:
        path = job_path.parent / 'hybrid-batch-result.json'
        if not path.exists():
            result = {'state': 'not_delegated', 'source_count': len(job['message'].get('attachments', [])),
                      'capabilities': ['routine invoices and POS', 'supported bank imports and reconciliation'],
                      'unsupported_treatments': ['margin VAT recording', 'vehicle inventory cost release'],
                      'instructions': 'Establish company/treatment context, then delegate supported work.'}
        else:
            batch = refresh_exception_worklist(json.loads(path.read_text()), _events(workspace))
            result = batch_brief(batch, args.offset)
    elif args.command == 'inspect':
        row = _resolve_event(workspace, args.key)
        content, detail = json.loads(row['content']), json.loads(row['detail'] or '{}')
        if args.field:
            selected = select_case_fields(content, detail, args.field)
            result = selected if len(json.dumps(selected, ensure_ascii=False).encode()) <= 6000 else _page([selected], args.offset)
        elif args.section == 'overview':
            result = {'key': args.key, 'event_id': row['id'], 'case_id': row['case_id'],
                      'kind': row['kind'], 'bucket': row['bucket'], 'reason': row['reason'],
                      'owner': detail.get('owner'), 'request': detail.get('request'),
                      'content_fields': {key: {'type': type(value).__name__,
                                              'items': len(value) if isinstance(value, (dict, list)) else None,
                                              'bytes': len(json.dumps(value, ensure_ascii=False).encode())}
                                         for key, value in content.items()},
                      'detail_fields': list(detail),
                      'content': content if len(json.dumps(content)) < 4000 else {'reader': 'content'},
                      'diagnostic': {key: value for key, value in detail.items()
                                     if len(json.dumps(value)) < 2500},
                      'sections': ['content', 'detail', 'sources'],
                      'read': 'Prefer --field /content/KEY or /detail/KEY before whole-section pages.'}
        elif args.section in ['content', 'detail']:
            result = _page([content if args.section == 'content' else detail], args.offset)
        else:
            path = job_path.parent / 'hybrid-batch-result.json'
            snapshot = json.loads(path.read_text())['snapshot']
            case = next((r for r in snapshot['blockedCases'] if r['eventId'] == row['id']), {})
            result = _page(case.get('sources', []), args.offset)
    else:
        if args.command == 'record':
            payload = json.loads(Path(args.input).read_text())
        else:
            payload = {'eventId': _resolve_event(workspace, args.input)['id']}
        config = _config(job_path, job, workspace, profile,
                         json.loads((job_path.parent / 'hybrid-plan.json').read_text()))
        request = job_path.parent / 'hybrid-operator-command.json'
        _save(request, {'command': args.command, 'config': config, 'payload': payload})
        completed = subprocess.run(['node', '--experimental-sqlite',
                                    str(ROOT / 'packages/tenant-workflows/operator_tool.mjs'), str(request)],
                                   capture_output=True, text=True, timeout=120, check=False)
        if completed.returncode:
            raise RuntimeError('Operator tool failed: ' + completed.stderr[-2000:])
        result = json.loads(completed.stdout)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
