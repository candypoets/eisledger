"""Explicit fresh disposable integration test for non-JSON operator commands.

No client database, model call, deployment, independent accounting arithmetic or
external act. Source amounts are fixture literals; all outcomes are native.
"""
import hashlib
import json
from pathlib import Path
import time
from urllib.error import URLError

import docker

from goal_disposable_odoo import ROOT, start
from goal_matched_benchmark import client_for
from goal_native_regression import run as existing_regression
from eisledger.accounting_workbench import MODEL, deliver_settlement
from eisledger.workbench_artifacts import save_private
from eisledger.workbench_commands import WorkCommandError, run_commands
from eisledger.workbench_decisions import prepare, compose
from eisledger.source_identifiers import snapshot_sources, save_catalog
from eisledger.odoo import OdooProvisioningError


def main():
    state = start(ROOT)
    meta = json.loads((state / 'manifest.json').read_text())
    try:
        client = client_for(state)
        # Port assignment precedes Odoo HTTP readiness. Retry authentication
        # transport only; no accounting input/mutation has been dispatched.
        deadline = time.monotonic() + 60
        while True:
            try:
                client.authenticate()
                break
            except (ConnectionError, URLError, OdooProvisioningError) as error:
                if isinstance(error, OdooProvisioningError) and not str(error).startswith('Odoo HTTP connection failed:'):
                    raise
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.5)
        existing_regression(state, bank_batch=True, monetary_readback=True)
        def rpc(model, method, args, kwargs=None):
            return client.execute_kw(model, method, args, kwargs or {})
        def search(model, domain, fields):
            return rpc(model, 'search_read', [domain], {'fields': fields, 'order': 'id'})
        company = search('res.company', [], ['currency_id'])[0]
        tax = search('account.tax', [('name', '=', '17% G'), ('type_tax_use', '=', 'purchase')], ['name'])[0]['id']
        expense = next(r['id'] for r in search('account.account', [], ['code', 'account_type'])
                       if r['account_type'] == 'expense' and r['code'].startswith('61'))
        bank = search('account.journal', [('type', '=', 'bank')], ['name'])[0]['id']
        partner = search('res.partner', [('name', '=', 'Source Party 2')], ['name'])[0]['id']
        (state / 'inbox').mkdir(exist_ok=True)
        source = state / 'inbox/commands-source.txt'
        source.write_text('DISPOSABLE TEST ONLY. Additional supplier invoice COMMAND-001 dated 2026-08-15, '
            'recognition 2026-08-15; exact one service line quantity1 unit price100, printed net100 VAT17 gross117. '
            'Exact bank payment 2026-08-15 amount -117 for COMMAND-001 to Source Party 2. '
            'No external authority. Native configured chart/tax/currency apply.\n')
        job = state / 'commands-job'
        job.mkdir()
        (job / 'document-extraction.json').write_text(json.dumps({'attachments': [{
            'source_path': 'inbox/commands-source.txt', 'sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
            'page_count':1, 'status':'processed', 'embedded_text_path':'commands.txt'}]}))
        (job / 'document-extraction').mkdir()
        (job / 'document-extraction/commands.txt').write_bytes(source.read_bytes())
        (job / 'job.json').write_text(json.dumps({'message':{'message_id':'<disposable-commands-regression>'}}))
        save_catalog(snapshot_sources(job / 'document-extraction.json', state), job)
        def work(text, role):
            return run_commands(text.encode(), job, state, 'internal/commands-' + role, lambda: client, lambda v: v)
        result = work(f'invoice commands:invoice-v1 --source 1 --type in_invoice --partner {partner} '
            f'--currency {company["currency_id"][0]} --invoice-date 2026-08-15 --date 2026-08-15 '
            f'--ref COMMAND-001 --post --total 117 --tax-total 17 --untaxed 100\n'
            f'line --name "Exact source service" --qty 1 --price 100 --account {expense} --tax {tax}\n', 'invoice')
        saved = json.loads((state / result['saved']['path']).read_text())
        invoice = saved['receipts'][0]['results']['record']
        assert saved['receipts'][0]['state'] == 'verified'
        rows = rpc('account.move', 'read', [[invoice], ['ref', 'state', 'amount_untaxed', 'amount_tax', 'amount_total', 'payment_state']])
        assert rows[0]['ref'] == 'COMMAND-001' and rows[0]['state'] == 'posted'
        assert (rows[0]['amount_untaxed'], rows[0]['amount_tax'], rows[0]['amount_total']) == (100, 17, 117)
        payment = work(f'record commands:bank-v1 --source 1 --model account.bank.statement.line --create '
            f'--text date 2026-08-15 --text payment_ref COMMAND-001 --number amount -117 '
            f'--id journal_id {bank} --id partner_id {partner} --read move_id\n', 'bank')
        native = json.loads((state / payment['saved']['path']).read_text())['receipts'][0]
        assert native['state'] == 'verified'
        bank_id = native['results']['record']
        move_id = native['readbacks'][0]['records'][0]['move_id'][0]
        items = search('account.move.line', [('move_id', '=', invoice), ('display_type', '=', 'payment_term')], ['account_id'])
        assert len(items) == 1
        suspense = search('account.move.line', [('move_id', '=', move_id), ('debit', '>', 0)], ['account_id'])
        assert len(suspense) == 1
        outcome = work(f'match commands:match-v1 --source 1 --bank {bank_id} --counterpart {suspense[0]["id"]} '
            f'--items {items[0]["id"]} --account {items[0]["account_id"][0]} --partner {partner} --full\n', 'match')
        assert outcome['receipt_states'] == [{'key': 'commands:match-v1', 'state': 'verified'}]
        paid = rpc('account.move', 'read', [[invoice], ['amount_residual', 'payment_state']])[0]
        assert paid['amount_residual'] == 0 and paid['payment_state'] == 'paid'
        assert rpc('account.bank.statement.line', 'read', [[bank_id], ['is_reconciled', 'amount']])[0] == {
            'id': bank_id, 'is_reconciled': True, 'amount': -117}
        links = search('account.partial.reconcile', ['|', ('debit_move_id', '=', suspense[0]['id']),
                       ('credit_move_id', '=', suspense[0]['id'])], ['debit_move_id', 'credit_move_id'])
        assert len(links) == 1 and items[0]['id'] in [links[0]['debit_move_id'][0], links[0]['credit_move_id'][0]]
        recovered = rpc(MODEL, 'status', [], {'keys': ['commands:invoice-v1']})['operations'][0]['receipt']
        assert recovered['state'] == 'verified' and recovered['results']['record'] == invoice
        count_before = rpc('account.move', 'search_count', [[]])
        try:
            work('record invalid --source 1 --model res.partner --create --number x 1+2', 'invalid')
        except WorkCommandError:
            pass
        else:
            raise AssertionError('Expected local failure')
        assert rpc('account.move', 'search_count', [[]]) == count_before
        failed = json.loads((state / 'internal/commands-invalid/failure.json').read_text())
        assert failed['ledger_dispatch'] == 'not_called'
        first = deliver_settlement(client, rpc(MODEL, 'settle', []), state)
        save_private(state, 'internal/commands-settlement.json', first)
        second = deliver_settlement(client, rpc(MODEL, 'settle', []), state)
        assert [(r['kind'], r['record_id'], r.get('version_id')) for r in first['reports']] == [
            (r['kind'], r['record_id'], r.get('version_id')) for r in second['reports']]
        assert all(not r.get('recomputed') for r in second['reports'])
        bundle = prepare(job, state, 'internal/commands-settlement.json',
            ['internal/commands-invoice/receipts.json','internal/commands-bank/receipts.json','internal/commands-match/receipts.json'],
            'internal/commands-completion-input')
        (state / 'internal/commands-reply.txt').write_text('Disposable native work retained for review. No external filing or payment.\n')
        commands = ["document 1 --archive purchase_invoices/2026 --disposition processed --assessment 'Native source invoice posted, payment matched and read back against exact source literals' --pages 1",
            "review 'Source reviewed; native artifact field/layout evidence retained by the regression. No visual or expert review claimed'",
            "status bookkeeping_in_progress", "action 'Native invoice, bank link, fixed-point settlement and artifacts verified'",
            "reply --subject 'Disposable regression' --body internal/commands-reply.txt"]
        for key in bundle['native_blockers']:
            commands.append(f"native {key} --owner internal_configuration --message 'Actual disposable native blocker retained; no filing readiness asserted'")
        for key in bundle['scopes']:
            commands.append(f"scope {key} --state preparing --assessment 'Native draft/artifacts retained with actual blockers; readiness checks await operator review'")
        finish = compose(job, state, bundle['bundle']['path'], ('\n'.join(commands)+'\n').encode(),
            'internal/commands-completion')
        assert finish['valid'] and finish['scopes'] == len(first['reports'])
        final = json.loads((state / finish['handoff']['result_path']).read_text())
        assert sum(len(c['artifacts']) for c in final['filing_preparations']) == sum(len(r.get('delivered_artifacts', [])) for r in first['reports'])
        assert all(c['status'] == 'unknown' for case in final['filing_preparations'] for c in case['checks'])
        summary = {'status': 'passed', 'state': str(state), 'invoice_id': invoice, 'bank_id': bank_id,
            'native_partial_links': len(links), 'native_readback_and_sources': True, 'invalid_zero_rpc': True,
            'settlement_fixed_point': True, 'report_drafts': len(first['reports']),
            'artifact_count': sum(len(r.get('delivered_artifacts', [])) for r in first['reports']),
            'text_completion_all_scopes_and_artifacts': True, 'completion_handoff':finish['handoff'],
            'model_speed_saving': 'not_measured'}
        save_private(state, 'internal/commands-regression.json', summary)
        print(json.dumps(summary), flush=True)
    finally:
        # Exact new ownership, preserve all state and logs; no other worktrees.
        engine = docker.from_env()
        for name in (meta.get('odoo'), meta.get('postgres')):
            if name:
                container = engine.containers.get(name)
                if container.labels.get('eisledger.goal.disposable') != state.name:
                    raise ValueError('Disposable ownership mismatch; refusing stop')
                container.stop(timeout=10)


if __name__ == '__main__':
    main()
