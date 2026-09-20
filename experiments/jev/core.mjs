import { createHash } from 'node:crypto';
import { QUESTIONS, QUESTION_VERSION, spanQuestion } from './questions.mjs';

export const MODEL = 'typesafe-ai/jev';
export const DEFAULT_LIMIT = 12_000;
export const POLICY = { probability: 0.9, nativeConfidence: 0.8 };
export const sha256 = value => createHash('sha256').update(value).digest('hex');
export const bytes = value => Buffer.byteLength(JSON.stringify(value), 'utf8');

function candidatesFor(text, contextual = false) {
  // Over-find verbatim tokens containing digits. No normalization or arithmetic.
  return [...text.matchAll(/[\p{L}\p{N}]+(?:[._/-][\p{L}\p{N}]+)*/gu)]
    .filter(m => /\d/.test(m[0]))
    .map((m, i) => ({ id: `c${i}`, text: m[0],
      startByte: Buffer.byteLength(text.slice(0, m.index)),
      endByte: Buffer.byteLength(text.slice(0, m.index + m[0].length)),
      ...(contextual ? { before: Array.from(text.slice(0, m.index)).slice(-80).join(''),
        after: Array.from(text.slice(m.index + m[0].length)).slice(0, 40).join('') } : {}) }));
}

export function prepareCase(sample, { strategy = 'whole', maxRequestBytes = DEFAULT_LIMIT, zeroDataRetention = true, spanMode = 'token' } = {}) {
  if (!['whole', 'windows'].includes(strategy)) throw new Error('Unknown context strategy');
  if (!['token', 'context'].includes(spanMode)) throw new Error('Unknown span mode');
  if (!Number.isInteger(maxRequestBytes) || maxRequestBytes < 6000 || maxRequestBytes > 64_000) {
    throw new Error('Request byte cap must be between 6000 and 64000');
  }
  if (!sample || typeof sample.id !== 'string' || !sample.id ||
      !['email', 'document', 'issue', 'span'].includes(sample.task) ||
      typeof sample.input?.text !== 'string' || typeof sample.input.complete !== 'boolean' ||
      !['text', 'email', 'embedded', 'ocr'].includes(sample.input.sourceKind)) {
    throw new Error('Invalid lab case: require id, task, text, complete and sourceKind');
  }
  const text = sample.input.text;
  const source = { sha256: sha256(text), bytes: Buffer.byteLength(text),
    sourceKind: sample.input.sourceKind, complete: sample.input.complete };
  const plan = { id: sample.id, task: sample.task, questionVersion: QUESTION_VERSION,
    source, strategy, packets: [], reasons: [] };
  const contextual = sample.task === 'span' && spanMode === 'context';
  if (contextual) plan.questionVersion = 'eisledger-jev-span-context-1';
  if (!text.trim()) return { ...plan, reasons: ['no_text'] };
  if (source.bytes > 512_000) return { ...plan, reasons: ['source_byte_limit'] };
  let candidates = [];
  if (sample.task === 'span') {
    if (typeof sample.input.targetRole !== 'string' || !sample.input.targetRole.trim() || sample.input.targetRole.length > 200) {
      throw new Error('Span cases require a short targetRole');
    }
    candidates = candidatesFor(text, contextual);
    if (!candidates.length) return { ...plan, reasons: ['no_candidates'] };
    if (candidates.length > 254) return { ...plan, reasons: ['candidate_limit'] };
  }
  const questions = sample.task === 'span' ? spanQuestion(candidates, { contextual }) : QUESTIONS[sample.task];
  const request = fragment => ({
    state: { text: fragment, ...(sample.task === 'span' ? { target_role: sample.input.targetRole } : {}),
      ...(contextual ? { candidates: candidates.map(c => ({ id: c.id, before: c.before, token: c.text, after: c.after })) } : {}) },
    questions,
    ...(zeroDataRetention ? { providerOptions: { gateway: { zeroDataRetention: true } } } : {}),
  });
  const packet = (fragment, startByte, endByte) => ({
    request: request(fragment), source: { ...source, startByte, endByte }, candidates,
  });
  if (!source.complete) plan.reasons.push('incomplete_source');
  if (source.sourceKind === 'ocr') plan.reasons.push('ocr_requires_visual_check');
  if (bytes(request(text)) <= maxRequestBytes) {
    plan.packets.push(packet(text, 0, source.bytes));
    return plan;
  }
  // Cross-window cancellation, blocker ownership and value selection need context
  // beyond one fragment. Only document classification gets window experiments.
  if (strategy !== 'windows' || sample.task !== 'document') {
    return { ...plan, reasons: [...plan.reasons, 'request_byte_limit'] };
  }
  const chars = Array.from(text);
  const offsets = [0];
  for (const char of chars) offsets.push(offsets.at(-1) + Buffer.byteLength(char));
  let start = 0;
  while (start < chars.length) {
    let low = start + 1, high = chars.length, end = start;
    while (low <= high) {
      const mid = Math.floor((low + high) / 2);
      if (bytes(request(chars.slice(start, mid).join(''))) <= maxRequestBytes) {
        end = mid; low = mid + 1;
      } else high = mid - 1;
    }
    if (end === start || plan.packets.length === 32) {
      // Never publish a partial prefix as a full-document plan.
      return { ...plan, packets: [], reasons: [...plan.reasons, 'window_limit'] };
    }
    plan.packets.push(packet(chars.slice(start, end).join(''), offsets[start], offsets[end]));
    if (end === chars.length) break;
    let next = end;
    while (next > start + 1 && offsets[end] - offsets[next - 1] <= 256) next--;
    start = next;
  }
  return plan;
}

function answerDecision(answer, confidence, policy) {
  if (answer.type === 'boolean') {
    const value = answer.probability >= 0.5;
    const support = value ? answer.probability : 1 - answer.probability;
    // Compare the selected probability symmetrically. For P(true)=0.10,
    // comparing against 1-0.90 would incorrectly reject the rounded boundary.
    return { value, support, accepted: support >= policy.probability };
  }
  const support = answer.probabilities?.[answer.choice];
  return { value: answer.choice, support: support ?? null,
    nativeConfidence: confidence ?? null,
    accepted: Number.isFinite(support) && support >= policy.probability &&
      Number.isFinite(confidence) && confidence >= policy.nativeConfidence &&
      !['other_or_unclear', 'unclear', 'unclear_or_absent'].includes(answer.choice) };
}

export function summarize(plan, calls, policy = POLICY) {
  const reasons = [...plan.reasons];
  if (calls.some(c => c.status !== 'ok')) reasons.push('provider_error');
  const decisions = {};
  const questionIds = Object.keys(plan.packets[0]?.request.questions ?? {});
  for (const id of questionIds) {
    const segments = [];
    for (let index = 0; index < plan.packets.length; index++) {
      const relevant = calls.filter(c => c.packetIndex === index && c.status === 'ok' && c.result.answers[id]);
      if (relevant.length !== 1) { reasons.push('missing_answer'); continue; }
      const result = relevant[0].result;
      const answer = result.answers[id];
      segments.push(answerDecision(answer, result.providerMetadata?.typesafe?.confidence?.[id], policy));
    }
    if (segments.length !== plan.packets.length) continue;
    const type = plan.packets[0].request.questions[id].type;
    // This is an evidence-coverage rule, not a combined probability estimate.
    const value = type === 'boolean' ? segments.some(s => s.value) : segments[0].value;
    const agrees = type === 'boolean' || segments.every(s => s.value === value);
    const accepted = agrees && segments.every(s => s.accepted) && plan.reasons.length === 0 &&
      calls.every(c => c.status === 'ok');
    if (!agrees) reasons.push('segment_disagreement');
    if (!segments.every(s => s.accepted)) reasons.push('uncertain_answer');
    decisions[id] = { value: agrees ? value : null, accepted, segments };
    if (plan.task === 'span' && id === 'value') {
      const candidate = plan.packets[0].candidates.find(c => c.id === value);
      decisions[id].value = candidate?.text ?? null;
      decisions[id].sourceSpan = candidate ?? null;
    }
  }
  if (decisions.classification_instruction?.value === true) reasons.push('classification_instruction_detected');
  return { decisions, status: questionIds.length > 0 && Object.keys(decisions).length === questionIds.length &&
    Object.values(decisions).every(d => d.accepted) && reasons.length === 0 ? 'candidate_hint' : 'fallback',
    reasons: [...new Set(reasons)], policy };
}

export async function executePlan(plan, { evaluate, model, mode = 'batched', timeoutMs = 15_000, record = () => {} }) {
  if (!['batched', 'separate'].includes(mode)) throw new Error('Unknown question mode');
  const calls = [];
  for (const [packetIndex, packet] of plan.packets.entries()) {
    const questionGroups = mode === 'batched' ? [packet.request.questions] :
      Object.entries(packet.request.questions).map(([id, q]) => ({ [id]: q }));
    for (const questions of questionGroups) {
      const request = { ...packet.request, questions };
      const sequence = calls.length;
      // Persist before dispatch: a network failure may still have been billed.
      record('request', { sequence, packetIndex, model: MODEL, ...request });
      const start = performance.now();
      let call;
      try {
        const result = await evaluate({ model, ...request, maxRetries: 0, abortSignal: AbortSignal.timeout(timeoutMs) });
        call = { sequence, packetIndex, status: 'ok', elapsedMs: performance.now() - start,
          result: { answers: result.answers, usage: result.usage ?? null,
            rounding: result.rounding ?? null, warnings: result.warnings ?? [],
            providerMetadata: result.providerMetadata ?? null,
            responseModelId: result.response?.modelId ?? null } };
      } catch (error) {
        // SDK error messages can embed request bodies or authentication details.
        const allowed = ['AbortError', 'TimeoutError', 'AI_APICallError', 'AI_InvalidResponseDataError', 'AI_RetryError',
          'GatewayInternalServerError', 'GatewayAuthenticationError', 'GatewayRateLimitError'];
        const accountSetupRequired = String(error?.message).includes('requires a valid credit card on file');
        call = { sequence, packetIndex, status: 'error', elapsedMs: performance.now() - start,
          error: { name: allowed.includes(error?.name) ? error.name : 'evaluation_error',
            statusCode: Number.isInteger(error?.statusCode) ? error.statusCode : null,
            reason: accountSetupRequired ? 'gateway_customer_verification_required' : 'evaluation_failed' } };
      }
      calls.push(call);
      record('response', call);
      // Keep the paid-call budget explicit; no retry or partial replacement.
      if (call.status === 'error') return { ...summarize(plan, calls), calls };
    }
  }
  return { ...summarize(plan, calls), calls };
}

export function metrics(samples, results) {
  const byTask = {};
  for (const [index, sample] of samples.entries()) {
    const key = `${sample.split ?? 'development'}/${sample.task}`;
    const metric = byTask[key] ??= { cases: 0, labels: 0, answered: 0, correct: 0,
      accepted: 0, acceptedWrong: 0, falsePositives: 0, falseNegatives: 0,
      brierTotal: 0, brierCount: 0, confusion: {}, calibration: {} };
    metric.cases++;
    for (const [question, expected] of Object.entries(sample.expected ?? {})) {
      metric.labels++;
      const decision = results[index]?.decisions?.[question];
      if (!decision || decision.value === undefined) continue;
      metric.answered++;
      const correct = decision.value === expected;
      metric.correct += Number(correct);
      metric.accepted += Number(decision.accepted);
      metric.acceptedWrong += Number(decision.accepted && !correct);
      const confusion = `${question}:${JSON.stringify(expected)}->${JSON.stringify(decision.value)}`;
      metric.confusion[confusion] = (metric.confusion[confusion] ?? 0) + 1;
      if (typeof expected === 'boolean') {
        metric.falsePositives += Number(!expected && decision.value === true);
        metric.falseNegatives += Number(expected && decision.value === false);
        const answerCalls = results[index].calls.filter(c => c.status === 'ok' && c.result.answers[question]);
        if (answerCalls.length === 1) {
          metric.brierTotal += (answerCalls[0].result.answers[question].probability - Number(expected)) ** 2;
          metric.brierCount++;
        }
      }
      // No joint confidence or calibration claim for overlapping windows.
      if (decision.segments.length === 1 && Number.isFinite(decision.segments[0].support)) {
        const bin = Math.min(9, Math.floor(decision.segments[0].support * 10));
        const bucket = metric.calibration[`${bin / 10}-${(bin + 1) / 10}`] ??= { count: 0, correct: 0 };
        bucket.count++; bucket.correct += Number(correct);
      }
    }
  }
  const calls = results.flatMap(r => r.calls);
  const latencies = calls.map(c => c.elapsedMs).sort((a, b) => a - b);
  const usage = calls.filter(c => c.status === 'ok').map(c => c.result.usage);
  return { byTask, calls: calls.length, errors: calls.filter(c => c.status === 'error').length,
    candidateHints: results.filter(r => r.status === 'candidate_hint').length,
    fallbackCases: results.filter(r => r.status === 'fallback').length,
    latencyMs: { p50: latencies[Math.ceil(latencies.length * 0.5) - 1] ?? null,
      p95: latencies[Math.ceil(latencies.length * 0.95) - 1] ?? null },
    reportedInputTokens: usage.length && usage.every(u => Number.isFinite(u?.inputTokens)) ?
      usage.reduce((sum, u) => sum + u.inputTokens, 0) : null,
    inputTokenUsageComplete: calls.length > 0 && calls.every(c => c.status === 'ok' && Number.isFinite(c.result.usage?.inputTokens)),
    // These are classification metrics, not accounting calculations or totals.
    note: 'Exploratory classification metrics; no ledger, artifact, billing, or end-to-end quality assertion.' };
}
