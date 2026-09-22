import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync, mkdirSync, writeFileSync, rmSync, readFileSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry, upsertEvent, replayEvent, getEvent, listEvents} from '../workflow-runtime/index.mjs';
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

test('correspondence sees client-owned requests from earlier parked work and omits resolved ones', async t => {
  const f = fixture(t);
  f.registry.createCase({caseId: 'older-transaction', workflow: 'accounting-invoice', version: '1', data: {sourceIds: ['legacy']}});
  // A parked invoice waiting on a client document: replayable with a client request.
  await upsertEvent(f.registry, {id: 'older-transaction', kind: 'invoice.reconciliation', caseId: 'older-transaction',
    content: {moveId: 7, documentId: 'legacy'}, dependencies: ['document.classified']},
    {actor: 'test', projected: {bucket: 'replayable', reason: 'missing_invoice',
      detail: {owner: 'client', request: 'Please send invoice INV-7.'}}});
  let result = await runTenantJob({...f, ask: judge({accountingQuestion: true})});
  assert.equal(result.snapshot.clientRequests.length, 1);
  assert.equal(result.snapshot.clientRequests[0].caseId, 'older-transaction');
  // Replay runs the same immutable envelope against current information; it
  // can no longer wait on the client and the request leaves the snapshot.
  replayEvent(f.registry, 'older-transaction', {actor: 'operator:test', reason: 'Client confirmed nothing is coming'});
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


test('a repaired manifest adds documents without rewriting its routed email', async t => {
  const f = fixture(t);
  const {digest} = await import('./document_intake.mjs');
  const sourcePath = 'inbox/source.pdf', text = 'Synthetic invoice source';
  mkdirSync(join(f.workspace, 'inbox'));
  writeFileSync(join(f.workspace, sourcePath), text);
  f.job.message.attachments = [{filename: 'source.pdf', stored_path: sourcePath, sha256: digest(text), size: Buffer.byteLength(text), content_type: 'application/pdf'}];
  writeFileSync(f.jobPath, JSON.stringify(f.job));
  const manifest = join(f.jobPath, '..', 'document-extraction.json');
  writeFileSync(manifest, JSON.stringify({version: 999, attachments: []}));
  const first = await runTenantJob({...f, ask: judge({accountingWork: true})});
  const original = getEvent(f.registry, first.snapshot.mailCaseId);
  mkdirSync(join(f.jobPath, '..', 'document-extraction'));
  const textPath = join(f.jobPath, '..', 'document-extraction/source.txt');
  writeFileSync(textPath, text);
  writeFileSync(manifest, JSON.stringify({version: 2, attachments: [{source_path: sourcePath, sha256: digest(text), status: 'processed', detected_content_type: 'application/pdf', warnings: [], page_count: 1, embedded_text_path: textPath, ocr_text_paths: [], page_images: [], visual_review_status: 'not_reviewed'}]}));
  await runTenantJob({...f, ask: () => {throw Error('classification unavailable');}});
  assert.deepEqual(getEvent(f.registry, original.id).content, original.content);
  const documents = listEvents(f.registry, {kind: 'document.received'});
  assert.equal(documents.length, 1);
  assert.equal(documents[0].parentId, original.id);
  writeFileSync(textPath, text + '\nCorrected OCR extraction');
  await runTenantJob({...f, ask: () => {throw Error('classification unavailable');}});
  assert.equal(listEvents(f.registry, {kind: 'document.received'}).length, 2);
  assert.deepEqual(getEvent(f.registry, original.id).content, original.content);
});

test('received email and unsent reply are downloadable immutable correspondence artifacts',async t=>{
 const f=fixture(t);let calls=0;
 const options={...f,ask:judge({}),draftReply:async()=>{calls++;return {outcome:'drafted',subject:'Response',body:'Received your message.',addressed_requests:[]};}};
 await runTenantJob(options);
 const inbound=listEvents(f.registry,{kind:'email.routed'})[0].content.archive;
 const draft=listEvents(f.registry,{kind:'correspondence.drafted'})[0].content.archive;
 assert.match(inbound.path,/^archive\/correspondence\//);assert.match(readFileSync(join(f.workspace,inbound.path),'utf8'),/What is still needed/);
 assert.match(readFileSync(join(f.workspace,draft.path),'utf8'),/Draft correspondence — not sent/);
 await runTenantJob(options);assert.equal(calls,1);
 assert.deepEqual(listEvents(f.registry,{kind:'correspondence.drafted'})[0].content.archive,draft);
});
