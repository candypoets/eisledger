"""Explicit disposable Odoo integration for account context and native readback.

No client template, model call, financial calculation, or external act.
"""
import hashlib
import json
import time
from urllib.error import URLError

import docker

from goal_disposable_odoo import ROOT, start
from goal_matched_benchmark import client_for
from eisledger.odoo import OdooProvisioningError
from eisledger.workbench_recipes import compile_records


def main():
    state = start(ROOT)
    meta = json.loads((state / 'manifest.json').read_text())
    results = {}
    try:
        client = client_for(state)
        deadline = time.monotonic() + 60
        while True:
            try:
                client.authenticate()
                break
            except (ConnectionError, URLError, OdooProvisioningError):
                if time.monotonic() >= deadline:
                    raise
                time.sleep(.5)
        def rpc(model, method, args, kwargs=None):
            return client.execute_kw(model, method, args, kwargs or {})
        def search(model, domain, fields):
            return rpc(model, 'search_read', [domain], {'fields': fields, 'order': 'id'})
        model = 'eisledger.accounting.workbench'
        journals = search('account.journal', [('type', '=', 'bank')], ['name', 'default_account_id'])
        journal = journals[0]
        accounts = search('account.account', [('code', 'in', ['703001', '703300', '513100'])], ['code', 'account_type'])
        by_code = {r['code']: r['id'] for r in accounts}
        ids = list(by_code.values()) + [journal['default_account_id'][0]]
        context = rpc(model, 'inspect', [{'candidate_context': {'direction': 'sale', 'account_ids': ids,
                          'accounting_date': '2026-01-31'}, 'limit': 20}])['candidate_context']
        classified = {r['id']: r['pcn_resolution'] for r in context['accounts']['records']}
        assert classified[by_code['703001']]['state'] == 'missing'
        assert classified[by_code['703300']]['state'] == 'resolved'
        assert classified[journal['default_account_id'][0]]['resolved_code'] == '5131'
        assert context['bank_context']['journals'][0]['liquidity_account_id'] == journal['default_account_id'][0]
        results['native_pcn_and_journal_context'] = context
        raw = b'Disposable source: opening capital contribution EUR100 to chart cash account on 2026-01-01. Statement EUR100 to EUR75, movement -25 on 2026-01-15. Narration: Processor fees August.'
        (state / 'source.txt').write_bytes(raw)
        sources = [{'reference': 'source.txt', 'sha256': hashlib.sha256(raw).hexdigest()}]
        def apply(key, native_model, values, expected, actions=None, fields=None):
            children = {field: {'model': 'account.bank.statement.line' if native_model == 'account.bank.statement' else 'account.move.line',
                       'expected': [command[2] for command in commands], 'fields': []}
                       for field, commands in values.items() if field == 'line_ids'}
            ops = compile_records({'records': [{'key': key, 'sources': sources, 'model': native_model, 'ids': None,
                'values': values, 'actions': actions or [], 'expected': expected, 'fields': fields or [], 'children': children}]})
            return rpc(model, 'apply', [ops])['receipts'][0]
        narration = apply('html-ok', 'account.move', {'move_type': 'entry', 'narration': 'Processor fees August'},
                          {'narration': 'Processor fees August'})
        assert narration['state'] == 'verified', narration
        comparison = narration['field_comparisons'][0]
        assert comparison['wanted'] == 'Processor fees August' and comparison['normalized_actual'] == comparison['normalized_wanted']
        mismatch = apply('html-mismatch', 'account.move', {'move_type': 'entry', 'narration': 'Different source text'},
                         {'narration': 'Processor fees August'})
        assert mismatch['state'] == 'blocked' and mismatch['outcome'] == 'rolled_back'
        assert mismatch['verification_observations_before_rollback']['comparisons'][0]['equal'] is False
        results['html_comparisons'] = [narration, mismatch]
        equity = search('account.account', [('account_type', '=', 'equity')], ['code'])[0]['id']
        opening = apply('opening', 'account.move', {'move_type': 'entry', 'date': '2026-01-01', 'line_ids': [
            [0, 0, {'account_id': by_code['513100'], 'debit': 100, 'credit': 0, 'name': 'Opening cash'}],
            [0, 0, {'account_id': equity, 'debit': 0, 'credit': 100, 'name': 'Capital'}]]},
            {'state': 'posted'}, ['action_post'])
        assert opening['state'] == 'verified', opening
        context = rpc(model, 'inspect', [{'accounting_date': '2026-01-31', 'limit': 20}])['bank_context']
        assert any(r['account_id'][0] == by_code['513100'] and r['balance'] == 100
                   for r in context['balances_outside_displayed_journal_accounts'])
        old = rpc(model, 'inspect', [{'accounting_date': '2025-12-31', 'limit': 20}])['bank_context']
        assert not old['balances_outside_displayed_journal_accounts']
        results['opening_context'] = context
        statement = apply('atomic-statement', 'account.bank.statement', {'name': 'January source statement',
            'balance_start': 100, 'balance_end_real': 75, 'line_ids': [[0, 0, {
                'journal_id': journal['id'], 'date': '2026-01-15', 'amount': -25, 'payment_ref': 'Source fee'}]]},
            {'name': 'January source statement', 'balance_start': 100, 'balance_end_real': 75,
             'date': '2026-01-15'}, fields=['line_ids'])
        assert statement['state'] == 'verified', statement
        results['atomic_statement'] = statement
        (state / 'context-regression.json').write_text(json.dumps(results, indent=2))
        print(json.dumps({'state': str(state), 'checks': list(results), 'passed': True}), flush=True)
    finally:
        for name in ('odoo', 'postgres'):
            container = docker.from_env().containers.get(meta[name])
            assert container.labels.get('eisledger.goal.disposable') == meta['prefix']
            container.stop(timeout=15)


if __name__ == '__main__':
    main()
