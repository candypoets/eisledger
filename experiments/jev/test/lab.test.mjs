import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, rmSync, symlinkSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';
import { experimental_evaluate as evaluate } from 'ai';
import { createGateway } from '@ai-sdk/gateway';
import { prepareCase, executePlan, metrics, bytes, sha256, MODEL } from '../core.mjs';

const here = dirname(dirname(fileURLToPath(import.meta.url)));
const sample = (task = 'document', input = {}) => ({ id: 'test', task,
  input: { text: 'Invoice F-001. Office supplies.', complete: true, sourceKind: 'embedded', ...input },
  expected: { kind: 'invoice' }, privateLabel: 'DO_NOT_SEND_EXPECTATIONS' });

function reply(questions, overrides = {}) {
  const answers = {}, confidence = {};
  for (const [id, question] of Object.entries(questions)) {
    if (question.type === 'boolean') answers[id] = { type: 'boolean', probability: overrides[id] ?? 0.01 };
    else {
      const choice = overrides[id] ?? Object.keys(question.criteria)[0];
      answers[id] = { type: 'choice', choice,
        probabilities: Object.fromEntries(Object.keys(question.criteria).map(k => [k, k === choice ? 1 : 0])) };
      confidence[id] = 0.97;
    }
  }
  return { answers, providerMetadata: { typesafe: { confidence } },
    usage: { inputTokens: 100, outputTokens: 0 } };
}

function stubGateway(transform = (q) => reply(q)) {
  const requests = [];
  const model = createGateway({ apiKey: 'test-private-key', fetch: async (url, init) => {
    const request = { url, headers: Object.fromEntries(new Headers(init.headers)), body: JSON.parse(init.body) };
    requests.push(request);
    return new Response(JSON.stringify(transform(request.body.questions)), { status: 200,
      headers: { 'content-type': 'application/json' } });
  } }).evaluationModel(MODEL);
  return { requests, model };
}

test('model sees only selected input and questions, never expected labels or provenance', () => {
  const plan = prepareCase({ ...sample(), provenance: { tenant: 'secret-label' } });
  const body = JSON.stringify(plan.packets[0].request);
  assert.ok(!body.includes('DO_NOT_SEND_EXPECTATIONS'));
  assert.ok(!body.includes('expected'));
  assert.ok(!body.includes('secret-label'));
  assert.equal(plan.source.sha256, sha256(sample().input.text));
});

test('standard-retention experiment explicitly omits the optional Pro control; default still enforces ZDR', async () => {
  assert.equal(prepareCase(sample()).packets[0].request.providerOptions.gateway.zeroDataRetention, true);
  const plan = prepareCase(sample(), { zeroDataRetention: false });
  assert.equal(plan.packets[0].request.providerOptions, undefined);
  const gateway = stubGateway();
  const result = await executePlan(plan, { ...gateway, evaluate });
  assert.equal(result.status, 'candidate_hint');
  assert.equal(gateway.requests[0].body.providerOptions?.gateway?.zeroDataRetention, undefined);
});

test('pinned SDK sends evaluation v4 through Gateway, keeps separate native confidence', async () => {
  const gateway = stubGateway();
  const events = [];
  const result = await executePlan(prepareCase(sample()), { ...gateway, evaluate,
    record: (kind, event) => events.push({ kind, event }) });
  assert.equal(result.status, 'candidate_hint');
  assert.equal(gateway.requests.length, 1);
  const req = gateway.requests[0];
  assert.equal(req.url, 'https://ai-gateway.vercel.sh/v4/ai/evaluation-model');
  assert.equal(req.headers['ai-model-id'], 'typesafe-ai/jev');
  assert.equal(req.headers['ai-evaluation-model-specification-version'], '4');
  assert.equal(req.body.providerOptions.gateway.zeroDataRetention, true);
  assert.equal(Object.keys(req.body.questions).length, 4);
  assert.equal(result.decisions.kind.segments[0].support, 1);
  assert.equal(result.decisions.kind.segments[0].nativeConfidence, 0.97);
  assert.equal(result.calls[0].result.usage.inputTokens, 100);
  assert.deepEqual(events.map(e => e.kind), ['request', 'response']);
  assert.ok(!JSON.stringify(events).includes('test-private-key'));
});

test('malformed Gateway probabilities are rejected by the actual SDK', async () => {
  const gateway = stubGateway(q => {
    const result = reply(q); result.answers.kind.probabilities.credit_note = 0.8; return result;
  });
  const result = await executePlan(prepareCase(sample()), { ...gateway, evaluate });
  assert.equal(result.status, 'fallback');
  assert.equal(result.calls[0].status, 'error');
  assert.equal(gateway.requests.length, 1);
});

test('missing Choice distribution or native confidence cannot become an accepted hint', async () => {
  for (const field of ['probabilities', 'confidence']) {
    const gateway = stubGateway(q => {
      const result = reply(q);
      if (field === 'probabilities') delete result.answers.kind.probabilities;
      else delete result.providerMetadata.typesafe.confidence;
      return result;
    });
    const result = await executePlan(prepareCase(sample()), { ...gateway, evaluate });
    assert.equal(result.status, 'fallback');
    assert.equal(result.decisions.kind.accepted, false);
  }
});

test('batched and separate experiments ask identical questions; labels remain identical', async () => {
  const one = stubGateway(), many = stubGateway();
  const plan = prepareCase(sample());
  const a = await executePlan(plan, { ...one, evaluate });
  const b = await executePlan(plan, { ...many, evaluate, mode: 'separate' });
  assert.equal(one.requests.length, 1);
  assert.equal(many.requests.length, 4);
  assert.deepEqual(a.decisions, b.decisions);
  assert.deepEqual(Object.assign({}, ...many.requests.map(r => r.body.questions)), one.requests[0].body.questions);
});

test('mixed email intent preserves both payroll and bookkeeping', async () => {
  const gateway = stubGateway(q => reply(q, { payroll: 0.99, bookkeeping: 0.99 }));
  const result = await executePlan(prepareCase(sample('email')), { ...gateway, evaluate });
  assert.equal(result.decisions.payroll.value, true);
  assert.equal(result.decisions.bookkeeping.value, true);
  assert.equal(result.decisions.external_action.value, false);
});

test('blank images skip the provider and incomplete/OCR inputs retain fallback', async () => {
  for (const input of [{ text: '' }, { complete: false }, { sourceKind: 'ocr' }]) {
    const gateway = stubGateway();
    const result = await executePlan(prepareCase(sample('document', input)), { ...gateway, evaluate });
    assert.equal(result.status, 'fallback');
    if (input.text === '') assert.equal(gateway.requests.length, 0);
    else assert.ok(Object.values(result.decisions).every(d => !d.accepted));
  }
});

test('uncertain probabilities and unknown categories remain fallback', async () => {
  for (const override of [{ paid_hours_stated: 0.5 }, { kind: 'other_or_unclear' }]) {
    const gateway = stubGateway(q => reply(q, override));
    const result = await executePlan(prepareCase(sample()), { ...gateway, evaluate });
    assert.equal(result.status, 'fallback');
  }
});

test('rounded Boolean probabilities accept both 90 percent boundaries without relaxing the threshold', async () => {
  for (const [probability, accepted] of [[0.1, true], [0.9, true], [0.11, false], [0.89, false]]) {
    const gateway = stubGateway(q => reply(q, { paid_hours_stated: probability }));
    const result = await executePlan(prepareCase(sample()), { ...gateway, evaluate });
    assert.equal(result.decisions.paid_hours_stated.accepted, accepted, String(probability));
  }
});

test('recognized instruction injection is flagged despite confident document classification', async () => {
  const gateway = stubGateway(q => reply(q, { classification_instruction: 0.99 }));
  const result = await executePlan(prepareCase(sample()), { ...gateway, evaluate });
  assert.equal(result.status, 'fallback');
  assert.ok(result.reasons.includes('classification_instruction_detected'));
});

test('large document windows cover every original byte without broken Unicode or over-budget requests', () => {
  const text = 'FACTURE. Texte français € 😀 "quoted" \\ separator\n'.repeat(600);
  const plan = prepareCase(sample('document', { text }), { strategy: 'windows', maxRequestBytes: 6000 });
  assert.ok(plan.packets.length > 1);
  assert.equal(plan.packets[0].source.startByte, 0);
  let covered = 0;
  for (const p of plan.packets) {
    assert.ok(bytes(p.request) <= 6000);
    assert.ok(p.source.startByte <= covered);
    assert.ok(p.source.endByte > covered);
    assert.equal(Buffer.from(text).subarray(p.source.startByte, p.source.endByte).toString(), p.request.state.text);
    covered = p.source.endByte;
  }
  assert.equal(covered, Buffer.byteLength(text));
});

test('whole mode never silently truncates; only documents may use windows', () => {
  for (const task of ['document', 'email', 'issue', 'span']) {
    const c = sample(task, { text: 'irrelevant '.repeat(4000) + 'Value 001', targetRole: 'value' });
    assert.equal(prepareCase(c).packets.length, 0);
    if (task !== 'document') assert.equal(prepareCase(c, { strategy: 'windows' }).packets.length, 0);
  }
});

test('explicit larger byte budget preserves the complete source rather than claiming the default cap is a model limit', () => {
  const text = 'ordinary appendix '.repeat(2700) + ' Paid hours 173.';
  const c = sample('document', { text });
  assert.equal(prepareCase(c, { maxRequestBytes: 24000 }).packets.length, 0);
  const plan = prepareCase(c, { maxRequestBytes: 60000 });
  assert.equal(plan.packets.length, 1);
  assert.equal(plan.packets[0].request.state.text, text);
  assert.ok(bytes(plan.packets[0].request) <= 60000);
  assert.throws(() => prepareCase(c, { maxRequestBytes: 64001 }), /byte cap/);
});

test('exceeding window limit returns no incomplete prefix plan', () => {
  const plan = prepareCase(sample('document', { text: 'a'.repeat(150_000) }), { strategy: 'windows', maxRequestBytes: 6000 });
  assert.equal(plan.packets.length, 0);
  assert.ok(plan.reasons.includes('window_limit'));
});

test('conflicting segment classes cannot be reduced to a majority vote', async () => {
  let n = 0;
  const gateway = stubGateway(q => reply(q, { kind: n++ === 0 ? 'invoice' : 'tax_card' }));
  const plan = prepareCase(sample('document', { text: 'document text '.repeat(1800) }), { strategy: 'windows' });
  const result = await executePlan(plan, { ...gateway, evaluate });
  assert.ok(plan.packets.length > 1);
  assert.equal(result.status, 'fallback');
  assert.equal(result.decisions.kind.value, null);
  assert.ok(result.reasons.includes('segment_disagreement'));
});

test('span selection copies exact bytes including zeros, accents before token, and punctuation', async () => {
  const text = 'Référence: INV-000042; internal BILL/2026/17.';
  const plan = prepareCase(sample('span', { text, targetRole: 'original invoice reference' }));
  const candidate = plan.packets[0].candidates.find(c => c.text === 'INV-000042');
  const gateway = stubGateway(q => reply(q, { value: candidate.id }));
  const result = await executePlan(plan, { ...gateway, evaluate });
  assert.equal(result.decisions.value.value, 'INV-000042');
  const { startByte, endByte } = result.decisions.value.sourceSpan;
  assert.equal(Buffer.from(text).subarray(startByte, endByte).toString(), 'INV-000042');
});

test('span candidate limits and absent values do not invent strings', async () => {
  const over = prepareCase(sample('span', { text: Array.from({ length: 255 }, (_, i) => `A${i}`).join(' '), targetRole: 'reference' }));
  assert.deepEqual(over.reasons, ['candidate_limit']);
  const gateway = stubGateway(q => reply(q, { value: 'unclear_or_absent' }));
  const plan = prepareCase(sample('span', { targetRole: 'unstated identifier' }));
  const result = await executePlan(plan, { ...gateway, evaluate });
  assert.equal(result.status, 'fallback');
  assert.equal(result.decisions.value.value, null);
});

test('contextual candidates retain distinct Unicode source occurrences and exclude occurrence labels', async () => {
  const text = 'é 😀 Standard hours 173; paid hours 173; theoretical hours 173.';
  const plan = prepareCase({ ...sample('span', { text, targetRole: 'paid hours' }),
    expectedSourceSpan: { privateLabel: 'NEVER_SEND_THIS' } }, { spanMode: 'context' });
  assert.equal(plan.questionVersion, 'eisledger-jev-span-context-1');
  assert.equal(plan.packets[0].candidates.length, 3);
  const request = plan.packets[0].request;
  assert.equal(request.state.text, text);
  assert.ok(!JSON.stringify(request).includes('NEVER_SEND_THIS'));
  assert.equal(request.state.candidates[1].token, '173');
  assert.match(request.state.candidates[1].before, /paid hours $/);
  for (const c of plan.packets[0].candidates) {
    assert.equal(Buffer.from(text).subarray(c.startByte, c.endByte).toString(), c.text);
    assert.ok(!c.before.includes('\ufffd') && !c.after.includes('\ufffd'));
  }
  const gateway = stubGateway(q => reply(q, { value: 'c1' }));
  const result = await executePlan(plan, { ...gateway, evaluate });
  assert.equal(result.decisions.value.sourceSpan.startByte, Buffer.byteLength('é 😀 Standard hours 173; paid hours '));
  assert.equal(result.decisions.value.value, '173');
  assert.ok(bytes(request) <= 12000);
});

test('candidate context counts against the request cap and cannot silently omit candidates', () => {
  const text = Array.from({ length: 90 }, (_, i) => `ordinary source label ${i}`).join('; ');
  const c = sample('span', { text, targetRole: 'one source value' });
  assert.equal(prepareCase(c, { maxRequestBytes: 24000 }).packets.length, 1);
  const plan = prepareCase(c, { spanMode: 'context', maxRequestBytes: 12000 });
  assert.equal(plan.packets.length, 0);
  assert.ok(plan.reasons.includes('request_byte_limit'));
});

test('provider failure is recorded once, sanitized, and stops separate-call execution', async () => {
  let count = 0;
  const events = [];
  const result = await executePlan(prepareCase(sample()), { mode: 'separate', model: {},
    evaluate: async options => {
      count++; assert.equal(options.maxRetries, 0);
      throw Object.assign(new Error('Bearer PRIVATE_SECRET and private document'), { statusCode: 429 });
    }, record: (kind, event) => events.push({ kind, event }) });
  assert.equal(count, 1);
  assert.equal(result.status, 'fallback');
  assert.equal(result.calls[0].error.statusCode, 429);
  assert.ok(!JSON.stringify(events).includes('PRIVATE_SECRET'));
  assert.equal(events[0].kind, 'request');
});

test('billing-setup failures retain only the fixed actionable reason', async () => {
  const result = await executePlan(prepareCase(sample()), { model: {}, evaluate: async () => {
    throw Object.assign(new Error('AI Gateway requires a valid credit card on file. PRIVATE_KEY'),
      { name: 'GatewayInternalServerError', statusCode: 403 });
  } });
  assert.equal(result.calls[0].error.reason, 'gateway_customer_verification_required');
  assert.ok(!JSON.stringify(result).includes('PRIVATE_KEY'));
});

test('metrics expose confident errors, false negatives and skipped labels without claiming complete usage', async () => {
  const a = sample('email'); a.expected = { payroll: true, bookkeeping: false };
  const gateway = stubGateway(q => reply(q, { payroll: 0.01, bookkeeping: 0.99 }));
  const result = await executePlan(prepareCase(a), { ...gateway, evaluate });
  const b = sample('document', { text: '' });
  const skipped = await executePlan(prepareCase(b), { ...gateway, evaluate });
  const report = metrics([a, b], [result, skipped]);
  const m = report.byTask['development/email'];
  assert.equal(m.acceptedWrong, 2);
  assert.equal(m.falseNegatives, 1);
  assert.equal(m.falsePositives, 1);
  assert.equal(m.brierCount, 2);
  assert.equal(report.byTask['development/document'].answered, 0);
  assert.equal(report.byTask['development/document'].labels, 1);
  assert.equal(metrics([], []).reportedInputTokens, null);
});

test('offline comparison flags an accepted wrong occurrence even when the copied value matches', async t => {
  const root = mkdtempSync(join(tmpdir(), 'eisledger-jev-occurrence-'));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const c = sample('span', { text: 'Paid hours 173; theoretical hours 173.', targetRole: 'theoretical hours' });
  c.expected = { value: '173' };
  const plan = prepareCase(c);
  const expected = plan.packets[0].candidates[1];
  c.expectedSourceSpan = { startByte: expected.startByte, endByte: expected.endByte };
  const gateway = stubGateway(q => reply(q, { value: 'c0' }));
  const result = await executePlan(plan, { ...gateway, evaluate });
  mkdirSync(join(root, '0000'));
  writeFileSync(join(root, 'manifest.json'), JSON.stringify({ samples: [c], cases: 1, mode: 'batched' }));
  writeFileSync(join(root, '0000', 'result.json'), JSON.stringify(result));
  writeFileSync(join(root, 'report.json'), JSON.stringify({ evaluatedCases: 1, metrics: metrics([c], [result]) }));
  const analysis = spawnSync(process.execPath, ['compare.mjs', root], { cwd: here, encoding: 'utf8' });
  assert.equal(analysis.status, 0, analysis.stderr);
  const run = JSON.parse(analysis.stdout).runs[0];
  assert.equal(run.totals.correct, 1);
  assert.equal(run.totals.acceptedWrong, 0);
  assert.deepEqual(run.sourceSpans, { labeled: 1, correct: 0, accepted: 1, acceptedWrong: 1 });
  assert.equal(run.costs.reportedUsd, null);
  assert.equal(run.costs.complete, false);
});

test('CLI rejects a mislabeled source byte range before provider setup', t => {
  const root = mkdtempSync(join(tmpdir(), 'eisledger-jev-label-'));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const c = sample('span', { text: 'Paid hours 173.', targetRole: 'paid hours' });
  c.expected = { value: '173' };
  c.expectedSourceSpan = { startByte: 0, endByte: 3 };
  const cases = join(root, 'cases.jsonl');
  writeFileSync(cases, JSON.stringify(c) + '\n');
  const run = spawnSync(process.execPath, ['run.mjs', 'plan', '--cases', cases], { cwd: here, encoding: 'utf8' });
  assert.equal(run.status, 1);
  assert.match(run.stderr, /Source-span label must point to the exact expected source bytes/);
});

test('checked-in corpus plans without a key, and live execution requires explicit configuration', () => {
  const env = { ...process.env }; delete env.AI_GATEWAY_API_KEY; delete env.EISLEDGER_JEV_KEY_FILE;
  const plan = spawnSync(process.execPath, ['run.mjs', 'plan'], { cwd: here, env, encoding: 'utf8' });
  assert.equal(plan.status, 0, plan.stderr);
  assert.equal(JSON.parse(plan.stdout).cases, 40);
  const run = spawnSync(process.execPath, ['run.mjs', 'run', '--out', '/unused-no-key'], { cwd: here, env, encoding: 'utf8' });
  assert.equal(run.status, 1);
  assert.match(run.stderr, /Configure AI_GATEWAY_API_KEY/);
});

test('retained-job snapshot uses temporary evidence, checks hashes and refuses cross-root sources', t => {
  const root = mkdtempSync(join(tmpdir(), 'eisledger-jev-test-'));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const tenant = 'tnt_' + 'a'.repeat(20), jobId = 'job_' + 'b'.repeat(20);
  const workspace = join(root, 'tenants', tenant, 'workspace'), jobDir = join(root, 'job');
  mkdirSync(join(workspace, 'inbox'), { recursive: true });
  mkdirSync(join(jobDir, 'document-extraction'), { recursive: true });
  const raw = Buffer.from('%PDF-1.4 synthetic test');
  writeFileSync(join(workspace, 'inbox', 'test.pdf'), raw);
  writeFileSync(join(jobDir, 'document-extraction', 'embedded.txt'), 'Synthetic invoice 001');
  const attachment = { filename: 'test.pdf', stored_path: 'inbox/test.pdf', sha256: sha256(raw), size: raw.length };
  const job = { id: jobId, tenant: { id: tenant, simulation_mode: true }, message: { body: 'Test mail', attachments: [attachment] } };
  writeFileSync(join(jobDir, 'job.json'), JSON.stringify(job));
  const manifest = { attachments: [{ ...attachment, source_path: attachment.stored_path,
    status: 'processed', warnings: [], page_count: 1, embedded_text_path: '/run/job/document-extraction/embedded.txt' }] };
  writeFileSync(join(jobDir, 'document-extraction.json'), JSON.stringify(manifest));
  const run = out => spawnSync(process.execPath, ['snapshot-job.mjs', '--job-dir', jobDir, '--workspace', workspace, '--out', out], { cwd: here, encoding: 'utf8' });
  const good = run(join(root, 'snapshot'));
  assert.equal(good.status, 0, good.stderr);
  const cases = readFileSync(join(root, 'snapshot', 'cases.jsonl'), 'utf8').trim().split('\n').map(JSON.parse);
  assert.equal(cases.length, 2);
  assert.deepEqual(cases[1].expected, {});
  assert.equal(cases[1].provenance.sourceSha256, sha256(raw));
  writeFileSync(join(workspace, 'inbox', 'test.pdf'), 'tampered');
  assert.notEqual(run(join(root, 'bad-digest')).status, 0);
  writeFileSync(join(workspace, 'inbox', 'test.pdf'), raw);
  writeFileSync(join(root, 'outside.txt'), 'outside');
  rmSync(join(jobDir, 'document-extraction', 'embedded.txt'));
  symlinkSync(join(root, 'outside.txt'), join(jobDir, 'document-extraction', 'embedded.txt'));
  assert.notEqual(run(join(root, 'bad-link')).status, 0);
});
