"""Native readback/recovery/settlement regression on a goal-owned disposable DB."""
import argparse
import hashlib
import json
from pathlib import Path
from eisledger.odoo import OdooClient, OdooCredentials
from eisledger.accounting_workbench import deliver_settlement

MODEL = 'eisledger.accounting.workbench'


def run(state, bank_batch=False, monetary_readback=False):
    state = state.resolve()
    if not state.is_relative_to(Path(__file__).resolve().parents[1] / 'runtime'):
        raise ValueError('Requires state inside goal runtime')
    meta = json.loads((state / 'manifest.json').read_text())
    if meta['purpose'] != 'fresh disposable goal tests':
        raise ValueError('Disposable ownership proof missing')
    seed = json.loads((state / 'seed.json').read_text())
    client = OdooClient(OdooCredentials(seed['tenant_id'], 'http://127.0.0.1:' + str(meta['port']),
                      seed['database'], seed['username'], seed['password']), timeout=120)
    def rpc(model, method, args, kwargs=None):
        return client.execute_kw(model, method, args, kwargs or {})
    def read(model, ids, fields):
        return rpc(model, 'read', [ids, fields])
    def search(model, domain, fields):
        return rpc(model, 'search_read', [domain], {'fields': fields, 'order': 'id'})
    def step(id, model, method, args, kwargs=None):
        return dict(id=id, model=model, method=method, args=args, kwargs=kwargs or {})
    def check(model, ids, fields, expected):
        return dict(model=model, ids=ids, fields=fields, expected=expected)
    company = search('res.company', [], ['name'])[0]['id']
    source = state / 'native-source.txt'
    source.write_text('TEST: fiscal year ends 30 June; VAT quarterly accrual; no employees; small entity.\n'
        'Invoices 2025-12-10 sale net100 tax17 total117; 2026-02-10 purchase net200 tax34 total234; '
        '2026-04-10 sale net300 tax51 total351; 2026-07-10 sale net400 tax68 total468.\n'
        'Bank movements match each exact invoice reference. An unrelated source is ambiguous; do not post it.\n')
    if monetary_readback:
        with source.open('a') as stream:
            stream.write('TEST ONLY: deliberately wrong verification values 117.22 and 117.004 must roll back any attempted contact-name change. Original invoice total stays source-stated117.\n')
    sources = [{'reference': str(source.relative_to(state) if bank_batch else source),
                'sha256': hashlib.sha256(source.read_bytes()).hexdigest()}]
    def apply(key, steps, verify):
        op = dict(key=key, sources=sources, steps=steps, verify=verify)
        result = rpc(MODEL, 'apply', [[op]])['receipts'][0]
        if result['state'] != 'verified':
            raise AssertionError(json.dumps(result))
        again = rpc(MODEL, 'apply', [[op]])['receipts'][0]
        assert again['reused'] and again['readbacks'] == result['readbacks']
        return result
    config = {'fiscalyear_last_day': 30, 'fiscalyear_last_month': '6', 'l10n_lu_vat_filing_regime': 'quarterly',
              'l10n_lu_ecdf_matricule': '20250000001', 'company_registry': 'B123456', 'vat': 'LU12345678'}
    apply('regression:company', [step('config', 'res.company', 'write', [[company], config],
          {'context': {'no_vat_validation': True}})], [check('res.company', [company], list(config), config)])
    rpc('ir.config_parameter', 'set_param', ['l10n_lu_ecdf.allocator_mode', 'local_test'])
    tax = {kind: search('account.tax', [('name', '=', '17% S' if kind == 'sale' else '17% G'), ('type_tax_use', '=', kind)], ['name'])[0]['id'] for kind in ('sale', 'purchase')}
    accounts = search('account.account', [], ['code', 'account_type'])
    revenue = next(r['id'] for r in accounts if r['account_type'] == 'income' and r['code'].startswith('70'))
    expense = next(r['id'] for r in accounts if r['account_type'] == 'expense' and r['code'].startswith('61'))
    journals = search('account.journal', [], ['type', 'suspense_account_id', 'default_account_id'])
    bank = next(r for r in journals if r['type'] == 'bank')
    moves = []
    selected_matches = []
    for i, (day, kind, price, total) in enumerate([
        ('2025-12-10', 'sale', 100, 117), ('2026-02-10', 'purchase', 200, 234),
        ('2026-04-10', 'sale', 300, 351), ('2026-07-10', 'sale', 400, 468)]):
        ref = 'GOAL-000' + str(i + 1)
        result = apply('regression:invoice:' + ref + ':transport-v2', [
            step('partner', 'res.partner', 'create', [{'name': 'Source Party ' + str(i + 1)}]),
            step('invoice', 'account.move', 'create', [{'move_type': 'out_invoice' if kind == 'sale' else 'in_invoice',
                'ref': ref, 'partner_id': {'$ref': 'partner'}, 'invoice_date': day, 'date': day,
                'invoice_line_ids': [[0, 0, {'name': 'Source evidenced ordinary service', 'quantity': 1, 'price_unit': price,
                'account_id': revenue if kind == 'sale' else expense, 'tax_ids': [[6, 0, [tax[kind]]]]}]]}]),
            step('post', 'account.move', 'action_post', [[{'$ref': 'invoice'}]])],
            [check('account.move', [{'$ref': 'invoice'}], ['ref', 'state', 'amount_total', 'date', 'partner_id'],
                {'ref': ref, 'state': 'posted', 'amount_total': total, 'date': day, 'partner_id': {'$ref': 'partner'}})])
        move, partner = result['results']['invoice'], result['results']['partner']
        if monetary_readback:
            comparisons=result['monetary_comparisons']
            assert any(c['field']=='amount_total' and c['equal'] and c['source_precision_valid']
                       and c['method']=='native_currency_compare_amounts' for c in comparisons)
        native_lines = search('account.move.line', [('move_id', '=', move), ('display_type', '=', 'payment_term')], ['account_id'])
        assert len(native_lines) == 1
        item = native_lines[0]
        bank_result = apply('regression:bank:' + ref, [step('bank', 'account.bank.statement.line', 'create', [{
            'date': day, 'payment_ref': ref, 'amount': total if kind == 'sale' else -234,
            'journal_id': bank['id'], 'partner_id': partner}])],
            [check('account.bank.statement.line', [{'$ref': 'bank'}], ['payment_ref', 'amount', 'move_id'], {'payment_ref': ref})])
        bank_id = bank_result['results']['bank']
        bank_move = read('account.bank.statement.line', [bank_id], ['move_id'])[0]['move_id'][0]
        prior_match = rpc(MODEL, 'status', [], {'keys': ['regression:match:' + ref]})['operations']
        if prior_match and prior_match[0]['state'] == 'verified':
            assert read('account.move', [move], ['payment_state'])[0]['payment_state'] == 'paid'
            assert read('account.bank.statement.line', [bank_id], ['is_reconciled'])[0]['is_reconciled']
            moves.append(move)
            continue
        counterpart = search('account.move.line', [('move_id', '=', bank_move), ('account_id', '=', bank['suspense_account_id'][0])], ['account_id'])
        assert len(counterpart) == 1
        if bank_batch:
            selected_matches.append({'key':'regression:match:' + ref,'sources':sources,
                'bank_id':bank_id,'counterpart_id':counterpart[0]['id'],'item_ids':[item['id']],
                'account_id':item['account_id'][0],'partner_id':partner,'require_full':True})
            moves.append(move)
            continue
        apply('regression:match:' + ref, [
            step('account', 'account.move.line', 'write', [[counterpart[0]['id']], {'account_id': item['account_id'][0], 'partner_id': partner}]),
            step('match', 'account.move.line', 'reconcile', [[item['id'], counterpart[0]['id']]])],
            [check('account.move', [move], ['payment_state', 'amount_residual'], {'payment_state': 'paid', 'amount_residual': 0}),
             check('account.bank.statement.line', [bank_id], ['is_reconciled'], {'is_reconciled': True})])
        moves.append(move)
    if bank_batch and selected_matches:
        from eisledger.jev_helpers import match_banks
        from eisledger.workbench_artifacts import save_private
        batch = match_banks(client, {'matches':selected_matches}, state,
            lambda index,item:save_private(state,f'internal/bank-match-{index}.json',item))
        save_private(state,'internal/bank-match-receipts.json',batch)
        assert len(batch['receipts']) == 4 and all(r['state']=='verified' for r in batch['receipts'])
        for match in selected_matches:
            assert read('account.bank.statement.line',[match['bank_id']],['is_reconciled'])[0]['is_reconciled']
            assert read('account.move.line',match['item_ids'],['amount_residual'])[0]['amount_residual']==0
            links = search('account.partial.reconcile',
                ['|','&',('debit_move_id','=',match['counterpart_id']),('credit_move_id','in',match['item_ids']),
                 '&',('credit_move_id','=',match['counterpart_id']),('debit_move_id','in',match['item_ids'])],
                ['debit_move_id','credit_move_id','amount'])
            assert len(links)==1
        # A recovery reads the same receipts/current native outcomes, no replay.
        recovered = match_banks(client,{'matches':selected_matches},state)
        assert all(item['outcome']['status']=='existing_full_reconciliation' for item in recovered['items'])
    first = rpc(MODEL, 'settle', [])
    # Company/employee/source confirmations are facts, not calculation prerequisites.
    annual = search('lu.annual.accounts', [], ['period_start', 'period_end'])
    assert {(r['period_start'], r['period_end']) for r in annual} == {('2025-07-01', '2026-06-30'), ('2026-07-01', '2027-06-30')}
    for r in annual:
        apply('regression:annual-inputs:' + str(r['id']), [step('inputs', 'lu.annual.accounts', 'write', [[r['id']], {
            'average_staff': 0, 'average_staff_confirmed': True, 'small_entity_confirmed': True,
            'xml_source_evidence_json': json.dumps(sources)}])],
            [check('lu.annual.accounts', [r['id']], ['average_staff_confirmed', 'small_entity_confirmed'],
              {'average_staff_confirmed': True, 'small_entity_confirmed': True})])
    bank_mapping = {r['code']: '5131' for r in accounts if r['id'] == bank['default_account_id'][0]}
    for r in annual:
        apply('regression:annual-bank-mapping:' + str(r['id']), [step('mapping', 'lu.annual.accounts', 'write', [[r['id']], {
            'pcn_account_mapping_json': json.dumps(bank_mapping)}])],
            [check('lu.annual.accounts', [r['id']], ['pcn_account_mapping_json'], {'pcn_account_mapping_json': json.dumps(bank_mapping)})])
    second = rpc(MODEL, 'settle', [])
    (state / 'settlement.json').write_text(json.dumps(second, indent=2))
    annual_vat = [r for r in second['reports'] if r['kind']=='annual_vat']
    assert {r['scope']['year'] for r in annual_vat}=={2025,2026}
    assert all(r['model']=='lu.annual.vat.declaration' for r in annual_vat)
    for report in annual_vat:
        native=read(report['model'],[report['record_id']],['source_mode','year','ledger_snapshot_json','exceptions_json'])[0]
        assert native['source_mode']=='ledger' and native['year']==report['scope']['year']
        assert native['ledger_snapshot_json']  # Native supported partial computation retained.
        issues=json.loads(native['exceptions_json'])
        assert {b['reason'] for b in report['blockers']} >= {i['kind'] for i in issues}
    supported = [r for r in second['reports'] if r['kind']!='annual_vat' and r['scope']['period_end'] <= '2026-10-01']
    assert all(not r['blockers'] for r in supported), json.dumps(second)
    future = [r for r in second['reports'] if r['kind']!='annual_vat' and r['scope']['period_end'] > '2026-10-01']
    assert len(future) == 1 and future[0]['blockers'][0]['owner'] == 'capability'
    assert future[0]['blockers'][0]['reason'] == 'native_future_year_xml_unsupported' 
    delivered = deliver_settlement(client, second, state)
    third = rpc(MODEL, 'settle', [])
    assert all(not r['recomputed'] for r in third['reports']), json.dumps(third)
    assert [r.get('version_id') for r in second['reports']] == [r.get('version_id') for r in third['reports']]
    assert rpc('account.move', 'search_count', [[('move_type', '!=', 'entry')]]) == 4
    assert rpc('account.bank.statement.line', 'search_count', [[('is_reconciled', '=', True)]]) == 4
    # Native failed readback rolls back mutation but preserves a durable blocker.
    bad = dict(key='regression:bad-readback', sources=sources,
        steps=[step('bad', 'res.partner', 'create', [{'name': 'Must roll back'}])],
        verify=[check('res.partner', [{'$ref': 'bad'}], ['name'], {'name': 'Different source'})])
    failed = rpc(MODEL, 'apply', [[bad]])['receipts'][0]
    assert failed['outcome'] == 'rolled_back'
    assert not search('res.partner', [('name', '=', 'Must roll back')], ['name'])
    assert rpc(MODEL, 'apply', [[bad]])['receipts'][0]['reused']
    if monetary_readback:
        first_move=read('account.move',[moves[0]],['amount_total','partner_id','currency_id'])[0]
        party=first_move['partner_id'][0]
        original_name=read('res.partner',[party],['name'])[0]['name']
        currency=first_move['currency_id'][0]
        # Transcribed native binary-tail observations from the source audit.
        assert rpc('res.currency','compare_amounts',[[currency],435.90000000000003,435.9])==0
        for wanted,reason in [(117.22,'native_monetary_readback_differs_from_source'),
                              (117.004,'source_monetary_precision_requires_review')]:
            op=dict(key='regression:monetary-mismatch:'+str(wanted),sources=sources,
                steps=[step('test_name','res.partner','write',[[party],{'name':'Must roll back monetary mismatch'}])],
                verify=[check('account.move',[moves[0]],['amount_total'],{'amount_total':wanted})])
            observed=rpc(MODEL,'apply',[[op]])['receipts'][0]
            assert observed['state']=='blocked' and observed['outcome']=='rolled_back'
            evidence=observed['verification_observations_before_rollback']
            assert evidence['persisted_record_claim'] is False
            assert evidence['comparisons'][0]['wanted']==wanted and evidence['comparisons'][0]['reason']==reason
            assert not evidence['comparisons'][0]['equal']
            assert read('res.partner',[party],['name'])[0]['name']==original_name
            assert read('account.move',[moves[0]],['amount_total'])[0]['amount_total']==117
            assert rpc(MODEL,'apply',[[op]])['receipts'][0]['reused']
            (state/('monetary-failed-'+str(wanted)+'.json')).write_text(json.dumps(observed,indent=2))
    report = {'status': 'passed', 'bank_batch':bank_batch,'monetary_readback':monetary_readback,'posted_invoices': len(moves), 'reconciliations': 4,
        'reports': len(third['reports']), 'fixed_point_verified': True,
        'artifact_count': sum(len(r.get('delivered_artifacts', [])) for r in delivered['reports']),
        'settlement': delivered, 'initial_blockers': first, 'failed_readback': failed}
    (state / 'native-regression.json').write_text(json.dumps(report, indent=2))
    print(json.dumps({k: v for k, v in report.items() if k not in {'settlement', 'initial_blockers', 'failed_readback'}}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('state', type=Path)
    parser.add_argument('--bank-batch',action='store_true')
    parser.add_argument('--monetary-readback',action='store_true')
    args=parser.parse_args()
    run(args.state,bank_batch=args.bank_batch,monetary_readback=args.monetary_readback)
