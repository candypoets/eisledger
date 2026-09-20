// Offline analysis of immutable run artifacts. No credentials or network access.
import { readFileSync, readdirSync } from 'node:fs';
import { resolve, basename } from 'node:path';

const directories = process.argv.slice(2);
if (!directories.length) throw new Error('Use node compare.mjs RUN_DIRECTORY ...');
const read = path => JSON.parse(readFileSync(path, 'utf8'));
const percentile = (values, fraction) => [...values].sort((a, b) => a - b)[Math.ceil(values.length * fraction) - 1] ?? null;

// Sum the Gateway's reported API charges exactly, without inferring a token rate.
// These are lab API charges, never tenant ledger calculations.
function costSummary(calls) {
  const values = calls.map(c => c.result?.providerMetadata?.gateway?.cost);
  const known = values.filter(v => typeof v === 'string' && /^\d+(?:\.\d{1,18})?$/.test(v));
  const sum = known.reduce((total, v) => {
    const [whole, fraction = ''] = v.split('.');
    return total + BigInt(whole) * 10n ** 18n + BigInt(fraction.padEnd(18, '0'));
  }, 0n);
  const digits = sum.toString().padStart(19, '0');
  const amount = `${digits.slice(0, -18)}.${digits.slice(-18)}`.replace(/\.?0+$/, '');
  return { reportedUsd: known.length ? amount : null, knownCalls: known.length,
    complete: calls.length > 0 && known.length === calls.length };
}

function analyze(directory) {
  const root = resolve(directory), manifest = read(`${root}/manifest.json`), report = read(`${root}/report.json`);
  const cases = readdirSync(root).filter(v => /^\d{4}$/.test(v)).sort().map(dir => {
    const sample = manifest.samples[Number(dir)], result = read(`${root}/${dir}/result.json`);
    const labels = Object.entries(sample.expected ?? {});
    const answered = labels.filter(([q]) => result.decisions[q]?.value !== undefined);
    const mismatches = answered.filter(([q, expected]) => result.decisions[q].value !== expected)
      .map(([question, expected]) => ({ question, expected, actual: result.decisions[question].value,
        accepted: result.decisions[question].accepted, segments: result.decisions[question].segments }));
    const spanLabeled = Object.hasOwn(sample, 'expectedSourceSpan');
    const actualSpan = result.decisions.value?.sourceSpan;
    const sourceSpanCorrect = !spanLabeled ? null : sample.expectedSourceSpan === null ? actualSpan === null :
      actualSpan?.startByte === sample.expectedSourceSpan.startByte && actualSpan?.endByte === sample.expectedSourceSpan.endByte;
    return { id: sample.id, split: sample.split, task: sample.task, sourceKind: sample.input.sourceKind,
      status: result.status, reasons: result.reasons, labels: labels.length, answered: answered.length,
      correct: answered.length - mismatches.length, mismatches,
      expectedSourceSpan: spanLabeled ? sample.expectedSourceSpan : undefined, sourceSpanCorrect,
      decisions: result.decisions, callCount: result.calls.length,
      elapsedMs: result.calls.reduce((sum, call) => sum + call.elapsedMs, 0),
      costs: costSummary(result.calls), calls: result.calls };
  });
  const calls = cases.flatMap(c => c.calls);
  const totals = Object.values(report.metrics.byTask).reduce((summary, task) => {
    for (const key of ['labels', 'answered', 'correct', 'accepted', 'acceptedWrong']) summary[key] += task[key];
    return summary;
  }, { labels: 0, answered: 0, correct: 0, accepted: 0, acceptedWrong: 0 });
  return { run: basename(root), corpusSha256: manifest.corpusSha256, sourceHashes: manifest.sourceHashes,
    mode: manifest.mode, strategy: manifest.strategy, spanMode: manifest.spanMode ?? 'token', zeroDataRetention: manifest.zeroDataRetention,
    maxRequestBytes: manifest.maxRequestBytes, startedAt: manifest.startedAt, finishedAt: report.finishedAt,
    state: report.state, cases: manifest.cases, evaluatedCases: report.evaluatedCases,
    calls: calls.length, errors: report.metrics.errors, totals,
    candidateHints: report.metrics.candidateHints, fallbackCases: report.metrics.fallbackCases,
    campaignElapsedMs: report.elapsedMs, callLatencyMs: report.metrics.latencyMs,
    caseCallLatencyMs: { p50: percentile(cases.filter(c => c.callCount).map(c => c.elapsedMs), 0.5),
      p95: percentile(cases.filter(c => c.callCount).map(c => c.elapsedMs), 0.95) },
    inputTokens: report.metrics.reportedInputTokens, inputTokenUsageComplete: report.metrics.inputTokenUsageComplete,
    costs: costSummary(calls), byTask: report.metrics.byTask,
    sourceSpans: { labeled: cases.filter(c => c.sourceSpanCorrect !== null).length,
      correct: cases.filter(c => c.sourceSpanCorrect === true).length,
      accepted: cases.filter(c => c.sourceSpanCorrect !== null && c.decisions.value?.accepted).length,
      acceptedWrong: cases.filter(c => c.sourceSpanCorrect === false && c.decisions.value?.accepted).length },
    caseResults: cases.map(({ calls, ...item }) => item) };
}

const runs = directories.map(analyze);
const pairs = [];
for (const batched of runs.filter(r => r.mode === 'batched')) {
  for (const separate of runs.filter(r => r.mode === 'separate')) {
    if (batched.corpusSha256 !== separate.corpusSha256 || batched.strategy !== separate.strategy || batched.spanMode !== separate.spanMode ||
        batched.caseResults.length !== separate.caseResults.length || batched.cases !== separate.cases ||
        batched.maxRequestBytes !== separate.maxRequestBytes || batched.zeroDataRetention !== separate.zeroDataRetention) continue;
    if (JSON.stringify(batched.sourceHashes) !== JSON.stringify(separate.sourceHashes)) continue;
    const changes = [];
    for (const [index, item] of batched.caseResults.entries()) {
      const other = separate.caseResults[index];
      if (!other || item.id !== other.id) throw new Error('Matched runs must have identical ordered case selection');
      for (const [question, decision] of Object.entries(item.decisions)) {
        const second = other.decisions[question];
        const view = d => d && ({ value: d.value, accepted: d.accepted,
          support: d.segments.map(s => s.support), nativeConfidence: d.segments.map(s => s.nativeConfidence ?? null) });
        if (JSON.stringify(view(decision)) !== JSON.stringify(view(second))) changes.push({ id: item.id, question,
          batched: view(decision), separate: view(second) });
      }
    }
    pairs.push({ batched: batched.run, separate: separate.run, changes });
  }
}
console.log(JSON.stringify({ analyzedAt: new Date().toISOString(), runs, matchedQuestionComparisons: pairs,
  note: 'Independent question labels are not independent documents. Threshold acceptance is exploratory; case fallback still applies. Reported API charges are not a full pipeline bill. No accounting job ran.' }, null, 2));
