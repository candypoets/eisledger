"""Report actual Sol use of retained invoice work; specialist tokens are excluded.

Reads frozen stage evidence only. No ledger mutation, model call or accounting
calculation. Native source totals are copied, and benchmark token/time differences
are statistics rather than accounting calculations.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text())


def command_items(path):
    seen = set()
    for line in path.read_text().splitlines():
        event = json.loads(line)
        item = event.get('item', {})
        if event.get('type') != 'item.completed' or item.get('type') != 'command_execution':
            continue
        if item.get('id') in seen:
            continue
        seen.add(item.get('id'))
        yield item


def native_invoices(value):
    accounts = {r['id']: r for r in value['accounts']}
    taxes = {r['id']: r for r in value['taxes']}
    result = []
    for move in value['moves']:
        if move['move_type'] not in {'in_invoice', 'out_invoice', 'in_refund', 'out_refund'}:
            continue
        lines = [r for r in value['lines'] if r['id'] in move['invoice_line_ids']]
        result.append({**{k: move[k] for k in ('ref', 'move_type', 'state', 'invoice_date',
            'amount_untaxed', 'amount_tax', 'amount_total')},
            'id': move['id'], 'lines': [{k: r[k] for k in ('name', 'quantity', 'price_unit', 'price_subtotal', 'price_total')} | {
                'account_code': accounts[r['account_id'][0]]['code'],
                'taxes': [{'id': t, 'metadata_in_snapshot': t in taxes,
                    **{k: taxes.get(t, {}).get(k) for k in ('name', 'description', 'amount', 'type_tax_use')}}
                          for t in r['tax_ids']]} for r in lines]})
    return sorted(result, key=lambda r: r['ref'])


def report(campaign):
    campaign = campaign.resolve()
    if campaign.parent != ROOT / 'runtime' or not campaign.name.startswith('jev-invoices-'):
        raise ValueError('Use a disposable campaign from this worktree')
    rows = []
    for route in ('hybrid', 'solo'):
        folder = campaign / 'grandroute' / route
        manifest = read(folder / 'manifest.json')
        if len(manifest['stages']) < 2 or manifest['stages'][1]['status'] != 'execution_completed':
            rows.append({'route': route, 'status': 'invoice_stage_not_completed',
                'last_stage': manifest['stages'][-1], 'sol_tokens': None,
                'usage_complete': False, 'invoices': None})
            continue
        stage = manifest['stages'][1]
        directory = folder / stage['job_directory']
        usage = read(directory / 'usage.json')
        items = list(command_items(directory / 'codex-account-events.jsonl'))
        commands = [i.get('command', '') for i in items]
        calls = Counter()
        for command in commands:
            for name in ('document', 'invoice', 'options', 'answer', 'defer', 'audit', 'status', 'resume'):
                if 'eisledger-jev ' + name + ' ' in command:
                    calls[name] += 1
        row = {'route': route, 'status': 'execution_completed', 'source_commit': read(campaign / 'campaign.json')['source_commit'],
            'elapsed_seconds': stage['elapsed_seconds'], 'sol_tokens': usage['known_usage'],
            'usage_complete': usage['usage_complete'], 'sol_image_views': usage.get('image_views'),
            'specialist_commands': dict(calls),
            'generic_apply_commands': sum('eisledger-odoo apply ' in c for c in commands),
            'source_text_commands': sum('pdftotext' in c or 'source-text' in c for c in commands),
            'command_bytes': sum(len(c.encode()) for c in commands),
            'tool_output_bytes': sum(len(i.get('aggregated_output', '').encode()) for i in items),
            'invoices': native_invoices(read(directory / 'after.json'))}
        if route == 'hybrid':
            originals = {a['stored_path'] for a in read(directory / 'job.json')['message']['attachments']}
            work = []
            for request_path in (folder / 'workspace/internal/jev-specialists').glob('*/request.json'):
                request = read(request_path)
                if not any(d['sourcePath'] in originals for d in request['documents']):
                    continue
                result = read(request_path.parent / 'result.json')
                work.append({'key': request_path.parent.name,
                    'extraction_attempts': len(list((request_path.parent / 'extraction').glob('attempt-*/input.json'))),
                    'continuations': len(list(request_path.parent.glob('continuation-[0-9]*.json'))),
                    'items': [{k: item[k] for k in ('reference', 'state', 'record_id', 'confidence', 'needs_attention') if k in item} | {
                        'lines': [{k: line[k] for k in ('line_index', 'account_id', 'tax_id', 'account_confidence',
                            'tax_confidence', 'reviewed_components', 'needs_attention') if k in line}
                            for line in item.get('assessment', {}).get('lines', [])],
                        'pending': [{k: b[k] for k in ('component', 'owner', 'reason') if k in b}
                                    for b in item.get('blockers', []) if b['state'] == 'pending']}
                        for item in result['items']]})
            row['retained_work'] = work
            audit_path = folder / 'workspace/internal' / stage['job_id'] / 'source-audit.json'
            if audit_path.exists():
                audit = read(audit_path)
                helper_hashes = []
                for item in items:
                    if 'eisledger-jev audit ' not in item.get('command', ''): continue
                    for line in item.get('aggregated_output', '').splitlines():
                        try: response = json.loads(line)
                        except ValueError: continue
                        if isinstance(response, dict) and response.get('audit', {}).get('sha256'):
                            helper_hashes.append(response['audit']['sha256'])
                import hashlib
                row['final_audit'] = {'matches_helper_hash': hashlib.sha256(audit_path.read_bytes()).hexdigest() in helper_hashes,
                    'path': str(audit_path.relative_to(campaign)),
                    'personal_reviewed_pages': [d.get('reviewed_pages', []) for d in audit['documents']],
                    'unreviewed_pages': [d.get('unreviewed_pages', []) for d in audit['documents']],
                    'qualification': 'Inspect trace for audit edits; helper execution alone does not establish payload-free completion.'}
        rows.append(row)
    def source_signature(row):
        return [{k: invoice[k] for k in ('ref', 'move_type', 'state', 'invoice_date',
            'amount_untaxed', 'amount_tax', 'amount_total')} for invoice in row['invoices']]
    return {'token_scope': 'Sol only; Jev/Gemini excluded', 'latency_scope': 'Includes specialists',
        'comparison_complete': all(r['status'] == 'execution_completed' for r in rows),
        'source_anchor_signatures_equal': (source_signature(rows[0]) == source_signature(rows[1]))
            if all(r['status'] == 'execution_completed' for r in rows) else None,
        'equivalence_limit': 'Equal source anchors do not prove identical account/tax treatments or precise exceptions. Review those separately.',
        'routes': rows}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('campaign', type=Path)
    args = parser.parse_args()
    value = report(args.campaign)
    from goal_parallel_workloads import save
    path = args.campaign / 'continuation-report.json'
    save(path, value)
    print(json.dumps({'report': str(path), 'source_anchor_signatures_equal': value['source_anchor_signatures_equal'],
        'comparison_complete': value['comparison_complete'],
        'routes': [{k: r[k] for k in ('route', 'status', 'elapsed_seconds', 'sol_tokens', 'usage_complete',
                   'sol_image_views', 'specialist_commands') if k in r} for r in value['routes']]}))
