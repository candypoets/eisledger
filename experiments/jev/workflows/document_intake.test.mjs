import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync, mkdirSync, writeFileSync, readFileSync, rmSync, symlinkSync, readdirSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {Registry, upsertEvent, runEventLoop, replayEvent, getEvent} from '../../../packages/workflow-runtime/index.mjs';
import {registerDocument, digest} from './document_intake.mjs';
import {documentArchive} from './document_archive.mjs';
import {eventCatalog} from '../../../packages/tenant-workflows/event_catalog.mjs';
import {currentCase} from '../../../packages/tenant-workflows/correspondence.mjs';

export function answer(request, overrides = {}) {
  const chosen = {kind:'bank_statement', companyRole:'account_holder', documentDate:'NONE', accountingPeriod:'NONE', periodBasis:'NONE', category: 'bank_statements', scope: 'tenant', completeness: 'single', ...overrides};
  return {answers: Object.fromEntries(Object.entries(request.questions).map(([name, question]) => [name, {
    choice: chosen[name], confidence: .99,
    probabilities: Object.fromEntries(Object.keys(question.criteria).map(key => [key, key === chosen[name] ? 1 : 0])),
  }]))};
}
function fixture(t) {
  const workspace = mkdtempSync(join(tmpdir(), 'document-intake-'));
  mkdirSync(join(workspace, 'inbox', 'message'), {recursive: true});
  const text = 'Bank statement for Example SARL. Account LU001. Date,Reference,Amount\n2026-09-01,Invoice A,10.00\n';
  const input = {messageId: '<document-1@example.invalid>', sourcePath: 'inbox/message/statement.csv',
    sourceHash: digest(text), text, company: {name: 'Example SARL'}};
  writeFileSync(join(workspace, input.sourcePath), text);
  const options = {path: join(workspace, 'internal/workflows/registry.sqlite'), tenantId: 'opaque-tenant', ledgerId: 'mock-ledger', companyId: 1};
  let registry = new Registry(options);
  const archive = documentArchive(workspace);
  let calls = 0;
  const f = {workspace, input, archive, get registry() { return registry; }, get calls() { return calls; },
    register(overrides = {}) { return registerDocument(registry, {...input, ...overrides}); },
    async run(caseId, ask = async request => answer(request)) {
      const extraction = registry.evidence(caseId).find(e => e.role === 'document');
      upsertEvent(registry, {id: `${caseId}:${extraction?.id ?? 'none'}`, kind: 'document.received', caseId,
        content: {documentId: caseId.slice('document:'.length), extractionId: extraction?.id ?? null}},
        {actor: 'test', catalog: eventCatalog});
      await runEventLoop(registry, eventCatalog, {actor: 'test',
        services: {ask: async request => { calls++; return ask(request); }, archive, workspace, rpc: null, admitAccounting: false}});
      return currentCase(registry, caseId);
    },
    async replay(caseId, ask = async request => answer(request), kind = 'document.classified') {
      const event = registry.get("SELECT id FROM domain_events WHERE case_id=? AND kind=? ORDER BY created_at DESC,id DESC LIMIT 1",
        caseId, kind)?.id;
      if (!event) throw Error(`No ${kind} event for ${caseId}`);
      replayEvent(registry, event, {actor: 'test', reason: 'retry publication'});
      await runEventLoop(registry, eventCatalog, {actor: 'test',
        services: {ask: async request => { calls++; return ask(request); }, archive, workspace, rpc: null, admitAccounting: false}});
      return currentCase(registry, caseId);
    },
    reopen() { registry.close(); registry = new Registry(options); },
  };
  t.after(() => { registry.close(); rmSync(workspace, {recursive: true, force: true}); });
  return f;
}
const node = (result, id) => result.nodes.find(n => n.id === id);

test('classification and publication survive reopen; duplicate intake and archive replay are idempotent', async t => {
  const f = fixture(t), id = f.register();
  const first = await f.run(id);
  assert.equal(node(first, 'classify').status, 'completed');
  assert.equal(node(first, 'archive').status, 'completed');
  assert.equal(node(first, 'readiness').reason, 'fiscal_period_resolution_required');
  const output = node(first, 'archive').output;
  const received = f.registry.get("SELECT id FROM domain_events WHERE case_id=? AND kind='document.received'", id);
  const classified = getEvent(f.registry, `${received.id}:classified`);
  assert.deepEqual(node(first, 'classify').output, classified.content.classification);
  assert.equal(getEvent(f.registry, received.id).result, null);
  assert.match(output.path, /^archive\/bank_statements\/undated\//);
  assert.equal(readFileSync(join(f.workspace, output.path), 'utf8'), f.input.text);
  f.reopen();
  const revision = f.registry.case(id).revision;
  assert.equal(f.register(), id);
  assert.equal(f.registry.case(id).revision, revision);
  const second = await f.replay(id, () => { throw Error('Archive replay must not reclassify'); });
  assert.equal(node(second, 'archive').status, 'completed');
  assert.equal(f.calls, 2);
  assert.equal(readdirSync(join(f.workspace, 'archive/bank_statements/undated')).length, 1);
});

test('uncertain classification is visible as needs_review, never a client request', async t => {
  const f = fixture(t), id = f.register();
  const result = await f.run(id, request => {
    const response = answer(request); if(response.answers.kind)response.answers.kind.confidence = .2; return response;
  });
  assert.match(node(result, 'archive').output.path, /^archive\/needs_review\/undated\//);
  assert.equal(node(result, 'document.review_required').status, 'failed');
  assert.equal(node(result, 'document.review_required').reason, 'uncertain_classification');
  assert.equal(node(result, 'document.review_required').owner, 'internal_review');
  assert.equal(node(result, 'document.review_required').request, null);
});

test('partial extraction and oversized inputs are not silently classified or truncated', async t => {
  for (const overrides of [{status: 'partial'}, {text: 'x'.repeat(260000)}]) {
    const f = fixture(t), id = f.register(overrides);
    const result = await f.run(id, () => { throw Error('No model call expected'); });
    assert.equal(f.calls, 0);
    assert.equal(node(result, 'document.review_required').status, 'failed');
    assert.equal(node(result, 'archive').status, 'completed');
  }
});

test('unrelated evidence stays private; payroll gets the required period subdivision', async t => {
  const f = fixture(t), id = f.register();
  const unrelated = await f.run(id, request => answer(request, {scope: 'unrelated'}));
  assert.equal(node(unrelated, 'readiness').status, 'completed');
  assert.equal(node(unrelated, 'readiness').reason, 'unrelated_document_retained_privately');
  assert.equal(node(unrelated, 'archive'), undefined);
  assert.equal(getEvent(f.registry, `${id}:classified:archived`), null);
  const payrollId = f.register({messageId: '<document-2@example.invalid>'});
  const payroll = await f.run(payrollId, request => answer(request, {kind:'payroll_inputs',companyRole:'employer',category: 'payroll_social'}));
  assert.match(node(payroll, 'archive').output.path, /^archive\/payroll_social\/undated\/undated\//);
});

test('changed OCR preserves extraction history and does not silently refile an archived document', async t => {
  const f = fixture(t), id = f.register();
  const original = await f.run(id);
  const archivePath = node(original, 'archive').output.path;
  f.register({text: f.input.text + 'Correction: mixed source'});
  const result = await f.run(id, request => answer(request, {completeness: 'mixed'}));
  assert.equal(node(result, 'readiness').reason, 'document_boundary_or_completeness_requires_review');
  assert.equal(node(result, 'archive').output.path, archivePath);
  assert.equal(f.registry.all('SELECT * FROM extractions').length, 2);
});

test('publication recovers a committed file after response loss', async t => {
  const f = fixture(t), id = f.register();
  const original = f.archive.copy;
  f.archive.copy = plan => { original(plan); throw Error('Lost response'); };
  const interrupted = await f.run(id);
  assert.equal(node(interrupted, 'readiness').reason, 'archive_publication_requires_review');
  f.reopen();
  f.archive.copy = original;
  const recovered = await f.replay(id);
  assert.equal(node(recovered, 'archive').status, 'completed');
  assert.equal(readdirSync(join(f.workspace, 'archive/bank_statements/undated')).length, 1);
});

test('tampered originals and symlinked destinations cannot publish', async t => {
  const f = fixture(t), id = f.register();
  writeFileSync(join(f.workspace, f.input.sourcePath), 'tampered');
  const tampered = await f.run(id);
  assert.equal(node(tampered, 'classify').status, 'failed');
  assert.equal(f.calls, 0);
  writeFileSync(join(f.workspace, f.input.sourcePath), f.input.text);
  mkdirSync(join(f.workspace, 'outside'));
  symlinkSync(join(f.workspace, 'outside'), join(f.workspace, 'archive'));
  const unsafe = await f.replay(id, undefined, 'document.received');
  assert.equal(node(unsafe, 'readiness').status, 'failed');
  assert.equal(node(unsafe, 'readiness').reason, 'archive_publication_requires_review');
  assert.deepEqual(readdirSync(join(f.workspace, 'outside')), []);
});

test('complete OCR supports classification while preserving its unverified visual provenance', async t => {
  const f = fixture(t), id = f.register({textKind: 'ocr'});
  const result = await f.run(id);
  assert.equal(node(result, 'readiness').reason, 'fiscal_period_resolution_required');
  assert.equal(node(result, 'classify').output.visualVerification, false);
  assert.equal(node(result, 'classify').output.textKind, 'ocr');
  assert.match(node(result, 'archive').output.path, /^archive\/bank_statements\/undated\//);
});

test('provider failure stays an execution failure, not missing client evidence', async t => {
  const f = fixture(t), id = f.register();
  const result = await f.run(id, () => { throw Error('Provider unavailable'); });
  assert.equal(node(result, 'classify').status, 'failed');
  assert.equal(getEvent(f.registry, `${id}:classified`), null);
  assert.equal(readFileSync(join(f.workspace, f.input.sourcePath), 'utf8'), f.input.text);
});

test('source dating and separate identity resolution archive payroll under its prior year and month',async t=>{
 const f=fixture(t);const text='Example SARL: letter dated 2026-02-15 about payroll December 2025.';
 writeFileSync(join(f.workspace,f.input.sourcePath),text);
 const id=f.register({text,sourceHash:digest(text),company:{name:'Example SARL',fiscalYearEnd:{month:12,day:31}}});
 const result=await f.run(id,request=>{
  if(!request.questions.accountingPeriod)return answer(request,{companyRole:'employer'});
  const options=request.questions.accountingPeriod.criteria;
  const month=Object.keys(options).find(k=>options[k].startsWith('month: December 2025'));
  const date=Object.keys(options).find(k=>options[k].startsWith('date: 2026-02-15'));
  return answer(request,{kind:'payroll_inputs',companyRole:'employer',category:'payroll_social',accountingPeriod:month,documentDate:date,periodBasis:'reporting_period'});
 });
 assert.equal(f.calls,2);assert.match(node(result,'archive').output.path,/^archive\/payroll_social\/2025\/2025-12\//);
 assert.equal(node(result,'readiness').status,'completed');
});
