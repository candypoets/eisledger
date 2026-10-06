"""Read-only regression audit of the completed two-email GrandRoute prefix.

Engineering harness only, never an accounting-agent report review. Comparisons
use source literals and native report controls; no accounting arithmetic.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

from eisledger.filing_preparation import validated_preparations, verified_bytes
from goal_matched_benchmark import ROOT, client_for
from solo_first_email_assertions import assess as source_assertions


INVOICES = {
    'AIK-2026-0410': ('03_Facture_Achat_Immeuble_Showroom.pdf', 'unknown', False),
    'NOT-2026-3391': ('04_Facture_Notaire_Frais_Droits_Enregistrement.pdf', 'unknown', False),
    'ASL-2026-1187': ('05_Facture_Achat_BMW_AutoStock.pdf', 'payment_term', '2026-05-18'),
    # Payment at delivery states an event, not a calendar deadline. No delivery
    # date is supplied; the invoice or later bank payment date cannot replace it.
    'GRM-2026-0031': ('14_Facture_Vente_BMW_B2B.pdf', 'unknown', False),
}
# Source-stated fixture values, never derived totals or operator hints.
SOURCE_LITERALS = {
    'AIK-2026-0410': ('2026-04-10', 385000, 0, 385000),
    'NOT-2026-3391': ('2026-04-12', 35350, 714, 36064),
    'ASL-2026-1187': ('2026-04-18', 18500, 3145, 21645),
    'GRM-2026-0031': ('2026-06-15', 21000, 3570, 24570),
}


def assess(campaign):
    campaign = campaign.resolve()
    if not campaign.is_relative_to(ROOT / 'runtime'):
        raise ValueError('Requires goal-owned benchmark state')
    folder = campaign / 'grandroute/candidate'
    manifest = json.loads((folder / 'manifest.json').read_text())
    if manifest['status'] != 'execution_completed' or len(manifest['stages']) != 2:
        raise ValueError('Requires the completed two-email prefix')
    state = Path(manifest['state']).resolve()
    metadata = json.loads((state / 'manifest.json').read_text())
    if not state.is_relative_to(ROOT / 'runtime') or metadata['purpose'] != 'fresh disposable goal tests':
        raise ValueError('Disposable native ownership proof missing')
    client = client_for(state)
    def read(model, domain, fields):
        return client.execute_kw(model, 'search_read', [domain], {'fields': fields, 'order': 'id'})
    invoices = read('account.move', [('move_type', 'in', ['in_invoice', 'out_invoice'])],
        ['ref', 'state', 'invoice_date_due', 'invoice_payment_term_id', 'lu_source_due_date',
         'lu_source_payment_term_id', 'lu_due_date_sources_json', 'lu_due_date_basis',
         'lu_verified_due_date', 'amount_residual', 'payment_state', 'invoice_date',
         'amount_untaxed', 'amount_tax', 'amount_total'])
    journals = read('account.journal', [('type', '=', 'bank')], ['default_account_id'])
    banks = read('account.account', [('id', 'in', [j['default_account_id'][0] for j in journals])],
                 ['code', 'lu_pcn_code', 'lu_default_pcn_code'])
    fixture = json.loads((campaign / 'sources/grandroute.json').read_text())
    hashes = {a['filename']: a['sha256'] for a in fixture['mails'][1]['attachments']}
    workspace = folder / 'workspace'
    checks = {'source_accounting': source_assertions(campaign)['assertions_passed']}
    for ref, (filename, basis, due) in INVOICES.items():
        matches = [row for row in invoices if row['ref'] == ref]
        checks[ref + ':unique_paid'] = len(matches) == 1 and matches[0]['state'] == 'posted' and matches[0]['amount_residual'] == 0 and matches[0]['payment_state'] == 'paid'
        if len(matches) != 1:
            checks[ref + ':deadline'] = False
            continue
        row = matches[0]
        checks[ref + ':source_literals'] = tuple(row[field] for field in
            ('invoice_date', 'amount_untaxed', 'amount_tax', 'amount_total')) == SOURCE_LITERALS[ref]
        checks[ref + ':deadline'] = row['lu_due_date_basis'] == basis and row['lu_verified_due_date'] == due
        if basis == 'unknown':
            checks[ref + ':no_invented_deadline_input'] = not row['lu_source_due_date'] and not row['lu_source_payment_term_id'] and not json.loads(row['lu_due_date_sources_json'])
        else:
            sources = json.loads(row['lu_due_date_sources_json'])
            checks[ref + ':source_bound'] = any(s['sha256'] == hashes[filename] for s in sources)
            for source in sources:
                path = (workspace / source['reference']).resolve()
                checks[ref + ':hash:' + source['reference']] = path.is_relative_to(workspace.resolve()) and path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == source['sha256']
    checks['default_bank_mapped'] = bool(banks) and all((b['lu_pcn_code'] or b['lu_default_pcn_code']) == '5131' for b in banks)
    checks['native_default_bank_role_mapping'] = bool(banks) and all(b['lu_default_pcn_code'] == '5131' for b in banks)
    result = json.loads((folder / manifest['stages'][-1]['job_directory'] / 'result.json').read_text())
    snapshots, artifacts = {}, []
    for case in validated_preparations(result):
        for artifact in case.artifacts:
            content = verified_bytes(workspace, artifact)
            artifacts.append({'path': artifact.path, 'sha256': artifact.sha256})
            if artifact.content_type == 'application/pdf':
                checks['pdf:' + artifact.path] = content.startswith(b'%PDF-')
            elif artifact.content_type == 'application/json':
                snapshot = json.loads(content)
                snapshots[case.kind + ':' + str(case.date_from)] = snapshot
    annual = [s for s in snapshots.values() if s['kind'] == 'year_end']
    checks['year_end_present'] = len(annual) == 1
    if len(annual) == 1:
        native = annual[0]['native_calculation']
        checks['bank_in_statutory_accounts'] = all(any(a.get('account_id') == b['id'] and a.get('pcn_code') == '5131' for a in native['accounts']) for b in banks)
        checks['source_statement_closing_balance'] = len(banks) == 1 and any(
            a.get('account_id') == banks[0]['id'] and a['current'] == '32410.76'
            for a in native['accounts'])
        checks['year_end_controls'] = not any(i['kind'] in {'pcn_classification_missing', 'classified_pcn_unbalanced', 'cross_statement_control_failed'} for i in native['issues'])
    commands = []
    for stage in manifest['stages']:
        for line in (folder / stage['job_directory'] / 'codex-events.jsonl').read_text().splitlines():
            event = json.loads(line)
            item = event.get('item', {})
            if event.get('type') == 'item.completed' and item.get('type') == 'command_execution':
                commands.append(item.get('command', ''))
    report_calls = [c for c in commands if re.search(r'eisledger-odoo\s+(settle|annual-context|artifact-check|export-report)\b', c)]
    checks['no_sol_report_calls'] = not report_calls
    return {'assertions_passed': all(checks.values()), 'checks': checks, 'invoices': invoices,
            'bank_accounts': banks, 'verified_artifacts': artifacts,
            'year_end_issues': annual[0]['native_calculation']['issues'] if len(annual) == 1 else None,
            'sol_report_calls': report_calls, 'snapshots': snapshots,
            'boundary': 'Read-only engineering audit; no report-review model pass or accounting calculations'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--campaign', type=Path, required=True)
    args = parser.parse_args()
    report = assess(args.campaign)
    target = args.campaign / 'metadata-assertions.json'
    target.write_text(json.dumps(report, indent=2))
    print(json.dumps({'assertions_passed': report['assertions_passed'], 'failed_checks': [k for k, v in report['checks'].items() if not v], 'audit': str(target)}))
    raise SystemExit(0 if report['assertions_passed'] else 1)
