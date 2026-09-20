import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync, mkdirSync, writeFileSync, rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry, defineWorkflow, runWorkflow} from '../workflow-runtime/index.mjs';
import {runTenantJob} from './engine.mjs';

function fixture(t) {
  const root = mkdtempSync(join(tmpdir(), 'tenant-workflow-'));
  const workspace = join(root, 'workspace'), jobPath = join(root, 'job.json');
  mkdirSync(workspace);
  const registry = new Registry({path: join(workspace, 'internal/workflows/registry.sqlite'), tenantId: 'tenant', ledgerId: 'fake-ledger', companyId: 1});
  const job = {id: 'job', tenant: {id: 'tenant'}, message: {external_message_id: '<one@synthetic.invalid>',
    subject: 'Question', body: 'What is still needed?', attachments: []}};
  writeFileSync(jobPath, JSON.stringify(job));
  writeFileSync(join(root, 'document-extraction.json'), JSON.stringify({version: 2, attachments: []}));
  t.after(() => {registry.close(); rmSync(root, {recursive: true, force: true});});
  return {registry, jobPath, workspace, company: {name: 'Example'}, job};
}
function judge(values) {
  return async packet => ({answers: Object.fromEntries(Object.keys(packet.questions).map(key => [key, {probability: values[key] ? 1 : 0}]))});
}

test('mail routing persists and unchanged replay avoids another decision', async t => {
  const f = fixture(t);
  const first = await runTenantJob({...f, ask: judge({accountingQuestion: true})});
  assert.equal(first.snapshot.routing.route, 'accounting');
  assert.deepEqual(first.snapshot.clientRequests, []);
  assert.ok(first.snapshot.internalBlockers.some(item => item.reason === 'tenant_odoo_connection_unavailable'));
  const second = await runTenantJob({...f, ask: () => {throw Error('Do not reroute unchanged message');}});
  assert.equal(second.snapshot.mailCaseId, first.snapshot.mailCaseId);
  assert.equal(second.snapshot.routing.route, 'accounting');
});

test('correspondence sees client-owned blockers from earlier cases and omits resolved ones', async t => {
  const f = fixture(t);
  const workflow = defineWorkflow({name: 'test-transaction', version: '1', nodes: [{id: 'invoice', branch: 'test.invoice',
    run: ctx => ctx.case.data.received ? {verified: true} : ctx.block('missing_invoice', {owner: 'client', request: 'Please send invoice INV-7.'})}]});
  f.registry.createCase({caseId: 'older-transaction', workflow: workflow.name, version: workflow.version, data: {received: false}});
  await runWorkflow(f.registry, workflow, {caseId: 'older-transaction', actor: 'test', expectedRevision: f.registry.case('older-transaction').revision});
  let result = await runTenantJob({...f, ask: judge({accountingQuestion: true})});
  assert.equal(result.snapshot.clientRequests.length, 1);
  assert.equal(result.snapshot.clientRequests[0].caseId, 'older-transaction');
  f.registry.reviseCase('older-transaction', {data: {received: true}, expectedRevision: f.registry.case('older-transaction').revision, reason: 'Document arrived'});
  await runWorkflow(f.registry, workflow, {caseId: 'older-transaction', actor: 'test', expectedRevision: f.registry.case('older-transaction').revision});
  result = await runTenantJob({...f, ask: judge({})});
  assert.deepEqual(result.snapshot.clientRequests, []);
});

test('spam is suppressed; ambiguous mail and provider failures still get a correspondence snapshot', async t => {
  const spam = fixture(t);
  const result = await runTenantJob({...spam, ask: judge({spam: true})});
  assert.equal(result.snapshot.delivery, 'suppress_spam');
  const ambiguous = fixture(t);
  const uncertain = await runTenantJob({...ambiguous, ask: async packet => ({answers: Object.fromEntries(Object.keys(packet.questions).map(key => [key, {probability: .5}]))})});
  assert.equal(uncertain.snapshot.delivery, 'reply');
  assert.equal(uncertain.snapshot.routing.route, 'needs_review');
  const failed = fixture(t);
  const failure = await runTenantJob({...failed, ask: () => {throw Error('Provider unavailable');}});
  assert.equal(failure.snapshot.delivery, 'reply');
  assert.deepEqual(failure.snapshot.clientRequests, []);
  assert.ok(failure.snapshot.internalBlockers.some(item => item.status === 'failed'));
});

test('a repaired extraction manifest clears its earlier import blocker', async t => {
  const f = fixture(t);
  const manifest = join(f.jobPath, '..', 'document-extraction.json');
  writeFileSync(manifest, JSON.stringify({version: 999, attachments: []}));
  let result = await runTenantJob({...f, ask: judge({accountingQuestion: true})});
  assert.ok(result.snapshot.internalBlockers.some(item => item.reason === 'evidence_import_failed'));
  writeFileSync(manifest, JSON.stringify({version: 2, attachments: []}));
  result = await runTenantJob({...f, ask: judge({accountingQuestion: true})});
  assert.ok(!result.snapshot.internalBlockers.some(item => item.reason === 'evidence_import_failed'));
});
