import { mkdirSync, readFileSync, writeFileSync, statSync, lstatSync } from 'node:fs';
import { resolve, dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { MODEL, prepareCase, executePlan, metrics, sha256, bytes } from './core.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const { values, positionals } = parseArgs({ allowPositionals: true, options: {
  cases: { type: 'string', default: join(here, 'fixtures/cases.jsonl') },
  strategy: { type: 'string', default: 'whole' },
  mode: { type: 'string', default: 'batched' },
  'span-mode': { type: 'string', default: 'token' },
  'max-request-bytes': { type: 'string', default: '12000' },
  'max-calls': { type: 'string', default: '200' },
  repeat: { type: 'string', default: '1' },
  limit: { type: 'string' },
  out: { type: 'string' },
  'standard-retention': { type: 'boolean', default: false },
  help: { type: 'boolean' },
} });

function positiveInteger(value, max) {
  const n = Number(value);
  if (!Number.isInteger(n) || n < 1 || n > max) throw new Error(`Expected integer from 1 to ${max}`);
  return n;
}

function save(path, value) {
  writeFileSync(path, JSON.stringify(value, null, 2) + '\n', { flag: 'wx', mode: 0o600, flush: true });
}

async function main() {
  if (values.help) {
    console.log('node run.mjs plan|run [--cases FILE.jsonl] [--strategy whole|windows] [--mode batched|separate] [--span-mode token|context] [--limit N] [--repeat N] [--max-calls N] [--max-request-bytes N] [--standard-retention] [--out NEW_DIRECTORY]');
    return;
  }
  const command = positionals[0] ?? 'plan';
  if (positionals.length > 1 || !['plan', 'run'].includes(command)) throw new Error('Use plan or run');
  if (!['batched', 'separate'].includes(values.mode)) throw new Error('Unknown question mode');
  const corpusBytes = readFileSync(values.cases);
  const corpus = corpusBytes.toString('utf8').split('\n').filter(l => l.trim()).map(l => JSON.parse(l));
  if (!corpus.length || new Set(corpus.map(c => c.id)).size !== corpus.length) throw new Error('Require nonempty corpus with unique case IDs');
  const selection = values.limit ? corpus.slice(0, positiveInteger(values.limit, 1000)) : corpus;
  const samples = Array.from({ length: positiveInteger(values.repeat, 10) }, () => selection).flat();
  const zeroDataRetention = !values['standard-retention'];
  const plans = samples.map(c => prepareCase(c, { strategy: values.strategy, maxRequestBytes: Number(values['max-request-bytes']), zeroDataRetention, spanMode: values['span-mode'] }));
  for (const [index, sample] of samples.entries()) {
    if (Object.hasOwn(sample, 'expectedSourceSpan')) {
      if (sample.task !== 'span') throw new Error('Source-span labels require a span task');
      const span = sample.expectedSourceSpan;
      if (span === null) {
        if (sample.expected?.value !== null) throw new Error('An absent source span must have a null value label');
      } else if (!Number.isInteger(span?.startByte) || !Number.isInteger(span?.endByte) ||
        span.startByte < 0 || span.endByte <= span.startByte || span.endByte > Buffer.byteLength(sample.input.text) ||
        Buffer.from(sample.input.text).subarray(span.startByte, span.endByte).toString('utf8') !== sample.expected?.value) {
        throw new Error('Source-span label must point to the exact expected source bytes');
      }
    }
    if (sample.expected !== undefined && (!sample.expected || Array.isArray(sample.expected) || typeof sample.expected !== 'object')) throw new Error('Expected labels must be an object');
    const questions = plans[index].packets[0]?.request.questions;
    for (const [key, expected] of Object.entries(sample.expected ?? {})) {
      // Skipped cases may have no request, but labels still must be JSON primitives.
      if (expected !== null && !['string', 'boolean'].includes(typeof expected)) throw new Error('Invalid expected label');
      if (!questions) continue;
      const q = questions[key];
      if (!q || (q.type === 'boolean' && typeof expected !== 'boolean') ||
        (q.type === 'choice' && sample.task !== 'span' && !Object.hasOwn(q.criteria, expected))) throw new Error('Label does not match the question contract');
    }
  }
  const plannedCalls = plans.reduce((n, p) => n + p.packets.reduce((sum, packet) =>
    sum + (values.mode === 'separate' ? Object.keys(packet.request.questions).length : 1), 0), 0);
  if (plannedCalls > positiveInteger(values['max-calls'], 5000)) throw new Error(`Plan needs ${plannedCalls} calls; exceeds --max-calls`);
  const planReport = { version: 1, command, model: MODEL, corpusSha256: sha256(corpusBytes),
    cases: samples.length, uniqueCases: selection.length, repeats: Number(values.repeat),
    mode: values.mode, strategy: values.strategy, spanMode: values['span-mode'], plannedCalls, zeroDataRetention, maxRequestBytes: Number(values['max-request-bytes']),
    largestRequestBytes: Math.max(0, ...plans.flatMap(p => p.packets.map(packet => bytes(packet.request)))),
    skipped: plans.filter(p => !p.packets.length).map(p => ({ id: p.id, reasons: p.reasons })),
    note: 'Byte counts are a conservative lab budget, not Jev tokenizer measurements. No measured savings until live evaluation.' };
  if (command === 'plan') { console.log(JSON.stringify(planReport, null, 2)); return; }
  if (!values.out) throw new Error('run requires --out NEW_DIRECTORY');
  let apiKey = process.env.AI_GATEWAY_API_KEY;
  const keyFile = process.env.EISLEDGER_JEV_KEY_FILE;
  if (apiKey && keyFile) throw new Error('Choose AI_GATEWAY_API_KEY or EISLEDGER_JEV_KEY_FILE');
  if (keyFile) {
    if (lstatSync(keyFile).isSymbolicLink() || !statSync(keyFile).isFile() || (statSync(keyFile).mode & 0o077)) {
      throw new Error('Key file must be a regular private file (mode 0600 or 0400)');
    }
    apiKey = readFileSync(keyFile, 'utf8').trim();
  }
  if (!apiKey?.trim()) throw new Error('Configure AI_GATEWAY_API_KEY or EISLEDGER_JEV_KEY_FILE before running');
  const { experimental_evaluate: evaluate } = await import('ai');
  const { createGateway } = await import('@ai-sdk/gateway');
  const model = createGateway({ apiKey }).evaluationModel(MODEL);
  const out = resolve(values.out);
  // Exclusive directory prevents accidental replay/resumption of a paid run.
  mkdirSync(out, { mode: 0o700 });
  const versions = Object.fromEntries(['ai', '@ai-sdk/gateway'].map(name => [name,
    JSON.parse(readFileSync(join(here, 'node_modules', name, 'package.json'), 'utf8')).version]));
  save(join(out, 'manifest.json'), { ...planReport, versions, startedAt: new Date().toISOString(),
    sdkLockSha256: sha256(readFileSync(join(here, 'package-lock.json'))),
    sourceHashes: Object.fromEntries(['run.mjs', 'core.mjs', 'questions.mjs'].map(f => [f, sha256(readFileSync(join(here, f)))])),
    policy: { retries: 0, timeoutMs: 15000, zeroDataRetention }, samples });
  const results = [];
  const started = performance.now();
  for (const [index, plan] of plans.entries()) {
    const caseDir = join(out, String(index).padStart(4, '0'));
    mkdirSync(caseDir, { mode: 0o700 });
    save(join(caseDir, 'plan.json'), plan);
    const result = await executePlan(plan, { evaluate, model, mode: values.mode,
      record: (kind, event) => save(join(caseDir, `${String(event.sequence).padStart(3, '0')}-${kind}.json`), event) });
    results.push(result);
    save(join(caseDir, 'result.json'), result);
    console.log(JSON.stringify({ case: plan.id, status: result.status, calls: result.calls.length, reasons: result.reasons }));
    // A bad key, exhausted budget or outage should not spend the remaining run budget.
    if (result.calls.some(c => c.status === 'error')) break;
  }
  const finished = results.length === plans.length;
  const providerError = results.some(r => r.calls.some(c => c.status === 'error'));
  const report = { ...planReport, state: providerError ? 'stopped_on_provider_error' : 'finished',
    evaluatedCases: results.length, unevaluatedCases: samples.length - results.length,
    elapsedMs: performance.now() - started, metrics: metrics(samples.slice(0, results.length), results),
    finishedAt: new Date().toISOString() };
  save(join(out, 'report.json'), report);
  console.log(JSON.stringify(report, null, 2));
  if (!finished || report.metrics.errors) process.exitCode = 1;
}

main().catch(error => {
  // No SDK errors reach here: evaluation errors are handled without their text.
  console.error(error.message);
  process.exitCode = 1;
});
