"""Read-only engineering audit of scoped solo runs and post-model working drafts.

Source interpretations require a separate semantic review. This verifies retained
bytes, native readbacks, delivered drafts and telemetry; it calculates no accounts.
It is never mounted into the accounting worker or used to continue a model turn.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

from eisledger.filing_preparation import validated_preparations, verified_bytes
from goal_matched_benchmark import ROOT, client_for
from goal_parallel_workloads import save


def load(path):
    return json.loads(path.read_text())


def audit_stage(folder, stage):
    job = folder / stage['job_directory']
    result = load(job / 'result.json')
    frozen = job / 'frozen-evidence'
    index = load(frozen / 'index.json')
    checks = {'execution_completed': stage['status'] == 'execution_completed',
              'observed_bytes_preserved': not index['missing_or_changed']}
    for entry in index['copied']:
        path = (frozen / entry['path']).resolve()
        checks['retained:' + entry['path']] = (path.is_relative_to(frozen.resolve())
            and path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == entry['sha256'])
    saved_job = load(job / 'job.json')
    message = saved_job['message']
    source_audits = []
    for path in (frozen / 'internal').rglob('*.json'):
        value = load(path)
        if (isinstance(value, dict) and value.get('source_message_id') == message['message_id']
                and isinstance(value.get('documents'), list)):
            source_audits.append(value)
    document_judgments = []
    for source in message['attachments']:
        documents = [d for a in source_audits for d in a['documents']
                     if d.get('sha256') == source['sha256']]
        checks['source_assessed:' + source['filename']] = bool(documents)
        if documents:
            document = documents[-1]
            archive = document.get('archive_path')
            archive_path = (frozen / archive).resolve() if archive else None
            checks['source_archived:' + source['filename']] = bool(archive_path) and (
                archive_path.is_relative_to(frozen.resolve()) and archive_path.is_file()
                and hashlib.sha256(archive_path.read_bytes()).hexdigest() == source['sha256'])
            document_judgments.append(document)
    cases = []
    for case in validated_preparations(result):
        snapshots, artifacts, empty_warning = [], [], False
        for artifact in case.artifacts:
            raw = verified_bytes(frozen, artifact)
            artifacts.append({'path': artifact.path, 'sha256': artifact.sha256,
                              'content_type': artifact.content_type})
            if artifact.content_type == 'application/json':
                snapshots.append(json.loads(raw))
            elif artifact.content_type == 'application/pdf':
                checks['pdf:' + artifact.path] = raw.startswith(b'%PDF-')
                text = subprocess.check_output(['pdftotext', str(frozen / artifact.path), '-'], text=True)
                empty_warning |= 'Zero figures do not confirm no activity' in ' '.join(text.split())
        for snapshot in snapshots:
            if 'completeness' in snapshot:
                checks['provisional:' + str(case.date_from) + ':' + case.kind] = (
                    snapshot.get('completeness') == 'unassessed' and snapshot.get('filing_ready') is False)
            if snapshot.get('kind') == 'vat' and snapshot.get('posted_move_count') == 0:
                checks['empty_period_warning:' + str(case.date_from)] = empty_warning
        cases.append({'kind': case.kind, 'from': str(case.date_from), 'to': str(case.date_to),
                      'state': case.state, 'artifacts': artifacts, 'snapshots': snapshots})
    engine = 'claude' if (job/'claude-workflow.json').exists() else 'codex'
    commands = []
    events = job / (engine+'-events.jsonl')
    if engine == 'claude':
        from eisledger.claude_workflow import command_records
        commands = [{'command':r['command'], 'exit_code':r['exit_code'],
                     'output_bytes':len(r['aggregated_output'].encode()),
                     'is_error':r.get('is_error'), 'result_observed':r['result_observed']}
                    for r in command_records(events)]
    else:
        for line in events.read_text().splitlines():
            event = json.loads(line)
            item = event.get('item', {})
            if event.get('type') == 'item.completed' and item.get('type') == 'command_execution':
                commands.append({'command': item.get('command', ''), 'exit_code': item.get('exit_code'),
                                 'output_bytes': len(item.get('aggregated_output', '').encode())})
    report_calls = [c for c in commands if re.search(
        r'eisledger-odoo\s+(settle|annual-context|artifact-check|export-report)\b', c['command'])]
    checks['no_sol_report_calls'] = not report_calls
    return {'checks_passed': all(checks.values()), 'checks': checks, 'cases': cases,
            'source_judgments': document_judgments, 'reply': result['reply'],
            'summary': result['summary'], 'usage': load(job / 'usage.json'),
            'commands': commands, 'workflow': load(job / (engine+'-workflow.json')),
            'automatic_refresh': load(job / 'automatic-report-refresh.json'),
            'legacy_evaluator_errors': load(job / 'evidence-audit.json').get('errors', [])}


def audit_route(folder):
    manifest = load(folder / 'manifest.json')
    state = Path(manifest['state']).resolve()
    metadata = load(state / 'manifest.json')
    if (not state.is_relative_to(ROOT / 'runtime')
            or metadata['purpose'] != 'fresh disposable goal tests'):
        raise ValueError('Requires goal-owned disposable native state')
    stages = [audit_stage(folder, stage) for stage in manifest['stages']]
    client = client_for(state)
    def read(model, fields, domain=None):
        return client.execute_kw(model, 'search_read', [domain or []], {'fields': fields, 'order': 'id'})
    invoices = read('account.move', ['ref', 'move_type', 'state', 'invoice_date', 'date', 'partner_id',
        'amount_untaxed', 'amount_tax', 'amount_total', 'amount_residual', 'payment_state',
        'invoice_date_due', 'invoice_payment_term_id', 'lu_due_date_basis', 'lu_verified_due_date',
        'lu_source_due_date', 'lu_source_payment_term_id', 'lu_due_date_sources_json'],
        [['move_type', 'in', ['in_invoice', 'out_invoice', 'in_refund', 'out_refund']]])
    journals = read('account.journal', ['type', 'default_account_id'], [['type', 'in', ['bank', 'cash']]])
    accounts = read('account.account', ['code', 'name', 'account_type', 'lu_pcn_code', 'lu_default_pcn_code'],
        [['id', 'in', [j['default_account_id'][0] for j in journals if j['default_account_id']]]])
    return {'scenario': manifest['scenario'], 'execution_status': manifest['status'],
            'processing_elapsed_seconds': manifest['processing_elapsed_seconds'],
            'fixture_sha256': manifest['fixture_sha256'], 'model': manifest['model'],
            'reasoning_effort': manifest['reasoning_effort'], 'usage': load(folder / 'usage.json'),
            'technical_checks_passed': manifest['status'] == 'execution_completed' and all(s['checks_passed'] for s in stages),
            'stages': stages, 'invoices': invoices, 'bank_accounts': accounts,
            'final_native_snapshot': load(folder / manifest['stages'][-1]['job_directory'] / 'after.json'),
            'semantic_accounting_review_required': True,
            'boundary': 'Engineering readback only; unchanged native accounting/report outputs; no accounting arithmetic or model report review'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('campaign', type=Path)
    args = parser.parse_args()
    campaign = args.campaign.resolve()
    if not campaign.is_relative_to(ROOT / 'runtime'):
        raise ValueError('Requires goal-owned campaign')
    for manifest in campaign.glob('*/candidate/manifest.json'):
        result = audit_route(manifest.parent)
        save(manifest.parent / 'post-model-audit.json', result)
        print(json.dumps({'scenario': result['scenario'], 'technical_checks_passed': result['technical_checks_passed'],
                          'seconds': result['processing_elapsed_seconds'], 'usage': result['usage']['known_usage']}))


if __name__ == '__main__':
    main()
