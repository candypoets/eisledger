"""Additional lost-response and changed-input checks on the retained disposable ledger."""
import argparse
import hashlib
import json
from pathlib import Path
from eisledger.odoo import OdooClient, OdooCredentials, OdooProvisioningError

MODEL = 'eisledger.accounting.workbench'


def run(state):
    state = state.resolve()
    assert state.is_relative_to(Path(__file__).resolve().parents[1] / 'runtime')
    meta = json.loads((state / 'manifest.json').read_text())
    assert meta['purpose'] == 'fresh disposable goal tests'
    seed = json.loads((state / 'seed.json').read_text())
    c = OdooClient(OdooCredentials(seed['tenant_id'], 'http://127.0.0.1:' + str(meta['port']),
                                  seed['database'], seed['username'], seed['password']), timeout=120)
    def rpc(model, method, args, kwargs=None):
        return c.execute_kw(model, method, args, kwargs or {})
    source = state / 'native-recovery-source-v2.txt'
    source.write_text('TEST: contact Lost-response Party V2. Invoice GOAL-0001 description clarified to Source service clarified. No monetary changes.\n')
    sources = [{'reference': str(source), 'sha256': hashlib.sha256(source.read_bytes()).hexdigest()}]
    op = {'key': 'regression:lost-response-v2', 'sources': sources,
        'steps': [{'id': 'partner', 'model': 'res.partner', 'method': 'create', 'args': [{'name': 'Lost-response Party V2'}], 'kwargs': {}}],
        'verify': [{'model': 'res.partner', 'ids': [{'$ref': 'partner'}], 'fields': ['name'], 'expected': {'name': 'Lost-response Party V2'}}]}
    original = c._call
    def drop_response(service, method, args):
        result = original(service, method, args)
        if service == 'object' and args[3:5] == [MODEL, 'apply']:
            raise OdooProvisioningError('Simulated response lost AFTER native commit')
        return result
    c._call = drop_response
    try:
        rpc(MODEL, 'apply', [[op]])
        raise AssertionError('Response should be lost')
    except OdooProvisioningError:
        pass
    c._call = original
    status = rpc(MODEL, 'status', [], {'keys': ['regression:lost-response-v2']})
    assert status['operations'][0]['state'] == 'verified'
    assert rpc('res.partner', 'search_count', [[('name', '=', 'Lost-response Party V2')]]) == 1
    # Resolve uncertain transport using the native receipt and current target readback.
    partner = status['operations'][0]['receipt']['results']['partner']
    assert rpc('res.partner', 'read', [[partner], ['name']])[0]['name'] == 'Lost-response Party V2'
    before = rpc(MODEL, 'settle', [])
    assert all(not r['recomputed'] for r in before['reports'])
    line = rpc('account.move.line', 'search_read', [[('move_id.ref', '=', 'GOAL-0001'), ('display_type', '=', 'product')]], {'fields': ['name']})[0]['id']
    change = {'key': 'regression:description-clarification', 'sources': sources,
        'steps': [{'id': 'write', 'model': 'account.move.line', 'method': 'write', 'args': [[line], {'name': 'Source service clarified'}], 'kwargs': {}}],
        'verify': [{'model': 'account.move.line', 'ids': [line], 'fields': ['name'], 'expected': {'name': 'Source service clarified'}}]}
    assert rpc(MODEL, 'apply', [[change]])['receipts'][0]['state'] == 'verified'
    after = rpc(MODEL, 'settle', [])
    changed = [r for r in after['reports'] if r['recomputed']]
    assert {(r['kind'], r['scope']['period_start']) for r in changed} == {('vat', '2025-10-01'), ('year_end', '2025-07-01'), ('annual_vat', '2025-01-01')}
    fixed = rpc(MODEL, 'settle', [])
    assert all(not r['recomputed'] for r in fixed['reports'])
    receipt_id = status['operations'][0]['id']
    try:
        rpc('eisledger.accounting.operation', 'write', [[receipt_id], {'key': 'corrupt'}])
        raise AssertionError('Receipt should be immutable')
    except OdooProvisioningError:
        pass
    report = {'status': 'passed', 'lost_response_native_readback': True, 'created_once': True,
              'changed_scopes': [{'kind': r['kind'], 'scope': r['scope']} for r in changed],
              'fixed_point_including_blockers': True, 'receipt_immutable': True}
    (state / 'native-recovery.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('state', type=Path)
    run(parser.parse_args().state)
