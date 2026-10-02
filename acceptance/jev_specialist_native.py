"""Explicit disposable integration probe for native invoice atomicity/recovery.

Only accepts a goal-owned fresh test state. Source figures are fixture inputs;
Odoo calculates the invoice. No paid provider calls or client database access.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from goal_matched_benchmark import client_for
from eisledger.jev_specialists import Backend, save, execute

ROOT = Path(__file__).resolve().parents[1]


def known_reference_runner(request, backend):
    """Exercise the real JSONL/native reconciliation path with a test decision.

    This checks native mechanics; it does not certify provider interpretation.
    """
    script = backend.folder / 'known-reference-test.mjs'
    script.write_text("""
import {createInterface} from 'node:readline';
const {run}=await import(process.argv[2]);
const input=createInterface({input:process.stdin})[Symbol.asyncIterator]();
const request=JSON.parse((await input.next()).value);
const bridge=async payload=>{
  process.stdout.write(JSON.stringify({kind:'rpc',...payload})+'\\n');
  const reply=JSON.parse((await input.next()).value);
  if(!reply.ok)throw Error(reply.detail);
  return reply.value;
};
const evaluate=async packet=>({answers:Object.fromEntries(Object.entries(packet.questions).map(([key,q])=>
 [key,{type:'choice',choice:'yes',confidence:1,probabilities:Object.fromEntries(Object.keys(q.criteria).map(c=>[c,c==='yes'?1:0]))}]))});
const result=await run(request,bridge,{evaluate});
process.stdout.write(JSON.stringify({kind:'result',result})+'\\n');
process.stdin.destroy();
""")
    with subprocess.Popen(['node', str(script), str(ROOT / 'packages/jev-specialists/cli.mjs')],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as child:
        child.stdin.write(json.dumps(request) + '\n'); child.stdin.flush()
        for line in child.stdout:
            value = json.loads(line)
            if value['kind'] == 'result':
                child.stdin.close()
                assert child.wait(timeout=5) == 0
                return value['result']
            try:
                response = {'ok': True, 'value': backend.action(value)}
            except Exception as exc:
                response = {'ok': False, 'detail': str(exc)}
            child.stdin.write(json.dumps(response) + '\n'); child.stdin.flush()
        raise RuntimeError('Test bridge ended without a result')


def probe(state):
    state = state.resolve()
    if state.parent != (ROOT / 'runtime').resolve() or not state.name.startswith('goal-native-'):
        raise ValueError('Use only this worktree\'s explicit disposable integration state')
    meta = json.loads((state / 'manifest.json').read_text())
    if meta['purpose'] != 'fresh disposable goal tests':
        raise ValueError('Disposable test state required')
    workspace = state / 'specialist-native-probe'
    workspace.mkdir(mode=0o700, exist_ok=True)
    source = workspace / 'invoice.txt'
    source.write_text('Synthetic domestic IT service invoice PROBE-0001. Supplier Native Probe Supplier. '
                      'Date 2026-08-01. EUR. Quantity 1, unit/net 100.00, printed VAT 17.00, total 117.00.\n')
    sha = hashlib.sha256(source.read_bytes()).hexdigest()
    folder = workspace / 'internal/jev-specialists/probe'
    folder.mkdir(parents=True, exist_ok=True)
    client = client_for(state)
    backend = Backend(client, workspace, folder, {'simulation_mode': True})
    context = backend.context()
    account = next(a for a in context['accounts'] if a['code'] == '613200')
    tax = next(t for t in context['taxes'] if t['name'] == '17% S' and t['type_tax_use'] == 'purchase' and t['active'])
    input_file = folder / 'inputs.json'
    save(input_file, {'context': context, 'account_id': account['id'], 'tax_id': tax['id'], 'sha256': sha})
    script = """
import {readFileSync} from 'node:fs';
import {invoiceOperation} from './packages/jev-specialists/cli.mjs';
const x=JSON.parse(readFileSync(process.argv[1]));
const f=value=>({value,source:{quote:value,page:1,evidenceKind:'model_structured_extraction'}});
const bill={kind:'invoice',relationship:'buyer',facts:{partner:f('Native Probe Supplier'),reference:f('PROBE-0001'),
date:f('2026-08-01'),currency:f('EUR'),net:f('100.00'),tax:f('17.00'),total:f('117.00')},
lines:[{description:f('IT service'),quantityInput:1,unitPriceInput:100,basis:'net'}],discounts:[]};
const doc={sourcePath:'invoice.txt',sourceSha256:x.sha256};
const assessment={partner:{choice:'NEW'},lines:[{line_index:0,decision:'selected',account_id:x.account_id,tax_id:x.tax_id}]};
process.stdout.write(JSON.stringify(invoiceOperation({bill,doc,assessment,context:x.context})));
"""
    operation = json.loads(subprocess.check_output(['node', '--input-type=module', '-e', script, str(input_file)], cwd=ROOT))
    os.environ['EISLEDGER_SPECIALIST_TEST_FAULT'] = 'after_commit_once'
    os.environ['EISLEDGER_MAIL_MODE'] = 'mock'
    if not (workspace / 'internal/jev-specialists/fault-once.json').exists():
        try:
            backend.apply([operation])
            raise AssertionError('Expected a deliberately lost response after native commit')
        except TimeoutError:
            pass
    recovered = Backend(client, workspace, folder, {}).recover()
    assert recovered['state'] in {'verified', 'no_uncertain_operations'}, recovered
    rows = client.execute_kw('account.move', 'search_read', [[['ref', '=', 'PROBE-0001']]],
                             {'fields': ['state', 'amount_untaxed', 'amount_tax', 'amount_total']})
    assert len(rows) == 1 and rows[0]['state'] == 'posted' and rows[0]['amount_total'] == 117, rows
    # A native source-result mismatch must roll back both partner and invoice.
    bad = json.loads(json.dumps(operation).replace('PROBE-0001', 'PROBE-BAD').replace('Native Probe Supplier', 'Rejected Probe Supplier'))
    bad['key'] = operation['key'] + ':bad'
    next(v for v in bad['verify'] if v['model'] == 'account.move')['expected']['amount_total'] = 118
    blocked = Backend(client, workspace, folder, {}).apply([bad])['receipts'][0]
    assert blocked['state'] == 'blocked', blocked
    assert client.execute_kw('account.move', 'search_count', [[['ref', '=', 'PROBE-BAD']]], {}) == 0
    assert client.execute_kw('res.partner', 'search_count', [[['name', '=', 'Rejected Probe Supplier']]], {}) == 0
    bank_source = workspace / 'bank.txt'
    bank_source.write_text('Synthetic company bank movement: 2026-08-31, PROBE-0001, EUR -117.00. '
                           'This movement fully pays the supplied supplier invoice.\n')
    bank_sha = hashlib.sha256(bank_source.read_bytes()).hexdigest()
    journal = client.execute_kw('account.journal', 'search_read', [[['type', '=', 'bank']]],
                                {'fields': ['id'], 'limit': 1})[0]['id']
    values = {'journal_id': journal, 'date': '2026-08-31', 'payment_ref': 'PROBE-0001', 'amount': -117}
    bank = Backend(client, workspace, folder, {}).apply([{'key': 'native-probe:bank',
        'sources': [{'reference': 'bank.txt', 'sha256': bank_sha}],
        'steps': [{'id': 'record', 'model': 'account.bank.statement.line', 'method': 'create', 'args': [values], 'kwargs': {}}],
        'verify': [{'model': 'account.bank.statement.line', 'ids': [{'$ref': 'record'}],
                    'fields': list(values), 'expected': values}]}])['receipts'][0]
    assert bank['state'] == 'verified', bank
    job = workspace / 'job'; job.mkdir(exist_ok=True)
    save(job / 'job.json', {'tenant': {'id': meta['tenant_id'], 'odoo_database': meta['database'], 'simulation_mode': True},
                           'message': {'body': 'Reconcile the explicitly matched test bank movement and invoice.'}})
    reconciled = execute(client, workspace, job, 'reconcile', key='native-reconcile', runner=known_reference_runner)
    assert reconciled['state'] == 'completed' and reconciled['remaining']['bank_count'] == 0, reconciled
    native_invoice = client.execute_kw('account.move', 'read', [[rows[0]['id']], ['amount_residual']])[0]
    assert native_invoice['amount_residual'] == 0, native_invoice
    summary = {'native_context': 'loaded', 'invoice': 'posted_and_source_verified',
               'lost_response': recovered, 'invoice_count': len(rows),
               'source_disagreement': 'blocked_with_full_atomic_rollback',
               'reconciliation': 'verified_native_links_and_empty_backlog_with_test_provider'}
    save(workspace / 'summary.json', summary)
    print(json.dumps(summary))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', required=True, type=Path)
    probe(parser.parse_args().state)
