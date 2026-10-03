import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createDecisions, invoiceOperation, confidence, Attention, validateStructure, nativeCounterparties, run} from './cli.mjs';
import {InvoiceWork, taxDependencies} from './invoice-work.mjs';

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

test('an extractor-inferred due date is retained as evidence and never becomes a native input or verification anchor', () => {
  const source = bill(); source.facts.due = fact('2099-12-31');
  source.facts.due.source.evidenceKind = 'model_inference';
  const operation = invoiceOperation({bill: source, assessment, doc, context, paymentTermId: 7});
  assert.equal(operation.steps[0].args[0].invoice_payment_term_id, 7);
  assert.equal('invoice_date_due' in operation.steps[0].args[0], false);
  assert.equal('invoice_date_due' in operation.verify[0].expected, false);
  assert.equal(source.facts.due.value, '2099-12-31');
});

test('unknown/inferred primary facts and incomplete pages require attention', () => {
  for (const modify of [b => b.facts.currency.source.evidenceKind = 'model_inference',
    b => b.pages = [2], b => b.complete = false]) {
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

test('an empty native reconciliation backlog does not require unrelated extractor credentials', async () => {
  const folder = mkdtempSync(join(tmpdir(), 'jev-direct-'));
  const names = ['OPENROUTER_API_KEY', 'EISLEDGER_OPENROUTER_KEY_FILE'];
  const previous = Object.fromEntries(names.map(k => [k, process.env[k]]));
  try {
    names.forEach(k => delete process.env[k]);
    const result = await run({tool: 'reconcile', folder, limit: 20}, async message => {
      if (message.action === 'backlog') return {company: {id: 1}, banks: [], moves: [], items: []};
      if (message.action === 'backlog_state') return {bank_ids: [], item_ids: []};
      throw Error('Unexpected provider or native call');
    });
    assert.equal(result.state, 'completed');
    assert.deepEqual(result.remaining_bank_ids, []);
  } finally {
    for (const k of names) if (previous[k] === undefined) delete process.env[k]; else process.env[k] = previous[k];
    rmSync(folder, {recursive: true, force: true});
  }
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

const answered = (packet, choose, score = .99) => ({answers: Object.fromEntries(Object.entries(packet.questions).map(([name, q]) => {
  const choice = choose(name, q);
  return [name, {choice, confidence: score, probabilities: {[choice]: .99}}];
}))});

test('bounded preparation isolates scores and failures, serializes native exchange, and retains every source plan', async () => {
  const folder = mkdtempSync(join(tmpdir(), 'jev-concurrent-'));
  try {
    const originals = ['strong-first', 'weak-second', 'broken-third', 'strong-fourth'].map((label, index) =>
      ({...doc, id: String(index + 1).repeat(64), sourceSha256: String(index + 1).repeat(64), sourcePath: 'inbox/' + label + '.pdf'}));
    let active = 0, peak = 0, started = 0, release, nativeActive = 0, contextReads = 0;
    const barrier = new Promise(resolve => {release = resolve;});
    const checkpoints = [];
    const result = await run({tool: 'invoice', folder, documents: originals, prepare_only: true, workers: 2}, async message => {
      assert.equal(++nativeActive, 1, 'Uncorrelated native request/reply exchanges must never overlap');
      try {
        await Promise.resolve();
        if (message.action === 'context') {contextReads++; return {...context, taxes: []};}
        if (message.action === 'rpc') return [];
        if (message.action === 'checkpoint') {checkpoints.push(structuredClone(message.plan)); return {saved: true};}
        throw Error('Preparation must never apply');
      } finally {nativeActive--;}
    }, {interpret: async ({document}) => {
      active++; peak = Math.max(peak, active);
      if (++started === 2) release();
      try {
        await barrier;
        if (document.sourcePath.includes('broken')) throw Error('One bad extractor source');
        const source = bill(); source.facts.reference = fact(document.sourcePath);
        source.lines[0].description = fact(document.sourcePath.includes('weak') ? 'Weak service' : 'Strong service');
        return [source];
      } finally {active--;}
    }, evaluate: async (packet, options) => answered(packet, (name, q) =>
      Object.hasOwn(q.criteria, 'NO_VAT') ? 'NO_VAT' : Object.keys(q.criteria).find(k => !['NONE', 'AMBIGUOUS'].includes(k)),
      options.node.startsWith('invoice.account.') && JSON.stringify(packet).includes('Weak service') ? .5 : .99)});
    assert.equal(peak, 2); assert.equal(contextReads, 1); assert.equal(result.preparation_workers, 2);
    assert.deepEqual(result.items.map(item => item.source), originals.map(item => item.sourcePath));
    assert.deepEqual(result.items.map(item => item.state), ['prepared', 'needs_review', 'needs_review', 'prepared']);
    assert.deepEqual([result.items[0].confidence, result.items[1].confidence, result.items[3].confidence], [.99, .5, .99]);
    assert.equal(result.items[2].reason, 'One bad extractor source');
    assert.equal(result.plan.operations.length, 3, 'Weak-confidence supported inputs retain their plan, gated from execution');
    assert.deepEqual(checkpoints.at(-1), result.plan);
    assert.deepEqual(result.plan.operations.map(operation => operation.sources[0].reference),
      [originals[0], originals[1], originals[3]].map(document => document.sourcePath));
    for (let i = 1; i < checkpoints.length; i++) assert.ok(checkpoints[i].operations.length >= checkpoints[i - 1].operations.length);
  } finally {rmSync(folder, {recursive: true, force: true});}
});

test('concurrent preparation cannot silently enable parallel native execution', async () => {
  for (const request of [{tool: 'invoice', workers: 2}, {tool: 'reconcile', workers: 2, prepare_only: true},
    {tool: 'invoice', workers: 9, prepare_only: true}])
    await assert.rejects(run(request, async () => {throw Error('Must reject before native access');}), /workers/);
});

test('tax continuation invalidates changes to supply meaning, native defaults and fiscal mappings', async () => {
  const folder = mkdtempSync(join(tmpdir(), 'jev-dependencies-'));
  try {
    const source = bill(); source.taxContext.supplyKind = 'goods';
    const input = {...context, direction: 'purchase', facts: source.facts, line: source.lines[0], lines: source.lines,
      taxContext: source.taxContext, account: {id: 1, code: '361000'}, accountDefaultTaxIds: [], fiscalMappings: []};
    const merchandise = {...input, account: {id: 2, code: '606100'}};
    assert.deepEqual(taxDependencies(input), taxDependencies(merchandise));
    let calls = 0;
    const decide = {history: []};
    const work = new InvoiceWork({folder}, doc, source, decide, {chooseTax: async i => {
      calls++; return {status: 'selected', tax_id: 4, tax_disposition: 'native'};
    }});
    const line = {...input.line, line_index: 0};
    await work.tax(input, line); await work.tax(merchandise, line); assert.equal(calls, 1);
    await work.tax({...merchandise, account: {id: 3, code: '613200'}}, line); assert.equal(calls, 2);
    await work.tax({...merchandise, accountDefaultTaxIds: [4]}, line); assert.equal(calls, 3);
    await work.tax({...merchandise, fiscalMappings: [{id: 1, tax_src_id: 4, tax_dest_id: 5}]}, line); assert.equal(calls, 4);
  } finally {rmSync(folder, {recursive: true, force: true});}
});

test('Sol resolves one account while extraction and a strong goods tax remain cached', async () => {
  const folder = mkdtempSync(join(tmpdir(), 'jev-continuation-'));
  try {
    const source = bill(); source.lines[0].description = fact('Car bought for resale');
    source.lines[0].vat_rate = fact('17%'); source.taxContext.supplyKind = 'goods';
    const native = {...context, accounts: [
      {id: 300, code: '361000', name: 'Inventories of merchandise', account_type: 'asset_current', tax_ids: []},
      {id: 606, code: '606100', name: 'Purchases of merchandise', account_type: 'expense', tax_ids: []}],
      taxes: [{id: 4, name: '17% G', company_id: [1], type_tax_use: 'purchase', amount_type: 'percent', amount: 17, price_include: false}]};
    let extractions = 0, applies = 0; const calls = [];
    const bridge = async message => {
      if (message.action === 'context') return structuredClone(native);
      if (message.action === 'rpc') return [];
      if (message.action === 'checkpoint') return {saved: true};
      if (message.action === 'apply') {applies++; assert.equal(message.operations[0].verify[1].expected.tax_ids[0], 4); return {receipts: [{state: 'verified', results: {record: 10}}]};}
      throw Error('Unexpected bridge action');
    };
    const providers = {interpret: async () => {extractions++; return [source];}, evaluate: async (packet, options) => {
      calls.push(options.node);
      return answered(packet, (name, q) => Object.hasOwn(q.criteria, 'k_inventory') ? 'k_inventory' :
        Object.keys(q.criteria).find(k => !['NONE', 'AMBIGUOUS', 'NO_VAT', 'GROSS_NO_DEDUCTION'].includes(k)),
        options.node === 'invoice.account.parent.v3' ? .5 : .99);
    }};
    const request = {tool: 'invoice', folder, documents: [doc]};
    const first = await run(request, bridge, providers);
    const blocker = first.items[0].blockers.find(b => b.component === 'account-0');
    assert.equal(first.items[0].assessment.lines[0].tax_id, 4); assert.equal(applies, 0);
    writeFileSync(join(folder, 'resolutions.json'), JSON.stringify({[blocker.id]: {
      action: 'answer', choice: 'account:606100', dependency: blocker.dependency, reviewer: 'sol', because: 'Supported acquisition treatment for purchased merchandise.'}}));
    const callCount = calls.length;
    const second = await run(request, bridge, providers);
    assert.equal(second.items[0].state, 'verified'); assert.equal(extractions, 1); assert.equal(applies, 1);
    assert.equal(calls.length, callCount, 'No classifier call is needed for unchanged semantic dependencies');
    assert.equal(second.items[0].assessment.lines[0].account_id, 606);
    assert.equal(second.items[0].assessment.lines[0].tax_id, 4);
    assert.equal(second.items[0].assessment.lines[0].account.confidence, .5, 'Original weak confidence survives Sol review without inflation');
    assert.deepEqual(second.items[0].assessment.lines[0].reviewed_components, ['account']);
    assert.equal(second.items[0].assessment.lines[0].needs_attention, false);
    assert.equal(second.items[0].blockers.length, 0);
  } finally {rmSync(folder, {recursive: true, force: true});}
});

test('deferring the missing delivery date records supported economics without pretending a native due date is verified', async () => {
  const folder = mkdtempSync(join(tmpdir(), 'jev-payment-'));
  try {
    const source = bill(); source.facts.payment_terms = fact('Payment on delivery');
    let extracts = 0, dispatches = 0; const calls = [];
    const bridge = async message => {
      if (message.action === 'context') return {...context, taxes: [], paymentTerms: [{id: 1, name: 'Immediate'}]};
      if (message.action === 'rpc') return [];
      if (message.action === 'checkpoint') return {saved: true};
      if (message.action === 'apply') {
        dispatches++; const operation = message.operations[0];
        assert.equal(operation.steps[0].args[0].invoice_payment_term_id, false);
        assert.equal('invoice_date_due' in operation.verify[0].expected, false);
        return {receipts: [{state: 'verified', results: {record: 10}}]};
      }
      throw Error('Unexpected bridge action');
    };
    const providers = {interpret: async () => {extracts++; return [source];}, evaluate: async (packet, options) => {
      calls.push(options.node);
      return answered(packet, (name, q) => options.node === 'invoice.payment_term.v2' ?
        name === 'trigger' ? 'external_event' : 'NONE' : Object.hasOwn(q.criteria, 'NO_VAT') ? 'NO_VAT' :
          Object.keys(q.criteria).find(k => !['NONE', 'AMBIGUOUS'].includes(k)));
    }};
    const request = {tool: 'invoice', folder, documents: [doc]};
    const first = await run(request, bridge, providers);
    assert.equal(first.items[0].blockers.length, 1);
    const blocker = first.items[0].blockers[0]; assert.equal(blocker.component, 'payment-fact');
    writeFileSync(join(folder, 'resolutions.json'), JSON.stringify({[blocker.id]: {
      action: 'defer', owner: 'client', because: 'Please confirm the delivery date.', dependency: blocker.dependency, reviewer: 'sol'}}));
    const callCount = calls.length, second = await run(request, bridge, providers);
    assert.equal(second.items[0].state, 'verified'); assert.equal(dispatches, 1); assert.equal(extracts, 1);
    assert.equal(calls.length, callCount); assert.equal(second.items[0].blockers[0].state, 'pending');
    assert.equal(second.items[0].assessment.payment_terms.issues[0].reason, 'payment_event_date_missing');
  } finally {rmSync(folder, {recursive: true, force: true});}
});

test('generic document routes internally; Sol supplies only originals, and supporting sources are not posted', async () => {
  const folder = mkdtempSync(join(tmpdir(), 'jev-direct-'));
  try {
    let extracted = 0;
    const result = await run({tool: 'document', folder, documents: [{...doc, text: ''}], prepare_only: true},
      async message => {if (message.action === 'context') return context; throw Error('Supporting source must not post');}, {
        evaluate: async packet => answered(packet, () => extracted ? 'supporting' : 'NONE'),
        interpret: async input => {extracted++; assert.equal(input.mode, 'document'); return {documents: [], source: {
          text: 'Tenant company incorporation certificate', complete: true, issues: [], pages: [1]}};},
      });
    assert.equal(extracted, 1);
    assert.equal(result.items[0].state, 'retained_supporting');
    assert.equal(result.items[0].workflow, 'supporting');
    assert.equal(result.items[0].extraction.complete, true);
  } finally {rmSync(folder, {recursive: true, force: true});}
});

test('weak invoice account confidence retains all sibling account/tax classifications and prevents writes', async () => {
  const folder = mkdtempSync(join(tmpdir(), 'jev-direct-'));
  try {
    const source = bill(); source.lines.push({...source.lines[0], description: fact('Second service')});
    const calls = [];
    const result = await run({tool: 'invoice', folder, documents: [doc], prepare_only: false}, async message => {
      if (message.action === 'context') return {...context, taxes: []};
      if (message.action === 'rpc') return [];
      if (message.action === 'checkpoint') return {saved: true};
      throw Error('Low confidence must never mutate');
    }, {interpret: async () => [source], evaluate: async (packet, options) => {
      calls.push(options.node);
      return answered(packet, (name, q) => (Object.hasOwn(q.criteria, 'NO_VAT') ? 'NO_VAT' : Object.keys(q.criteria).find(k => !['NONE', 'AMBIGUOUS'].includes(k))),
        calls.length === 1 ? .5 : .99);
    }});
    assert.equal(result.items[0].classification_complete, true);
    assert.equal(result.items[0].state, 'needs_review');
    assert.equal(result.items[0].reason, 'classification_confidence_requires_attention');
    assert.equal(result.items[0].assessment.lines.length, 2);
    assert.ok(result.items[0].assessment.lines.every(l => l.account_id === 601 && l.decision === 'selected'));
    assert.equal(calls.filter(n => n === 'invoice.account.account.v3').length, 2);
  } finally {rmSync(folder, {recursive: true, force: true});}
});

test('an unresolved first line does not prevent classifying the next line or counterparty', async () => {
  const folder = mkdtempSync(join(tmpdir(), 'jev-direct-'));
  try {
    const source = bill(); source.lines.push({...source.lines[0], description: fact('Second service')});
    let first = true;
    const result = await run({tool: 'invoice', folder, documents: [doc], prepare_only: true}, async message => {
      if (message.action === 'context') return {...context, taxes: []};
      if (message.action === 'rpc') return [];
      throw Error('Unresolved source must not mutate');
    }, {interpret: async () => [source], evaluate: async (packet, options) => {
      const abstain = first && options.node === 'invoice.account.kind.v3'; first = false;
      return answered(packet, (name, q) => abstain ? 'NONE' : (Object.hasOwn(q.criteria, 'NO_VAT') ? 'NO_VAT' : Object.keys(q.criteria).find(k => !['NONE', 'AMBIGUOUS'].includes(k))));
    }});
    const resultAssessment = result.items[0].assessment;
    assert.equal(resultAssessment.classification_complete, true);
    assert.equal(resultAssessment.partner.choice, 3);
    assert.equal(resultAssessment.lines[0].decision, 'unresolved');
    assert.equal(resultAssessment.lines[0].tax.status, 'selected');
    assert.equal(resultAssessment.lines[0].tax_disposition, 'no_vat');
    assert.equal(resultAssessment.lines[1].decision, 'selected');
    assert.equal(result.items[0].reason, 'classification_has_unresolved_components');
  } finally {rmSync(folder, {recursive: true, force: true});}
});

test('reconciliation attempts every bank source beyond the public batch size and retains numeric-reference guards', async () => {
  const folder = mkdtempSync(join(tmpdir(), 'jev-direct-'));
  try {
    const banks = Array.from({length: 25}, (_, i) => ({id: i + 1, payment_ref: 'Booking date: 2026-11-11', date: '2026-11-11'}));
    const read = [];
    const result = await run({tool: 'reconcile', folder, limit: 2}, async message => {
      if (message.action === 'backlog') return {company: {id: 1}, banks, moves: [{id: 1, ref: '11'}],
        items: [{id: 2, move_id: [1], amount_residual: 100}], journals: []};
      if (message.action === 'rpc' && message.model === 'account.bank.statement.line') {read.push(message.args[0][0]); return [{id: message.args[0][0], is_reconciled: false}];}
      if (message.action === 'backlog_state') return {bank_ids: banks.map(b => b.id), item_ids: [2]};
      throw Error('Dates must not become payment matches');
    }, {evaluate: async () => {throw Error('No supported candidate should reach Jev');}});
    assert.equal(read.length, 25);
    assert.equal(result.items.length, 25);
    assert.equal(result.remaining_bank_ids.length, 25);
    assert.equal(result.backlog_complete, false);
    assert.equal(result.state, 'partial');
  } finally {rmSync(folder, {recursive: true, force: true});}
});

test('POS sale extracts once and classifies tender and economic origin before invoice accounts and taxes', async () => {
  const folder = mkdtempSync(join(tmpdir(), 'jev-direct-'));
  try {
    let extractions = 0;
    const result = await run({tool: 'pos', folder, documents: [doc], prepare_only: true}, async message => {
      if (message.action === 'context') return {...context, taxes: []};
      if (message.action === 'rpc') return [];
      if (message.action === 'checkpoint') return {saved: true};
      throw Error('Prepare-only POS must not mutate');
    }, {interpret: async input => {extractions++; assert.equal(input.mode, 'document'); return {
      documents: [{...bill(), kind: 'sales_receipt'}], source: {text: 'Tenant individual cash sale of services', pages: [1], complete: true, issues: [], components: []}};},
      evaluate: async (packet, options) => answered(packet, (name, q) => {
        if (options.node === 'pos_source_and_tender') return {form: 'sale', tender: 'cash', economicOrigin: 'service', tenderEvidence: doc.id}[name];
        if (options.node === 'pos_branch_route') return name === 'branch' ? 'sale' : doc.id;
        return Object.hasOwn(q.criteria, 'NO_VAT') ? 'NO_VAT' : Object.keys(q.criteria).find(k => !['NONE', 'AMBIGUOUS'].includes(k));
      })});
    assert.equal(extractions, 1);
    assert.equal(result.items[0].classification_complete, true);
    assert.equal(result.items[0].state, 'prepared');
    assert.equal(result.items[0].pos_classification.tender.choice, 'cash');
    assert.equal(result.items[0].pos_classification.economicOrigin.choice, 'service');
    assert.equal(result.items[0].assessment.lines[0].account_id, 601);
    assert.equal(typeof result.items[0].confidence, 'number');
    assert.deepEqual(result.items[0].remaining, ['native_tender_settlement']);
  } finally {rmSync(folder, {recursive: true, force: true});}
});

test('non-table POS components retain a missing row amount while later rows are fully classified', async () => {
  const {mapPosComponents} = await import('./pos-components.mjs');
  const folder = mkdtempSync(join(tmpdir(), 'jev-direct-'));
  const quote = value => ({value, quote: value, page: 1});
  try {
    const extraction = {pages: [1], text: 'Tenant settlement. One amount is unreadable. Bank proceeds EUR 90.',
      reference: quote('SET-001'), date: quote('2026-08-01'), date_iso: '2026-08-01', refund_quantity: null,
      components: [{description: quote('Unreadable collection'), amount: null, currency: quote('EUR'), related: null},
        {description: quote('Bank proceeds'), amount: quote('90'), currency: quote('EUR'), related: null, journal_identity: quote('Bank Main')}]};
    const decisions = createDecisions({folder, tool: 'pos'}, async (packet, options) => answered(packet, name => {
      if (name === 'owner') return 'yes';
      if (name === 'role') return 'bank_in';
      return {sale: 'NONE', journal: 'id_7', currency: 'id_2'}[name];
    }));
    const result = await mapPosComponents({document: doc, extraction, company: context.company, route: {branch: 'card_settlement'}, decisions,
      rpc: async model => model === 'account.journal' ? [{id: 7, name: 'Bank Main', default_account_id: [501]}] : [{id: 2, name: 'EUR'}]});
    assert.equal(result.classification_complete, true);
    assert.equal(result.input.rows.length, 2);
    assert.ok(result.input.rows[0].issues.includes('pos_source_amount_missing'));
    assert.equal(result.input.rows[1].value, 90);
    assert.equal(result.input.rows[1].account_id, 501);
    assert.deepEqual(result.input.rows[1].issues, []);
    assert.equal(result.issues.length, 1);
  } finally {rmSync(folder, {recursive: true, force: true});}
});

test('printed payment terms with an unprinted due date produce a finite packet and a native term selection', async () => {
  const folder = mkdtempSync(join(tmpdir(), 'jev-direct-'));
  try {
    const source = bill(); source.facts.payment_terms = fact('30 days');
    let termCalled = false;
    const result = await run({tool: 'invoice', folder, documents: [doc], prepare_only: true}, async message => {
      if (message.action === 'context') return {...context, taxes: [], paymentTerms: [{id: 7, name: '30 days'}], paymentTermLines: []};
      if (message.action === 'rpc') return [];
      if (message.action === 'checkpoint') return {saved: true};
      throw Error('Unexpected write');
    }, {interpret: async () => [source], evaluate: async (packet, options) => {
      if (options.node === 'invoice.payment_term.v2') {termCalled = true; assert.equal(packet.state.due, null);}
      return answered(packet, (name, q) => Object.hasOwn(q.criteria, 'NO_VAT') ? 'NO_VAT' :
        Object.keys(q.criteria).find(k => !['NONE', 'AMBIGUOUS'].includes(k)));
    }});
    assert.equal(termCalled, true);
    assert.equal(result.items[0].assessment.payment_terms.native_id, 7);
    assert.equal(result.items[0].state, 'prepared');
    assert.equal(result.plan.operations[0].steps[0].args[0].invoice_payment_term_id, 7);
    assert.equal(Object.hasOwn(result.plan.operations[0].steps[0].args[0], 'invoice_date_due'), false);
  } finally {rmSync(folder, {recursive: true, force: true});}
});

test('Gemini is the root for searchable PDFs too; routing and the invoice branch reuse one extraction', async () => {
  const folder = mkdtempSync(join(tmpdir(), 'jev-direct-'));
  try {
    const order = [];
    const result = await run({tool: 'document', folder, documents: [{...doc, text: 'Misleading embedded text: supporting document'}], prepare_only: true},
      async message => {
        if (message.action === 'context') return {...context, taxes: []};
        if (message.action === 'rpc') return [];
        if (message.action === 'checkpoint') return {saved: true};
        throw Error('Prepare-only must not mutate');
      }, {
        interpret: async input => {order.push('gemini'); assert.equal(input.mode, 'document'); return {
          documents: [bill()], source: {text: 'Original visually extracted invoice INV-0001', complete: true, issues: [], pages: [1]}};},
        evaluate: async (packet, options) => {
          order.push(options.node);
          if (options.node === 'document.workflow.v1') {
            assert.equal(packet.state.primaryDocument.text, 'Original visually extracted invoice INV-0001');
            return answered(packet, () => 'invoice');
          }
          return answered(packet, (name, q) => Object.hasOwn(q.criteria, 'NO_VAT') ? 'NO_VAT' :
            Object.keys(q.criteria).find(k => !['NONE', 'AMBIGUOUS'].includes(k)));
        },
      });
    assert.equal(order[0], 'gemini');
    assert.equal(order[1], 'document.workflow.v1');
    assert.equal(order.filter(x => x === 'gemini').length, 1);
    assert.equal(result.items[0].workflow, 'invoice');
    assert.equal(result.items[0].classification_complete, true);
    assert.equal(result.items[0].state, 'prepared');
  } finally {rmSync(folder, {recursive: true, force: true});}
});

test('weak generic routing still classifies every invoice component without executing its native plan', async () => {
  const folder = mkdtempSync(join(tmpdir(), 'jev-direct-'));
  try {
    const source = bill(); source.facts.payment_terms = fact('30 days');
    const nodes = [];
    const result = await run({tool: 'document', folder, documents: [doc], prepare_only: false}, async message => {
      if (message.action === 'context') return {...context, taxes: [], paymentTerms: [{id: 7, name: '30 days'}]};
      if (message.action === 'rpc') return [];
      if (message.action === 'checkpoint') return {saved: true};
      throw Error('A weak routing decision must not allow native mutations');
    }, {interpret: async () => ({documents: [source], source: {text: 'Invoice', complete: true, issues: [], pages: [1]}}),
      evaluate: async (packet, options) => {
        nodes.push(options.node);
        if (options.node === 'document.workflow.v1') return answered(packet, () => 'invoice', .6);
        return answered(packet, (name, q) => Object.hasOwn(q.criteria, 'NO_VAT') ? 'NO_VAT' :
          Object.keys(q.criteria).find(k => !['NONE', 'AMBIGUOUS'].includes(k)));
      }});
    assert.equal(result.items[0].classification_complete, true);
    assert.equal(result.items[0].state, 'needs_review');
    assert.equal(result.items[0].assessment.lines[0].account_id, 601);
    assert.equal(result.items[0].assessment.payment_terms.native_id, 7);
    assert.equal(result.items[0].routing_attention.reason, 'document_routing_requires_attention');
    assert.equal(result.plan.operations.length, 1);
    assert.ok(nodes.includes('invoice.payment_term.v2'));
  } finally {rmSync(folder, {recursive: true, force: true});}
});

test('payment at an undated delivery cannot use an invoice-date native term, while line classification completes', async () => {
  const folder = mkdtempSync(join(tmpdir(), 'jev-direct-'));
  try {
    const source = bill(); source.facts.payment_terms = fact('Virement à la livraison');
    const result = await run({tool: 'invoice', folder, documents: [doc], prepare_only: false}, async message => {
      if (message.action === 'context') return {...context, taxes: [], paymentTerms: [{id: 1, name: 'Immediate Payment'}]};
      if (message.action === 'rpc') return [];
      throw Error('No native write is supported without the payment event date');
    }, {interpret: async () => [source], evaluate: async packet => answered(packet, (name, q) =>
      name === 'trigger' ? 'external_event' : Object.hasOwn(q.criteria, 'NO_VAT') ? 'NO_VAT' :
        Object.keys(q.criteria).find(k => !['NONE', 'AMBIGUOUS'].includes(k)))});
    assert.equal(result.items[0].classification_complete, true);
    assert.equal(result.items[0].assessment.lines[0].account_id, 601);
    assert.equal(result.items[0].assessment.payment_terms.trigger, 'external_event');
    assert.equal(result.items[0].assessment.payment_terms.issues[0].reason, 'payment_event_date_missing');
    assert.equal(result.items[0].state, 'needs_review');
    assert.equal(result.plan.operations.length, 0);
  } finally {rmSync(folder, {recursive: true, force: true});}
});

test('native PCN groups lacking group labels expose actual installed account names', async () => {
  const {chooseInvoiceAccount} = await import('./vendor/invoice_account_hierarchy.mjs');
  const accounts = [{id: 9, code: '301000', name: 'Inventories of merchandise', account_type: 'asset_current'}];
  let parent = null;
  const result = await chooseInvoiceAccount({accounts, direction: 'purchase', description: 'Vehicle held for resale',
    sourcePart: {pages: [1], text: 'Purchased vehicle for resale'}}, {ask: async (packet, options) => {
    if (options.node.includes('.parent.')) parent = packet.questions.choice.criteria.g_3010;
    return answered(packet, (name, q) => Object.keys(q.criteria).find(k => !['NONE', 'AMBIGUOUS'].includes(k)));
  }});
  assert.equal(result.account_id, 9);
  assert.ok(parent.includes('301000 Inventories of merchandise'));
});
