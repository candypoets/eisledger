import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync, mkdirSync, writeFileSync, rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry, defineEventCatalog, upsertEvent, runEventLoop, listEvents, getEvent, replayEvent} from '../workflow-runtime/index.mjs';
import {registerDocument, digest} from './document_intake.mjs';
import {bankCatalog, BANK_DEPENDENCIES} from './bank_events.mjs';
import {posCatalog, POS_DEPENDENCIES} from './pos_events.mjs';
import {mutexes} from './accounting/workflows/concurrency.mjs';

function fixture(t, kind, text) {
  const workspace = mkdtempSync(join(tmpdir(), 'production-domain-'));
  const registry = new Registry({path: join(workspace, 'registry.sqlite'), tenantId: 'tenant', ledgerId: 'fake', companyId: 1});
  mkdirSync(join(workspace, 'inbox'));
  writeFileSync(join(workspace, 'inbox/source.pdf'), text);
  const intake = registerDocument(registry, {messageId: 'message', sourcePath: 'inbox/source.pdf', sourceHash: digest(text), text, company: {name: 'Company'}});
  const extraction = registry.evidence(intake)[0], documentId = extraction.document_id;
  registry.createCase({caseId: 'accounting', workflow: `accounting-${kind}`, version: '1', data: {sourceIds: [documentId]}});
  const catalog = defineEventCatalog({...bankCatalog, ...posCatalog,
    'document.classified': {terminal: true}, 'document.archived': {terminal: true}});
  upsertEvent(registry, {id: 'classified', kind: 'document.classified', caseId: intake,
    content: {classification: {kind, scope: 'tenant', category: 'receipts', sourceId: extraction.id, sourceHash: extraction.source_hash}}}, {catalog});
  upsertEvent(registry, {id: 'archived', kind: 'document.archived', caseId: intake, parentId: 'classified',
    content: {documentId, category: 'receipts', path: 'archive/source.pdf'}}, {catalog});
  t.after(() => {registry.close(); rmSync(workspace, {recursive: true, force: true});});
  return {workspace, registry, catalog, documentId};
}
const run = (f, rpc, ask = () => {throw Error('Unexpected decision');}, options = {}) =>
  f.registry.withJob(() => runEventLoop(f.registry, f.catalog, {actor: 'production-test', services: {workspace: f.workspace, rpc, ask, withLock: mutexes(), concurrency: 2}, ...options}));

test('production bank import publishes verified rows without native rules or invoice matching', async t => {
  const f = fixture(t, 'bank_statement', 'Opening: 0.00\nClosing: 25.00\n2025-01-01 INV-1 25.00 EUR');
  const calls = []; let statement, row;
  const rpc = async (model, method, args = []) => {
    calls.push({model, method, args});
    if (model === 'res.company') return [{id: 1, currency_id: [2, 'EUR']}];
    if (model === 'account.bank.statement') {
      if (method === 'search_read') return statement ? [statement] : [];
      if (method === 'create') {statement = {id: 10, ...args[0], balance_end: 25}; return 10;}
      if (method === 'read') return [statement];
    }
    if (model === 'account.bank.statement.line') {
      if (method === 'search_read') return row ? [row] : [];
      if (method === 'create') {row = {id: 11, ...args[0], company_id: [1, 'Company'], move_id: [12, 'Movement'], is_reconciled: false}; return 11;}
      if (method === 'read') return [row];
    }
    throw Error(`Unexpected bank operation ${model}.${method}`);
  };
  const ask = async (packet, {node}) => {
    assert.equal(node, 'bank_statement_source_balances');
    return {answers: Object.fromEntries(Object.entries(packet.questions).map(([key, q]) => [key,
      {choice: Object.entries(q.criteria).find(([, value]) => value.startsWith(key === 'opening' ? '0.00:' : '25.00:'))[0]}]))};
  };
  upsertEvent(f.registry, {id: 'bank', kind: 'bank_statement.mapped', caseId: 'accounting', dependencies: BANK_DEPENDENCIES,
    content: {documentId: f.documentId, journalId: 7, rows: [{index: 0, source: {date: {value: '2025-01-01'}, reference: {value: 'INV-1'}, amount: {value: '25.00'}, currency: {value: 'EUR'}}}]}});
  await run(f, rpc, ask);
  assert.equal(getEvent(f.registry, 'bank').bucket, 'finalized', JSON.stringify(getEvent(f.registry, 'bank')));
  assert.equal(listEvents(f.registry, {kind: 'bank_statement.completed'}).length, 1);
  assert.equal(listEvents(f.registry, {kind: 'payments.updated'}).length, 1);
  assert.ok(calls.every(call => !/reconcil|rules/.test(call.method)));
  assert.ok(calls.every(call => !['account.move', 'account.move.line'].includes(call.model)));
  assert.equal(row.is_reconciled, false);
  replayEvent(f.registry, 'bank', {actor: 'operator', reason: 'verify replay'});
  await run(f, rpc, ask);
  assert.equal(calls.filter(call => call.model === 'account.bank.statement.line' && call.method === 'create').length, 1);
  assert.equal(listEvents(f.registry, {kind: 'payments.updated'}).length, 1);
});

test('production exceptional POS records then separately verifies a retained cash operation', async t => {
  const f = fixture(t, 'pos_exception', 'Cash count COUNT-1: expected 50; counted 50; retained 50.');
  const calls = [];
  const rpc = async (model, method) => {
    calls.push({model, method});
    if (model === 'res.company') return [{id: 1, currency_id: [2, 'EUR']}];
    if (model === 'account.journal') return [{id: 7, company_id: [1, 'Company'], name: 'Cash', type: 'cash', default_account_id: [8, 'Cash']}];
    if (model === 'account.move.line' && method === 'read_group') return [{balance: 50}];
    throw Error(`Unexpected POS operation ${model}.${method}`);
  };
  upsertEvent(f.registry, {id: 'exception', kind: 'pos_exception.mapped', caseId: 'accounting', dependencies: POS_DEPENDENCIES,
    content: {documentId: f.documentId, input: {route: 'retained_cash', sourceHash: 'cash', date: '2025-01-01', reference: 'COUNT-1',
      rows: ['expected_cash', 'counted_cash', 'retained'].map(role => ({role, value: 50, currencyId: 2, journalId: 7}))}}});
  await run(f, rpc);
  for (const kind of ['pos_exception.mapped', 'pos_exception.recorded', 'pos_exception.reconciled', 'pos_exception.completed'])
    assert.equal(listEvents(f.registry, {kind})[0].bucket, 'finalized', JSON.stringify(listEvents(f.registry, {kind})[0]));
  const result = listEvents(f.registry, {kind: 'pos_exception.completed'})[0].content.result;
  assert.equal(result.retainedAmount, 50);
  assert.equal(result.complete, true);
  assert.ok(calls.every(call => ['read', 'read_group'].includes(call.method)));
});

test('production POS settlement missing source fee parks without deriving or recording amounts', async t => {
  const f = fixture(t, 'pos_receipt', 'Receipt SALE-X');
  const advice = {id: 'advice', text: 'Advice REMIT-X\nReceipt: SALE-X\nGross: 110.00\nNet: 107.00\nCurrency: EUR\n', sourceSha256: 'a', textSha256: 'a'};
  const bank = {id: 'bank', text: 'Bank statement', sourceSha256: 'b', textSha256: 'b'};
  const calls = [];
  const rpc = async (model, method) => {calls.push({model, method}); assert.equal(model, 'res.company'); return [{id: 1, currency_id: [2, 'EUR']}];};
  const ask = async (packet, {node}) => {
    if (node === 'settlement_source_roles') return {answers: {advice: {choice: 'advice'}, bank: {choice: 'bank'}}};
    const literals = {receiptReference: 'SALE-X', settlementReference: 'REMIT-X', gross: '110.00', net: '107.00', currency: 'EUR'};
    return {answers: Object.fromEntries(Object.keys(packet.questions).map(key => [key, {choice: key === 'fee' ? 'NONE' : packet.state.context.candidates.find(s => s.text === literals[key]).id}]))};
  };
  upsertEvent(f.registry, {id: 'settlement', kind: 'pos_settlement.sources_selected', caseId: 'accounting', dependencies: POS_DEPENDENCIES,
    content: {documentId: f.documentId, saleId: 9, cash: false, documents: [advice, bank]}});
  await run(f, rpc, ask);
  assert.equal(getEvent(f.registry, 'settlement').bucket, 'replayable');
  assert.equal(getEvent(f.registry, 'settlement').reason, 'settlement_missing_fee');
  assert.ok(calls.every(call => call.method === 'read'));
  assert.equal(listEvents(f.registry, {kind: 'pos_settlement.planned'}).length, 0);
});

for (const imported of [false, true, 'ambiguous', 'lost_reply']) test(`production POS settlement ${imported === 'ambiguous' ? 'rejects ambiguous imported rows' : 'records ' + (imported ? 'an existing imported' : 'a new') + ' bank row before separate reconciliation'}`, async t => {
  const f = fixture(t, 'pos_receipt', 'Receipt SALE-X');
  const calls = []; let bank, reconciled = false, ambiguous = false, lost = false;
  const target = {id: 90, account_id: [4, 'Receivable'], partner_id: [3, 'Customer'], reconciled: false, amount_residual: 110};
  const plan = {journal_id: 7, date: '2025-01-01', payment_ref: 'REMIT-X', amount: 107, partner_id: 3, ref: 'jev:settlement:source-settlement', line_ids: [
    [0, 0, {name: 'REMIT-X', account_id: 5, partner_id: 3, debit: 107, credit: 0}],
    [0, 0, {name: 'SALE-X', account_id: 4, partner_id: 3, debit: 0, credit: 110}],
    [0, 0, {name: 'REMIT-X', account_id: 6, partner_id: false, debit: 3, credit: 0, tax_ids: [[6, 0, []]]}],
  ]};
  let lines = plan.line_ids.map(([, , value], index) => ({...value, id: 100 + index, company_id: 1, parent_state: 'posted', tax_ids: []}));
  const rpc = async (model, method, args) => {
    calls.push({model, method});
    if (model === 'account.bank.statement.line') {
      if (method === 'search_read') return bank ? ambiguous ? [bank, {...bank, id: 999}] : [bank] : [];
      if (method === 'create') {
        bank = {id: 20, ...args[0], company_id: 1, move_id: 21, currency_id: 2};
        if (!args[0].line_ids) lines = [
          {id: 100, company_id: 1, account_id: 5, partner_id: false, debit: 107, credit: 0, parent_state: 'posted', tax_ids: [], reconciled: false},
          {id: 101, company_id: 1, account_id: 8, partner_id: false, debit: 0, credit: 107, parent_state: 'posted', tax_ids: [], reconciled: false},
        ];
        return 20;
      }
      if (method === 'read') return [{...bank, is_reconciled: reconciled, amount_residual: reconciled ? 0 : 110}];
    }
    if (model === 'account.move.line') {
      if (method === 'search_read') return lines;
      if (method === 'reconcile') {reconciled = true; return true;}
      if (method === 'read') return args[0].map(id => ({id, company_id: 1, account_id: 4, partner_id: 3, currency_id: 2,
        parent_state: 'posted', reconciled, amount_residual: reconciled ? 0 : 110, amount_residual_currency: reconciled ? 0 : 110,
        full_reconcile_id: reconciled ? 30 : false, matched_debit_ids: [], matched_credit_ids: []}));
    }
    if (model === 'account.account') return [{id: 4, company_id: 1, reconcile: true}];
    if (model === 'res.company') return [{id: 1, currency_id: [2, 'EUR']}];
    if (model === 'account.journal') return [{id: 7, company_id: 1, currency_id: 2, default_account_id: 5, suspense_account_id: 8}];
    if (model === 'account.move') {
      if (method === 'write') {
        assert.ok(args[1].line_ids.every(command => command[0] !== 2), 'Odoo forbids deleting posted journal items');
        assert.deepEqual(args[1].line_ids.slice(0, 2).map(command => command.slice(0, 2)), [[1, 100], [1, 101]]);
        bank.ref = args[1].ref;
        lines = plan.line_ids.map(([, , value], index) => ({...value, id: 100 + index, company_id: 1, parent_state: 'posted', tax_ids: []}));
        if(imported==='lost_reply'&&!lost){lost=true;throw Error('reply lost after native allocation');}
        return true;
      }
      if(args[0][0]===21)return [{id:21,company_id:1,ref:bank.ref,state:'posted'}];
      return [{id:9,company_id:1,amount_residual:reconciled?0:110}];
    }
    throw Error(`Unexpected settlement operation ${model}.${method}`);
  };
  if (imported) {
    upsertEvent(f.registry, {id: 'import-first', kind: 'bank_statement.mapped', caseId: 'accounting', dependencies: BANK_DEPENDENCIES,
      content: {documentId: f.documentId, journalId: 7, rows: [{index: 0, source: {
        date: {value: plan.date}, reference: {value: plan.payment_ref}, amount: {value: '107.00'}, currency: {value: 'EUR'}}}]}});
    await run(f, rpc, async packet => ({answers: Object.fromEntries(Object.keys(packet.questions).map(key => [key, {choice: 'NONE'}]))}));
    assert.equal(getEvent(f.registry, 'import-first').bucket, 'finalized');
    assert.equal(bank.eisledger_import_key.startsWith('jev:bank:'), true);
    assert.equal(calls.filter(call => call.method === 'reconcile').length, 0);
  }
  ambiguous = imported === 'ambiguous';
  upsertEvent(f.registry, {id: 'settlement-plan', kind: 'pos_settlement.planned', caseId: 'accounting', dependencies: POS_DEPENDENCIES,
    content: {documentId: f.documentId, saleId: 9, cash: false, checkpoint: {companyId: 1,
      sources: [{sourceSha256: 'advice'}, {sourceSha256: digest('Receipt SALE-X')}], facts: {}, row: {source: {}},
      sale: {id: 9}, target, feeAccount: {id: 6}, identity: {}, journal: {id: 7}, plan,
      importRef: plan.ref, date: plan.date, net: 107, amounts: {gross: 110, net: 107, fee: 3}}}});
  await run(f, rpc, undefined, {maxDispatches: 1});
  if (ambiguous) {
    assert.equal(getEvent(f.registry, 'settlement-plan').bucket, 'failed');
    assert.equal(getEvent(f.registry, 'settlement-plan').reason, 'settlement_possible_duplicate_bank_movement');
    assert.equal(calls.filter(call => ['write', 'reconcile'].includes(call.method)).length, 0);
    assert.equal(calls.filter(call => call.model === 'account.bank.statement.line' && call.method === 'create').length, 1);
    return;
  }
  if(imported==='lost_reply'){
    assert.equal(getEvent(f.registry,'settlement-plan').bucket,'failed');
    replayEvent(f.registry,'settlement-plan',{actor:'test',reason:'Recover committed allocation'});
    await run(f,rpc,undefined,{maxDispatches:1});
  }
  assert.equal(getEvent(f.registry, 'settlement-plan').bucket, 'finalized');
  assert.equal(bank.id, 20);
  assert.equal(calls.filter(call => call.method === 'reconcile').length, 0);
  assert.equal(listEvents(f.registry, {kind: 'pos_settlement.recorded'})[0].bucket, 'ready');
  await run(f, rpc);
  assert.equal(calls.filter(call => call.method === 'reconcile').length, 1);
  assert.equal(calls.filter(call => call.model === 'account.bank.statement.line' && call.method === 'create').length, 1);
  if (imported) assert.equal(calls.filter(call => call.model === 'account.move' && call.method === 'write').length, 1);
  const completed = listEvents(f.registry, {kind: 'pos_settlement.completed'})[0];
  assert.equal(completed.content.result.complete, true);
  assert.deepEqual(completed.content.records, [{model: 'account.bank.statement.line', id: 20, state: 'reconciled'}]);
});

test('bank balance recovery keeps the imported row and rechecks source inputs after a wake', async t => {
  const f = fixture(t, 'bank_statement', 'Opening: 0.00\nClosing: 25.00\n2025-01-01 INV-1 25.00 EUR');
  let row, statement, sourceAvailable = false, creates = 0, reconciles = 0;
  const rpc = async (model, method, args) => {
    if (/reconcil|rules/.test(method)) {reconciles++; throw Error('Import must never reconcile');}
    if (model === 'res.company') return [{id: 1, currency_id: [2, 'EUR']}];
    if (model === 'account.bank.statement') {
      if (method === 'search_read') return statement ? [statement] : [];
      if (method === 'create') {statement = {id: 10, ...args[0], balance_end: 25}; return 10;}
      if (method === 'read') return [statement];
    }
    if (model === 'account.bank.statement.line') {
      if (method === 'search_read') return row ? [row] : [];
      if (method === 'create') {creates++; row = {id: 11, ...args[0], company_id: 1, move_id: 12, is_reconciled: false}; return 11;}
      if (method === 'read') return [row];
      if (method === 'write') {Object.assign(row, args[1]); return true;}
    }
    throw Error(`Unexpected ${model}.${method}`);
  };
  const ask = async packet => ({answers: Object.fromEntries(Object.entries(packet.questions).map(([key, q]) => [key,
    {choice: sourceAvailable ? Object.entries(q.criteria).find(([, value]) => value.startsWith(key === 'opening' ? '0.00:' : '25.00:'))[0] : 'NONE'}]))});
  upsertEvent(f.registry, {id: 'bank', kind: 'bank_statement.mapped', caseId: 'accounting', dependencies: BANK_DEPENDENCIES,
    content: {documentId: f.documentId, journalId: 7, rows: [{index: 0, source: {date: {value: '2025-01-01'}, reference: {value: 'INV-1'}, amount: {value: '25.00'}, currency: {value: 'EUR'}}}]}});
  await run(f, rpc, ask);
  assert.equal(listEvents(f.registry, {kind: 'payments.updated'}).length, 1);
  const verification = listEvents(f.registry, {kind: 'bank_statement.imported'})[0];
  assert.equal(verification.bucket, 'replayable');
  sourceAvailable = true;
  upsertEvent(f.registry, {id: 'new-support', kind: 'document.classified', content: {}}, {catalog: f.catalog});
  await run(f, rpc, ask);
  assert.equal(getEvent(f.registry, verification.id).bucket, 'finalized');
  assert.equal(listEvents(f.registry, {kind: 'bank_statement.completed'}).length, 1);
  assert.equal(listEvents(f.registry, {kind: 'payments.updated'}).length, 1);
  assert.equal(row.statement_id, 10);
  assert.equal(creates, 1);
  assert.equal(reconciles, 0);
});
