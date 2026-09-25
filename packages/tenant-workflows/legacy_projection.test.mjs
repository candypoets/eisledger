import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry, defineWorkflow, runWorkflow, getEvent, listEvents, eventAttempts} from '../workflow-runtime/index.mjs';
import {runTenantJob} from './engine.mjs';
import {projectLegacyExecution} from './legacy_projection.mjs';
import {registerDocument, digest} from './document_intake.mjs';

// v1 case/node state must survive the move to event execution: finalized
// legacy work is never re-executed (a completed v1 accounting execution
// projects as finalized p.received + terminal stage event, with its
// reconciliation/settlement successors), admitted-but-unexecuted work becomes
// ready, and blocked dependency-shaped work becomes replayable.
function legacyFixture(t) {
  const root = mkdtempSync(join(tmpdir(), 'legacy-projection-'));
  const workspace = join(root, 'workspace');
  mkdirSync(join(workspace, 'inbox/m1'), {recursive: true});
  const registry = new Registry({path: join(workspace, 'internal/workflows/registry.sqlite'),
    tenantId: 'tenant', ledgerId: 'ledger', companyId: 1});
  t.after(() => {registry.close(); rmSync(root, {recursive: true, force: true});});
  const company = {name: 'Example SARL'};
  const message = {subject: 'Old invoice', body: 'Please record.', attachments: [{filename: 'a.pdf', sha256: 'a'.repeat(64), contentType: null}]};
  const mailCaseId = 'mail:' + digest('<old@synthetic.invalid>');
  registry.createCase({caseId: mailCaseId, workflow: 'mail-intake', version: '1', data: {company, message}});
  const textA = 'Invoice OLD-1\nSeller: Supplier SARL\nCustomer: Example SARL\nTotal: 10.00\n';
  const textB = 'Invoice OLD-2\nSeller: Supplier SARL\nCustomer: Example SARL\nDate: 2025-01-02\nDue: 2025-02-02\nCurrency: EUR\nDescription: Consulting\nQuantity: 1\nUnit price: 20.00\nNet: 20.00\nTax: 0.00\nTotal: 20.00\n';
  writeFileSync(join(workspace, 'inbox/m1/a.pdf'), textA);
  writeFileSync(join(workspace, 'inbox/m1/b.pdf'), textB);
  const docA = registerDocument(registry, {messageId: '<old@synthetic.invalid>', sourcePath: 'inbox/m1/a.pdf',
    sourceHash: digest(textA), text: textA, company});
  const docB = registerDocument(registry, {messageId: '<old@synthetic.invalid>', sourcePath: 'inbox/m1/b.pdf',
    sourceHash: digest(textB), text: textB, company});
  registry.linkCases(mailCaseId, docA, 'supplied_evidence');
  registry.linkCases(mailCaseId, docB, 'supplied_evidence');
  return {root, workspace, registry, company, mailCaseId, docA, docB, textA, textB};
}

async function runLegacy(registry, caseId, nodes) {
  const workflow = defineWorkflow({name: registry.case(caseId).workflow, version: registry.case(caseId).version, nodes});
  await runWorkflow(registry, workflow, {caseId, actor: 'legacy', expectedRevision: registry.case(caseId).revision});
}

test('legacy v1 cases project into events without re-executing finalized work', async t => {
  const f = legacyFixture(t);
  const {registry, mailCaseId, docA, docB} = f;
  // Mail: routing completed; the requested-work gate was blocked internally.
  await runLegacy(registry, mailCaseId, [
    {id: 'route', branch: 'mail.routing', run: () => ({decisions: {accountingWork: true}, route: 'accounting'})},
    {id: 'requested-work', branch: 'mail.requested_work', requires: ['route'],
      run: ctx => ctx.block('tenant_odoo_connection_unavailable', {owner: 'internal_workflow'})},
  ]);
  // Document A: classified and archived, readiness blocked on fiscal dating;
  // its accounting case completed with a posted move.
  const classificationA = {sourceId: registry.evidence(docA)[0].id, sourceHash: digest(f.textA), kind: 'invoice',
    companyRole: 'buyer', category: 'purchase_invoices', scope: 'tenant', completeness: 'single',
    fiscalYear: null, period: null, reason: null};
  await runLegacy(registry, docA, [
    {id: 'classify', branch: 'document.classification', run: () => classificationA},
    {id: 'archive', branch: 'document.archive', requires: ['classify'],
      run: () => ({path: 'archive/purchase_invoices/undated/a.pdf', sha256: digest(f.textA)})},
    {id: 'readiness', branch: 'document.readiness', requires: ['classify', 'archive'],
      run: ctx => ctx.block('fiscal_period_resolution_required', {owner: 'internal_workflow'})},
  ]);
  const accountingA = `accounting:invoice:${digest('')}`;
  const caseA = (await import('../workflow-runtime/registry.mjs')).hash([digest(f.textA)]);
  const accountingIdA = `accounting:invoice:${caseA}`;
  registry.createCase({caseId: accountingIdA, workflow: 'accounting-invoice', version: '1', data: {sourceIds: [docA.slice('document:'.length)]}});
  registry.linkCases(docA, accountingIdA, 'accounting_source');
  await runLegacy(registry, accountingIdA, [
    {id: 'execute', branch: 'accounting.invoice', run: () => ({result: {id: 55, status: 'posted_verified'},
      records: [{model: 'account.move', id: 55, state: 'posted'}], needsReview: false, reason: null,
      summary: {kind: 'invoice', status: 'posted_verified', records: [{model: 'account.move', id: 55, state: 'posted'}], needsReview: false}})},
    {id: 'source-attachments', branch: 'accounting.source_attachments', requires: ['execute'], run: () => ({attachments: [{id: 88, sourceHash: digest(f.textA)}]})},
    {id: 'deliverables', branch: 'accounting.deliverables', requires: ['execute', 'source-attachments'],
      run: () => ({artifacts: [], summary: {kind: 'invoice', records: [], artifacts: []}})},
  ]);
  // Document B: classified and archived; accounting admitted but never executed.
  const classificationB = {sourceId: registry.evidence(docB)[0].id, sourceHash: digest(f.textB), kind: 'invoice',
    companyRole: 'buyer', category: 'purchase_invoices', scope: 'tenant', completeness: 'single',
    fiscalYear: null, period: null, reason: null};
  await runLegacy(registry, docB, [
    {id: 'classify', branch: 'document.classification', run: () => classificationB},
    {id: 'archive', branch: 'document.archive', requires: ['classify'],
      run: () => ({path: 'archive/purchase_invoices/undated/b.pdf', sha256: digest(f.textB)})},
    {id: 'readiness', branch: 'document.readiness', requires: ['classify', 'archive'],
      run: ctx => ctx.block('fiscal_period_resolution_required', {owner: 'internal_workflow'})},
  ]);

  assert.equal(projectLegacyExecution(registry, {actor: 'test'}), true);
  assert.equal(projectLegacyExecution(registry, {actor: 'test'}), false);

  const mail = getEvent(registry, mailCaseId);
  assert.equal(mail.bucket, 'finalized');
  assert.equal(mail.result.route, 'accounting');
  const gate = getEvent(registry, `${mailCaseId}:requested-work`);
  assert.equal(gate.bucket, 'failed');
  assert.equal(gate.reason, 'tenant_odoo_connection_unavailable');
  const extA = registry.evidence(docA).find(e => e.role === 'document').id;
  const receivedA = getEvent(registry, `${docA}:${extA}`);
  assert.equal(receivedA.bucket, 'finalized');
  assert.deepEqual(receivedA.result, classificationA);
  const classifiedA = getEvent(registry, `${docA}:${extA}:classified`);
  assert.equal(classifiedA.bucket, 'failed');
  assert.equal(classifiedA.reason, 'fiscal_period_resolution_required');
  assert.deepEqual(classifiedA.content.classification, classificationA);
  assert.deepEqual(classifiedA.tags, {run_id: 'legacy-projection', legacy_case_id: docA});
  const archivedA = getEvent(registry, `${docA}:${extA}:classified_1`);
  assert.equal(archivedA.bucket, 'finalized');
  assert.equal(archivedA.content.path, 'archive/purchase_invoices/undated/a.pdf');
  const receivedAccountingA = getEvent(registry, accountingIdA);
  assert.equal(receivedAccountingA.parentId, classifiedA.id);
  assert.equal(receivedAccountingA.kind, 'invoice.received');
  assert.equal(receivedAccountingA.bucket, 'finalized');
  assert.equal(receivedAccountingA.result, null);
  // The completed v1 execution collapses the decomposed chain: the terminal
  // recorded event is the first hierarchical child of the received event and
  // carries the full legacy output.
  const recordedA = getEvent(registry, `${accountingIdA}_1`);
  assert.equal(recordedA.kind, 'invoice.posted');
  assert.equal(recordedA.bucket, 'finalized');
  assert.equal(recordedA.parentId, accountingIdA);
  assert.equal(recordedA.result.records[0].id, 55);
  assert.equal(recordedA.result.attachments[0].id, 88);
  assert.deepEqual(recordedA.content, {documentId: docA.slice('document:'.length), sourceHash: digest(f.textA),
    ...recordedA.result});
  // The finalized posted invoice gains a ready invoice-driven reconciliation
  // as a child of the recorded event.
  const reconciliationA = getEvent(registry, `${accountingIdA}_1_1`);
  assert.equal(reconciliationA.bucket, 'ready');
  assert.equal(reconciliationA.kind, 'invoice.reconciliation');
  assert.equal(reconciliationA.parentId, `${accountingIdA}_1`);
  assert.deepEqual(reconciliationA.dependencies, ['payments.updated']);
  assert.deepEqual(reconciliationA.content, {moveId: 55, documentId: docA.slice('document:'.length)});
  // Document B's admitted accounting work is ready with its dossier linked.
  const caseB = (await import('../workflow-runtime/registry.mjs')).hash([digest(f.textB)]);
  const accountingIdB = `accounting:invoice:${caseB}`;
  const executeB = getEvent(registry, accountingIdB);
  assert.equal(executeB.bucket, 'ready');
  assert.equal(registry.case(accountingIdB).workflow, 'accounting-invoice');

  // A later tenant job runs the loop: finalized legacy work stays untouched
  // (no routing re-ask, no repost of A), admitted work (B) executes once,
  // and the synthesized reconciliation parks without payments.
  const jobPath = join(f.root, 'job.json');
  const job = {id: 'job-next', tenant: {id: 'tenant'}, message: {external_message_id: '<next@synthetic.invalid>',
    subject: 'Question', body: 'What is still needed?', attachments: []}};
  writeFileSync(jobPath, JSON.stringify(job));
  writeFileSync(join(f.root, 'document-extraction.json'), JSON.stringify({version: 2, attachments: []}));
  const calls = [], questions = [];
  let move, moveLine; const attachments = [];
  // A's finalized legacy move (id 55) is never re-created; the synthesized
  // reconciliation reads it as pre-existing posted state whatever the
  // dispatch order relative to B's chain.
  const legacyMove = {id: 55, ref: 'OLD-1', state: 'posted', payment_state: 'not_paid', amount_residual: 10,
    currency_id: [2, 'EUR'], company_id: [1, 'Example SARL'], partner_id: [3, 'Supplier SARL'], move_type: 'in_invoice'};
  const legacyLine = {id: 57, company_id: [1, 'Example SARL'], move_id: [55, 'OLD-1'], account_id: [5, 'Services'],
    partner_id: [3, 'Supplier SARL'], amount_residual: 10};
  const rpc = async (model, method, args = [], kwargs = {}) => {
    calls.push({model, method, args});
    if (model === 'res.company') return [{id: 1, name: 'Example SARL', currency_id: [2, 'EUR'], partner_id: [30, 'Example SARL']}];
    if (method === 'fields_get') return {acc_number: {}, partner_id: {}, currency_id: {}, company_id: {}, name: {}, description: {}, invoice_repartition_line_ids: {}, refund_repartition_line_ids: {}, type_tax_use: {}};
    if (model === 'res.currency') return [{id: 2, name: 'EUR'}];
    if (model === 'res.partner') return [{id: 3, name: 'Supplier SARL', company_id: [1, 'Example SARL']}];
    if (model === 'account.group') return [{id: 4, name: 'Services', code_prefix_start: '61', code_prefix_end: '61', parent_id: false}];
    if (model === 'account.account') return [{id: 5, name: 'Services', code: '610000', account_type: 'expense', company_id: [1, 'Example SARL']}];
    if (model === 'account.tax') return [{id: 6, name: 'Purchase VAT', company_id: [1, 'Example SARL'], invoice_repartition_line_ids: [], refund_repartition_line_ids: []}];
    if (model === 'account.fiscal.position') return [];
    if (model === 'account.move') {
      if (method === 'search_read') return move ? [move] : [];
      if (method === 'create') {
        const v = args[0];
        move = {...v, id: 56, company_id: [1, 'Example SARL'], partner_id: [3, 'Supplier SARL'], currency_id: [2, 'EUR'],
          invoice_line_ids: [58], state: 'draft', amount_untaxed: 20, amount_tax: 0, amount_total: 20, amount_residual: 20, payment_state: 'not_paid'};
        const l = v.invoice_line_ids[0][2];
        moveLine = {...l, id: 58, company_id: [1, 'Example SARL'], move_id: [56, 'Invoice'], account_id: [l.account_id, 'Services'], tax_ids: l.tax_ids[0][2], amount_residual: 20};
        return 56;
      }
      if (method === 'read') return [args[0][0] === 55 ? legacyMove : move];
      if (method === 'action_post') { move.state = 'posted'; return true; }
    }
    if (model === 'account.move.line') {
      if (method === 'search_read') {
        const moveFilter = (args[0] ?? []).find(d => Array.isArray(d) && d[0] === 'move_id')?.[2];
        if (moveFilter === 55) return [legacyLine];
        return moveLine && move ? [moveLine] : [];
      }
      if (method === 'read') return [moveLine];
    }
    if (model === 'account.bank.statement.line' && method === 'search_read') return [];
    if (model === 'ir.attachment') {
      if (method === 'search_read') return attachments;
      if (method === 'create') { const row = {...args[0], id: 89 + attachments.length}; attachments.push(row); return row.id; }
      if (method === 'read') return attachments.filter(a => args[0].includes(a.id));
    }
    throw Error(`Unexpected RPC ${model}.${method}`);
  };
  const ask = async (packet, {node} = {}) => {
    questions.push(node);
  if(node==='invoice.payment_single.v2')return {answers:{relationship:{choice:'payment',confidence:1,probabilities:{payment:1}}}};
    if (node === 'mail.routing.v1') return {answers: Object.fromEntries(Object.keys(packet.questions).map(k => [k, {probability: k === 'accountingQuestion' ? 1 : 0}]))};
    if (node === 'retrieve_invoice_context')
      return {answers: Object.fromEntries(Object.keys(packet.questions).map(k => [k, {choice: 'exclude', confidence: 1, probabilities: {exclude: 1, include: 0}}]))};
    const fixed = {coverage: 'covered', partner: 'id_3', group: 'id_4', tax_6: 'yes', account: 'id_5', tax: 'id_6'};
    const literal = {partner: 'Supplier SARL', reference: 'OLD-2', date: '2025-01-02', due: '2025-02-02', currency: 'EUR', description: 'Consulting', quantity: '1', unit_price: '20.00', net: '20.00', tax: '0.00', total: '20.00'};
    const answers = {};
    for (const [key, q] of Object.entries(packet.questions)) {
      let choice = node === 'invoice_source_inputs'
        ? Object.entries(q.criteria).find(([, v]) => v === literal[key])?.[0] ?? Object.keys(q.criteria)[1]
        : node === 'invoice_posting_scope' ? 'post' : fixed[key];
      assert.ok(Object.hasOwn(q.criteria, choice), `unhandled ${node}/${key}`);
      answers[key] = {choice, confidence: 1, probabilities: {[choice]: 1}};
    }
    return {answers};
  };
  const result = await runTenantJob({registry, jobPath, workspace: f.workspace, company: f.company, ask, rpc});
  // Old mail was never re-routed; B executed exactly once; A was not reposted.
  assert.equal(questions.filter(q => q === 'mail.routing.v1').length, 1);
  assert.equal(calls.filter(c => c.model === 'account.move' && c.method === 'create').length, 1);
  assert.equal(getEvent(registry, accountingIdB).bucket, 'finalized');
  const reconciliationAfter = getEvent(registry, `${accountingIdA}_1_1`);
  assert.equal(reconciliationAfter.bucket, 'replayable');
  assert.equal(reconciliationAfter.reason, 'no_matching_payment');
  // B posted exactly once; A's historical posting was never replayed.
  assert.equal(calls.filter(c => c.method === 'action_post').length, 1);
  assert.ok(calls.filter(c => c.method === 'action_post').every(c => c.args[0][0] === 56));
  // The snapshot surfaces the projected legacy state.
  assert.ok(result.snapshot.internalBlockers.some(b => b.reason === 'tenant_odoo_connection_unavailable'));
  assert.ok(result.snapshot.cases.some(c => c.id === accountingIdA && c.events.some(e => e.kind === 'invoice.posted' && e.bucket === 'finalized')));
});
