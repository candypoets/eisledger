"""Explicit native report regression; requires a freshly provisioned disposable DB.

Never runs from pytest, connects to client databases, or deploys application images.
The state must come from goal_disposable_odoo.py --start in this worktree.
"""
import argparse
import json
from pathlib import Path

import docker

ROOT = Path(__file__).resolve().parents[1]


def run(state):
    state = state.resolve()
    if not state.is_relative_to(ROOT / 'runtime'):
        raise ValueError('Requires goal-owned runtime state')
    manifest = json.loads((state / 'manifest.json').read_text())
    if manifest['purpose'] != 'fresh disposable goal tests':
        raise ValueError('Fresh disposable ownership proof required')
    client = docker.from_env()
    server = client.containers.get(manifest['odoo'])
    if server.labels.get('eisledger.goal.disposable') != manifest['prefix']:
        raise ValueError('Disposable container ownership mismatch')
    password = json.loads((state / 'private.json').read_text())['password']
    command = ['odoo', '--db_host=' + manifest['postgres'], '--db_user=odoo',
        '--db_password=' + password, '-d', manifest['database'], '--without-demo=all',
        '--addons-path=/goal-addons,/usr/lib/python3/dist-packages/odoo/addons',
        '--data-dir=/var/lib/odoo', '--no-http', '--stop-after-init', '--test-enable',
        '--test-tags=/l10n_lu_ecdf_base:TestAccountingMetadata,/l10n_lu_ecdf:TestPurchaseReporting,/l10n_lu_ecdf_annual_accounts:TestAnnualProfile,/l10n_lu_ecdf_annual_accounts:TestBaseAlignment',
        '-u', 'l10n_lu_ecdf_base,l10n_lu_ecdf,l10n_lu_ecdf_annual_accounts', '--log-level=test']
    server.stop(timeout=20)
    runner = None
    try:
        runner = client.containers.run(manifest['image'], command,
            name=manifest['prefix'] + '-report-tests', network=manifest['network'],
            volumes={str(ROOT / 'odoo_addons'): {'bind': '/goal-addons', 'mode': 'ro'},
                     str(state / 'seed.json'): {'bind': '/run/goal-seed.json', 'mode': 'ro'}},
            environment={'EISLEDGER_TENANT_CONFIG': '/run/goal-seed.json'},
            labels={'eisledger.goal.disposable': manifest['prefix']}, entrypoint=[], detach=True)
        status = runner.wait(timeout=600)['StatusCode']
        log = runner.logs()
        (state / 'report-tests.log').write_bytes(log)
        print(json.dumps({'state': str(state), 'exit_code': status,
                          'log': str(state / 'report-tests.log')}), flush=True)
        if status:
            raise RuntimeError('Native report regression failed; inspect retained log')
    finally:
        if runner is not None:
            runner.remove(force=True)
        server.start()
        server.reload()
        manifest['port'] = int(server.attrs['NetworkSettings']['Ports']['8069/tcp'][0]['HostPort'])
        (state / 'manifest.json').write_text(json.dumps(manifest, indent=2))


def delivery(state):
    """Real native PDF generation and exact-byte delivery, with no model session."""
    import time
    from eisledger.odoo import OdooClient, OdooCredentials, OdooProvisioningError
    from eisledger.report_refresh import refresh_reports
    from eisledger.filing_preparation import validated_preparations, verified_bytes
    state = state.resolve()
    manifest = json.loads((state / 'manifest.json').read_text())
    seed = json.loads((state / 'seed.json').read_text())
    client = OdooClient(OdooCredentials(seed['tenant_id'], 'http://127.0.0.1:' + str(manifest['port']),
        seed['database'], seed['username'], seed['password']), timeout=240)
    def rpc(model, method, args, kwargs=None):
        return client.execute_kw(model, method, args, kwargs or {})
    for attempt in range(30):
        try:
            accounts = rpc('account.account', 'search_read', [[('code', 'in', ['606100', '221100'])]],
                {'fields': ['code', 'account_type']})
            break
        except (OdooProvisioningError, ConnectionError, TimeoutError):
            if attempt == 29: raise
            time.sleep(1)
    by_code = {row['code']: row['id'] for row in accounts}
    company = rpc('res.company', 'search', [[]])[0]
    rpc('res.company', 'write', [[company], {'l10n_lu_vat_filing_regime': 'quarterly'}])
    if '221100' not in by_code:
        by_code['221100'] = rpc('account.account', 'create', [{'company_id': company,
            'code': '221100', 'account_type': 'asset_fixed', 'name': 'SYNTHETIC capital expenditure'}])
    rpc('account.account', 'write', [[by_code['606100']],
        {'lu_annual_vat_fields': '155', 'lu_vat_purchase_category': 'stocks'}])
    rpc('account.account', 'write', [[by_code['221100']], {'lu_vat_purchase_category': 'fixed_assets'}])
    taxes = rpc('account.tax', 'search_read', [[('type_tax_use', '=', 'purchase'), ('name', '=', '17% G')]], {'fields': ['name']})
    tax = taxes[0]['id']
    partner = rpc('res.partner', 'create', [{'name': 'SYNTHETIC report delivery supplier'}])
    bill = rpc('account.move', 'create', [{'move_type': 'in_invoice', 'partner_id': partner,
        'invoice_date': '2026-02-10', 'date': '2026-02-10', 'ref': 'SYNTHETIC report delivery',
        'invoice_line_ids': [(0, 0, {'name': 'SYNTHETIC source merchandise', 'quantity': 1,
            'price_unit': 18500, 'account_id': by_code['606100'], 'tax_ids': [(6, 0, [tax])]}),
            (0, 0, {'name': 'SYNTHETIC source capital expenditure', 'quantity': 1,
            'price_unit': 4200, 'account_id': by_code['221100'], 'tax_ids': [(6, 0, [tax])]})]}])
    rpc('account.move', 'action_post', [[bill]])
    posted = rpc('account.move', 'read', [[bill], ['amount_total', 'amount_tax', 'state']])[0]
    assert posted['state'] == 'posted' and posted['amount_total'] == 26559 and posted['amount_tax'] == 3859
    workspace = state / 'delivery-workspace'
    workspace.mkdir(mode=0o700)
    result = {'filing_preparations': []}
    refreshed, issues = refresh_reports(client, workspace, 'synthetic-native-delivery', result)
    assert not issues and refreshed['state'] == 'refreshed' and refreshed['model_review_requested'] is False
    cases = validated_preparations(result)
    pdfs = [artifact for case in cases for artifact in case.artifacts if artifact.content_type == 'application/pdf']
    assert len(pdfs) >= 3
    assert all(verified_bytes(workspace, artifact).startswith(b'%PDF-') for artifact in pdfs)
    assert {case.kind for case in cases} == {'tva_periodic', 'tva_annual', 'year_end'}
    q3 = next(case for case in cases if case.kind == 'tva_periodic' and case.date_from == '2026-07-01')
    original = next(artifact for artifact in q3.artifacts if artifact.content_type == 'application/json')
    snapshot = json.loads(verified_bytes(workspace, original))
    assert snapshot['posted_move_count'] == 0 and snapshot['completeness'] == 'unassessed'
    assert snapshot['filing_ready'] is False
    assert all(check.status == 'unknown' for check in q3.checks if check.code in {'records_complete', 'scope_confirmed', 'reconciled'})
    q3_pdf = next(artifact for artifact in q3.artifacts if artifact.content_type == 'application/pdf')
    import subprocess
    pdf_text = subprocess.run(['pdftotext', '-', '-'], input=verified_bytes(workspace, q3_pdf),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True).stdout
    assert b'Zero figures do not confirm no activity' in b' '.join(pdf_text.split())
    (state / 'report-delivery-result.json').write_text(json.dumps(result, indent=2))
    print(json.dumps({'native_posting': posted, 'generated_draft_cases': len(cases),
        'verified_native_pdfs': len(pdfs), 'model_calls': 0, 'export_errors': refreshed['export_errors']}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', type=Path, required=True)
    parser.add_argument('--delivery', action='store_true', help='Also post synthetic inputs and verify real PDF delivery')
    args = parser.parse_args()
    run(args.state)
    if args.delivery:
        delivery(args.state)
