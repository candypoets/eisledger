import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createDecisions, invoiceOperation, confidence, Attention, validateStructure, nativeCounterparties, run} from './cli.mjs';

const fact = (value, field) => ({value, source: {quote: value, page: 1, evidenceKind: 'model_structured_extraction', field}});
const bill = () => ({pages: [1], complete: true, issues: [], posting_status: 'eligible', kind: 'invoice', relationship: 'buyer',
  facts: {partner: fact('Supplier'), reference: fact('INV-0001'), date: fact('2026-08-01'), currency: fact('EUR'),
    total: fact('117.00'), net: fact('100.00'), tax: fact('17.00')},
  lines: [{description: fact('Service'), quantity: fact('1'), unit_price: fact('100.00'), printed_amount: fact('100.00'),
    quantityInput: 1, unitPriceInput: 100, basis: 'net'}], discounts: [], taxContext: {taxBaseKind: 'line_price'}, context: []});
const doc = {id: 'a'.repeat(64), sourceSha256: 'a'.repeat(64), sourcePath: 'inbox/source.pdf', text: 'Source invoice',
  extraction: {pageCount: 1, images: [{path: 'page.jpg'}]}};
const context = {companyId: 1, company: {id: 1, name: 'Tenant'}, currencies: [{id: 2, name: 'EUR'}],
  partners: [{id: 3, name: 'Supplier'}], accounts: [{id: 601, code: '611100', name: 'External services', account_type: 'expense'}],
  taxes: [{id: 4, price_include: false}], repartitions: [], tags: [], groupLabels: {}};
const assessment = {partner: {choice: 3}, lines: [{line_index: 0, decision: 'selected', account_id: 601, tax_id: 4, tax_disposition: 'native'}]};

test('source bill creates one native line, exact original identifier and printed native verification anchors', () => {
  const op = invoiceOperation({bill: bill(), assessment, doc, context});
  assert.equal(op.steps[0].args[0].ref, 'INV-0001');
  assert.deepEqual(op.verify[0].expected.invoice_line_ids, [{$ref: 'children', path: [0, 'invoice_line_ids', 0]}]);
  assert.equal(op.verify[0].expected.amount_tax, 17);
  assert.equal(op.verify[0].expected.amount_total, 117);
  assert.equal(op.verify[1].expected.price_unit, 100);
  assert.equal(op.verify[1].expected.account_id, 601);
});

test('source amount disagreement is retained, never repaired by independent arithmetic', () => {
  const source = bill(); source.facts.total.value = '118.00';
  const op = invoiceOperation({bill: source, assessment, doc, context});
  assert.equal(op.verify[0].expected.amount_total, 118);
  assert.equal(op.steps[0].args[0].invoice_line_ids[0][2].price_unit, 100);
});

test('unrelated ledger identities do not compete with the printed counterparty', () => {
  const source = bill(); source.taxContext.issuer = fact('Supplier');
  source.taxContext.seller_vat = fact('LU12345678');
  assert.deepEqual(nativeCounterparties(source, [{id: 1, name: 'Tenant'}, {id: 2, name: 'Administrator'}]), []);
  assert.deepEqual(nativeCounterparties(source, [{id: 3, name: 'Supplier'}, {id: 4, name: 'Alias', vat: 'LU12345678'}]).map(p => p.id), [3, 4]);
  source.taxContext.issuer.value = 'Tenant';
  assert.throws(() => nativeCounterparties(source, context.partners), /counterparty_conflicts/);
});

test('native terms and printed due dates are verified without calculating dates', () => {
  const source = bill(); source.facts.due = fact('2026-08-31');
  const op = invoiceOperation({bill: source, assessment, doc, context, paymentTermId: 7});
  assert.equal(op.steps[0].args[0].invoice_payment_term_id, 7);
  assert.equal(op.verify[0].expected.invoice_payment_term_id, 7);
  assert.equal(op.verify[0].expected.invoice_date_due, '2026-08-31');
});

test('unknown/inferred primary facts, incomplete pages and special tax basis require attention', () => {
  for (const modify of [b => b.facts.currency.source.evidenceKind = 'model_inference',
    b => b.pages = [2], b => b.complete = false, b => b.taxContext.taxBaseKind = 'special_basis']) {
    const source = bill(); modify(source);
    assert.throws(() => validateStructure(source, doc), Attention);
  }
});

test('high confidence does not override an incompatible native gross/net price basis', () => {
  const source = bill(); source.lines[0].basis = 'gross';
  assert.throws(() => invoiceOperation({bill: source, assessment, doc, context}), /price_basis_mismatch/);
});

test('provider abstention and missing probability require attention; confidence is not invented', () => {
  assert.equal(confidence({tax: {choice: 'id_4', confidence: 1}}).attention, true);
  assert.equal(confidence({tax: {choice: 'AMBIGUOUS', confidence: 1, probabilities: {AMBIGUOUS: 1}}}).attention, true);
  assert.equal(confidence({}).minimum, null);
});

test('exact decision packets survive retry without another provider call; low confidence cannot execute', async () => {
  const folder = mkdtempSync(join(tmpdir(), 'jev-direct-'));
  try {
    let calls = 0;
    const evaluate = async () => { calls++; return {answers: {account: {choice: 'id_601', confidence: .99, probabilities: {id_601: .99}}}}; };
    const packet = {state: {source: 'Exact source'}, questions: {account: {criteria: {id_601: 'Expense'}}}};
    await createDecisions({folder}, evaluate).ask(packet, {node: 'selection'});
    await createDecisions({folder}, evaluate).ask(packet, {node: 'selection'});
    assert.equal(calls, 1);
    const low = async () => ({answers: {account: {choice: 'id_601', confidence: .5, probabilities: {id_601: .99}}}});
    await assert.rejects(createDecisions({folder}, low).ask({...packet, state: {source: 'Different'}}, {node: 'selection'}), Attention);
  } finally {rmSync(folder, {recursive: true, force: true});}
});

test('a bad invoice extraction leaves unaffected duplicate-source work progressing, without model classification', async () => {
  const folder = mkdtempSync(join(tmpdir(), 'jev-direct-'));
  try {
    const request = {tool: 'invoice', folder, documents: [doc, {...doc, id: 'b'.repeat(64), sourcePath: 'inbox/other.pdf'}],
      prepare_only: false, clientRequest: 'Book these invoices'};
    let imports = 0, dispatches = 0;
    const bridge = async message => {
      if (message.action === 'context') return context;
      if (message.action === 'rpc') return [{id: 19, ref: 'INV-0001', invoice_date: '2026-08-01', state: 'posted',
        partner_id: [3, 'Supplier'], currency_id: [2, 'EUR'], amount_total: 117}];
      if (message.action === 'apply') {dispatches++; return {receipts: [{state: 'verified'}]};}
      if (message.action === 'source_identity') return {verified: true};
      throw Error('Unexpected mutation');
    };
    const result = await run(request, bridge, {evaluate: () => {throw Error('Unnecessary classifier');},
      interpret: async () => {imports++; if (imports === 1) throw Error('Extractor unavailable'); return [bill()];}});
    assert.equal(result.items[0].state, 'needs_review');
    assert.equal(result.items[1].state, 'existing_source_identity_verified');
    assert.equal(dispatches, 1);
  } finally {rmSync(folder, {recursive: true, force: true});}
});
