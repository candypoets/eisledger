import {
  id as uuid,
  now,
  json,
  hash,
  Blocked,
  ReviewRequired,
  Skipped,
  ConflictError,
} from "./registry.mjs";

// Event-based execution on top of the tenant registry. The public domain
// contract is the uniform, IMMUTABLE envelope {id, timestamp, content, kind,
// dependencies, tags}: once an event exists, its envelope never changes. There are
// no event revisions; re-delivery of the same envelope deduplicates, the same
// id with a conflicting envelope is rejected, and new or corrected information
// creates a NEW event. Bucket membership, queue claims, attempts, outcomes
// and audit history are separate, mutable bookkeeping. Replay runs the same
// immutable parameters against current information.
//
// A completed attempt is triaged into exactly three observable buckets:
// - failed:     technical failure, unknown/unhandled kind, or interpretation
//               that needs intervention. Reason and attempts are preserved.
// - replayable: cannot advance because information is missing; reason and the
//               dependency-kind list are preserved. A newly finalized event of
//               a subscribed kind wakes it for exactly one more attempt.
// - finalized:  processing completed and successors were durably recorded in
//               the same transaction, or an explicitly terminal kind was
//               accepted. Finalized events never automatically re-enter.
// 'ready' (and the claim marker) are internal queue mechanics, not a bucket.

export class Parked extends Error {
  constructor(reason, details = {}) {
    super(reason);
    this.name = "Parked";
    this.reason = reason;
    this.details = details;
  }
}

const KIND = /^[a-z][a-z0-9_]*(\.[a-z0-9_]+)*$/;

export function defineEventCatalog(kinds) {
  if (!kinds || typeof kinds !== "object") throw Error("Event catalog required");
  const catalog = new Map();
  for (const [kind, spec] of Object.entries(kinds)) {
    if (!KIND.test(kind)) throw Error(`Invalid event kind: ${kind}`);
    const terminal = spec?.terminal === true;
    if (terminal ? typeof spec.handler === "function" : typeof spec?.handler !== "function")
      throw Error(`Kind ${kind} must declare a handler or be explicitly terminal`);
    catalog.set(kind, {
      kind,
      phase: spec.phase ?? "accounting",
      terminal,
      handler: spec.handler ?? null,
      version: String(spec.version ?? "1"),
      description: spec.description ?? "",
    });
  }
  return {
    spec: (kind) => catalog.get(kind) ?? null,
    list: () => [...catalog.values()].map(({ handler, ...rest }) => ({ ...rest, handler: Boolean(handler) })),
    kinds: () => [...catalog.keys()],
  };
}

function envelope({ id, kind, timestamp, content, dependencies, tags }) {
  if (typeof id !== "string" || !id) throw Error("Event id required");
  if (!KIND.test(kind)) throw Error(`Invalid event kind: ${kind}`);
  const body = json(content ?? {});
  if (timestamp !== undefined && (typeof timestamp !== "string" || !Number.isFinite(Date.parse(timestamp))))
    throw Error("Invalid event timestamp");
  const deps = dependencies ?? [];
  if (!Array.isArray(deps) || deps.some((d) => typeof d !== "string" || !KIND.test(d)))
    throw Error("Event dependencies must be event kind names");
  // The timestamp is optional in the public contract; an omitted one defaults
  // at insert so duplicate delivery stays well-defined (see upsertLocked).
  return { id, kind, timestamp: timestamp ?? null, content: body, tags: json(tags ?? {}), dependencies: [...new Set(deps)].sort() };
}

function mapRow(row, registry) {
  if (!row) return null;
  return {
    id: row.id,
    kind: row.kind,
    timestamp: row.timestamp,
    content: JSON.parse(row.content),
    dependencies: JSON.parse(row.dependencies),
    tags: JSON.parse(row.tags),
    bucket: row.bucket,
    reason: row.reason,
    result: row.result === null ? null : JSON.parse(row.result),
    detail: row.detail === null ? null : JSON.parse(row.detail),
    parentId: row.parent_id,
    rootId: row.root_id,
    caseId: row.case_id,
    revision: row.revision,
    wakeSeq: row.wake_seq,
    createdAt: row.created_at,
    updatedAt: row.updated_at,
  };
}

export function getEvent(registry, id) {
  return mapRow(registry.get("SELECT * FROM domain_events WHERE id=?", id), registry);
}

const maxSignalSeq = (registry) =>
  registry.get("SELECT COALESCE(MAX(sequence),0) AS seq FROM event_signals").seq;

// Signal and wake run inside the same transaction as the fact that justifies
// them; a parked event can therefore never miss a wake that committed before
// its own parking, and one that commits after is caught by the watermark.
function signalLocked(registry, kind, eventId) {
  registry.run("INSERT INTO event_signals(kind,event_id,created_at) VALUES (?,?,?)", kind, eventId, now());
}
function wakeLocked(registry) {
  registry.run(
    `UPDATE domain_events SET bucket='ready', claim=NULL, updated_at=?
     WHERE bucket='replayable' AND EXISTS (
       SELECT 1 FROM event_dependencies d JOIN event_signals s ON s.kind = d.kind
       WHERE d.event_id = domain_events.id AND s.sequence > domain_events.wake_seq)`,
    now(),
  );
}
// Single-transaction event insert; shared by intake upserts, handler
// successor publication and legacy projection. The envelope is immutable:
// re-delivery of the same id with an identical envelope deduplicates (no new
// signal, no duplicate descendants); the same id with a conflicting kind,
// content or dependencies is REJECTED. An omitted timestamp never conflicts
// with a stored one (it defaults at insert), but an explicitly supplied
// different timestamp is a conflict. New information must arrive as a NEW
// event id. An explicitly terminal kind (when a catalog is supplied) is
// accepted immediately into FINALIZED with its audit attempt. `projected` is
// reserved for legacy migration and inserts the event directly in a terminal
// bucket.
function upsertLocked(registry, input, { actor = "intake", projected = null, catalog = null } = {}) {
  const priorTags = registry.get("SELECT tags FROM domain_events WHERE id=?", input.id)?.tags;
  const env = envelope({ ...input, tags: input.tags ?? (priorTags ? JSON.parse(priorTags) : { run_id: actor }) });
  const existing = registry.get("SELECT * FROM domain_events WHERE id=?", env.id);
  if (existing) {
    const conflict =
      existing.kind !== env.kind ||
      existing.content !== env.content ||
      existing.tags !== env.tags ||
      json(JSON.parse(existing.dependencies)) !== json(env.dependencies) ||
      (env.timestamp !== null && existing.timestamp !== env.timestamp);
    if (conflict) throw new ConflictError(`Event ${env.id} already exists with a conflicting envelope`);
    return { event: getEvent(registry, env.id), outcome: "deduplicated" };
  }
  const parentId = input.parentId ?? null;
  const parent = parentId ? getEvent(registry, parentId) : null;
  if (parentId && !parent) throw Error("Unknown parent event");
  const rootId = input.rootId ?? parent?.rootId ?? env.id;
  const terminal = projected ? false : catalog?.spec(env.kind)?.terminal === true;
  const bucket = projected?.bucket ?? (terminal ? "finalized" : "ready");
  const wakeSeq = projected?.wakeSeq ?? (bucket === "replayable" ? 0 : maxSignalSeq(registry));
  registry.run(
    `INSERT INTO domain_events(id,kind,timestamp,content,dependencies,tags,bucket,reason,result,detail,
      parent_id,root_id,case_id,revision,wake_seq,created_at,updated_at)
     VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)`,
    env.id, env.kind, env.timestamp ?? now(), env.content, json(env.dependencies), env.tags, bucket,
    projected?.reason ?? null,
    projected?.result === undefined ? null : json(projected.result),
    projected?.detail === undefined ? (terminal ? json({ terminal: true }) : null) : json(projected.detail),
    parentId, rootId, input.caseId ?? null, projected?.revision ?? 0, wakeSeq, now(), now(),
  );
  // Entering FINALIZED is the new fact that parked subscribers wait for; a
  // terminal acceptance or a projected finalized record is such a fact.
  if (bucket === "finalized") {
    signalLocked(registry, env.kind, env.id);
    registry.run(
      "INSERT INTO event_attempts(id,event_id,actor,outcome,reason,result,emitted,detail,handler_version,started_at,finished_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
      uuid(), env.id, actor, "finalized", projected?.reason ?? null,
      projected?.result === undefined ? null : json(projected.result),
      "[]", json({ ...(projected?.detail ?? {}), accepted: true, ...(terminal ? { terminal: true } : {}) }),
      projected?.handlerVersion ?? catalog?.spec(env.kind)?.version ?? null, now(), now(),
    );
  }
  wakeLocked(registry);
  if (input.caseId) registry.event(input.caseId, "domain_event_recorded", { eventId: env.id, kind: env.kind, bucket, actor });
  return { event: getEvent(registry, env.id), outcome: "inserted" };
}

// Intake/emission boundary. Deterministic ids deduplicate delivery: the same
// id with an identical envelope is a no-op; the same id with a conflicting
// envelope is rejected, never overwritten. New information needs a new id.
export function upsertEvent(registry, input, options = {}) {
  return registry.atomic(() => upsertLocked(registry, input, options));
}

function freezeEnvelope(value) {
  if (value && typeof value === "object") {
    for (const nested of Object.values(value)) freezeEnvelope(nested);
    Object.freeze(value);
  }
  return value;
}

function handlerContext(registry, event, services, staged, dispose, isDisposed) {
  const caseId = event.caseId;
  const enqueue = (kind, content, options = {}) => {
    if (isDisposed()) throw Error("Cannot enqueue after disposition");
    staged.push(structuredClone({ kind, content: content ?? {}, ...options }));
  };
  const audit = (type, payload) => {
    if (caseId) registry.event(caseId, type, { eventId: event.id, ...payload });
  };
  return {
    event: freezeEnvelope(event),
    case: caseId ? registry.case(caseId) : null,
    evidence: caseId ? registry.evidence(caseId) : [],
    services,
    registry,
    enqueue,
    emit: enqueue,
    finalize: (detail = {}) => dispose("finalized", null, detail),
    park: (reason, details = {}) => { dispose("replayable", reason, details); throw new Disposed(); },
    fail: (reason, details = {}) => { dispose("failed", reason, details); throw new Disposed(); },
    block: (reason, details = {}) => { dispose(details.owner === "client" && details.request ? "replayable" : "failed", reason, { statusHint: "blocked", ...details }); throw new Disposed(); },
    review: (reason, details = {}) => { dispose("failed", reason, { statusHint: "needs_review", ...details }); throw new Disposed(); },
    skip: (reason, details = {}) => { dispose("finalized", reason, details); throw new Disposed(); },
    read: async (descriptor, fn) => {
      const callId = uuid();
      audit("read_started", { callId, descriptor });
      try {
        const value = await fn();
        audit("read_completed", { callId, descriptor, value });
        return value;
      } catch (error) {
        audit("read_failed", { callId, message: String(error.message) });
        throw error;
      }
    },
    ask: async (packet, options = {}) => {
      if (typeof services.ask !== "function") throw Error("services.ask required");
      const callId = uuid();
      audit("decision_requested", { callId, packet, options });
      try {
        const answer = await services.ask(packet, options);
        audit("decision_received", { callId, answer });
        return answer;
      } catch (error) {
        audit("decision_failed", { callId, message: String(error.message) });
        throw error;
      }
    },
  };
}

class Disposed extends Error {}

function insertSuccessorLocked(registry, parent, emission, actor, catalog) {
  let id = emission.id ?? null;
  if (!id) {
    // Hierarchical deterministic ancestry: root, root_1, root_2, root_2_1...
    // First reuse an existing child with the identical envelope (dedup across
    // retries of the same parent attempt), then number the next child.
    const children = registry.all("SELECT id,kind,timestamp,content,dependencies,tags FROM domain_events WHERE parent_id=? ORDER BY created_at,id", parent.id);
    const match = children.find((c) =>
      c.kind === emission.kind &&
      c.content === json(emission.content ?? {}) &&
      (emission.tags === undefined || c.tags === json(emission.tags)) &&
      json(JSON.parse(c.dependencies)) === json([...new Set(emission.dependencies ?? [])].sort()) &&
      (emission.timestamp === undefined || c.timestamp === emission.timestamp));
    if (match) return { id: match.id, inserted: false };
    let sequence = children.length + 1;
    const used = new Set(children.map((child) => child.id));
    while (used.has(`${parent.id}_${sequence}`)) sequence++;
    id = `${parent.id}_${sequence}`;
  }
  upsertLocked(registry, {
    id, kind: emission.kind, timestamp: emission.timestamp, content: emission.content,
    dependencies: emission.dependencies,
    tags: emission.tags,
    parentId: emission.parentId ?? parent.id,
    rootId: emission.rootId ?? parent.rootId,
    caseId: emission.caseId ?? parent.caseId,
  }, { actor, catalog });
  return { id, inserted: true };
}

function applyOutcome(registry, event, attemptId, actor, spec, outcome, catalog) {
  const finish = (resolved, emitted) => {
    const detail = { ...(resolved.detail ?? {}) };
    registry.run(
      `UPDATE domain_events SET bucket=?, reason=?, result=?, detail=?, claim=NULL, wake_seq=?, updated_at=? WHERE id=?`,
      resolved.type,
      resolved.reason ?? null,
      resolved.result === undefined ? null : json(resolved.result),
      json(detail),
      event.wakeSeq,
      now(), event.id,
    );

    if (resolved.type === "finalized") signalLocked(registry, event.kind, event.id);
    wakeLocked(registry);
    registry.run(
      "UPDATE event_attempts SET outcome=?, reason=?, result=?, emitted=?, detail=?, handler_version=?, finished_at=? WHERE id=?",
      resolved.type, resolved.reason ?? null,
      resolved.result === undefined ? null : json(resolved.result),
      json(emitted),
      json({ ...detail, handlerVersion: spec?.version ?? null }),
      spec?.version ?? null, now(), attemptId,
    );
    if (event.caseId)
      registry.event(event.caseId, `domain_event_${resolved.type}`, {
        eventId: event.id, kind: event.kind, actor, reason: resolved.reason ?? null, emitted,
      });
  };
  try {
    registry.atomic(() => {
      const emitted = [];
      for (const emission of outcome.emitted ?? [])
        emitted.push(insertSuccessorLocked(registry, event, emission, actor, catalog).id);
      finish(outcome, emitted);
    });
  } catch (error) {
    // A successor identity conflict is a handler defect; the event fails
    // visibly with its attempt history instead of half-publishing successors.
    if (!(error instanceof ConflictError)) throw error;
    registry.atomic(() =>
      finish({ type: "failed", reason: "emission_conflict",
        detail: { statusHint: "failed", message: String(error.message) } }, []),
    );
  }
}

// One tenant runner owns execution. Durable intake may append events concurrently;
// the final wake + ready check is one SQLite transaction (the idle boundary).
const activeLoops = new Set();
export async function runEventLoop(registry, catalog, { actor, services = {}, maxDispatches = 512, concurrency = 4, onOutcome = null, phase = null, allowedKinds = null, eventIds = null, yieldWhen = null } = {}) {
  if (!actor) throw Error("Execution actor required");
  if (!Number.isInteger(maxDispatches) || maxDispatches < 1) throw Error("Invalid dispatch bound");
  if (!Number.isInteger(concurrency) || concurrency < 1) throw Error("Invalid concurrency bound");
  if (activeLoops.has(registry.path)) throw Error("Event runner already active for tenant");
  if (!registry.ownedJob()) return registry.withJob(() => runEventLoop(registry, catalog, {
    actor, services, maxDispatches, concurrency, onOutcome, phase, allowedKinds, eventIds, yieldWhen,
  }), { concurrency: Math.min(concurrency, 32) });
  activeLoops.add(registry.path);
  const summary = { dispatched: 0, finalized: 0, replayable: 0, failed: 0, stopped: null, complete: false };
  const eligible = (kind) => (!phase || (catalog.spec(kind)?.phase ?? "accounting") === phase) &&
    (!allowedKinds || allowedKinds.includes(kind));
  const runningIds = new Set();
  // Drain new evidence before replaying old broad subscribers. Replay ordering
  // uses the last ready transition so old creation timestamps cannot starve
  // fresh work; immutable subscriptions and signal watermarks remain unchanged.
  const ready = () => registry.all("SELECT id,kind FROM domain_events WHERE bucket='ready' AND claim IS NULL ORDER BY EXISTS (SELECT 1 FROM event_attempts a WHERE a.event_id=domain_events.id), updated_at, created_at,id").find((row) => eligible(row.kind) && (!eventIds || eventIds.includes(row.id)) && !runningIds.has(row.id));
  const running = new Set();
  try {
    registry.atomic(() => {
      registry.run("UPDATE domain_events SET claim=NULL WHERE claim IS NOT NULL");
      registry.run("UPDATE event_attempts SET outcome='interrupted', finished_at=?, detail=? WHERE outcome IS NULL", now(), json({ message: "Execution interrupted before disposition" }));
      wakeLocked(registry);
    });
    const execute = async (event, attemptId) => {
      const spec = catalog.spec(event.kind);
      const staged = [];
      let disposed = false;
      const dispose = (type, reason, detail = {}) => {
        if (disposed) throw Error("Event already disposed");
        if (Object.hasOwn(detail, "dependencies") || Object.hasOwn(detail, "subscriptions")) throw Error("Dependencies are immutable; disposition cannot override subscriptions");
        if (registry.get("SELECT claim FROM domain_events WHERE id=?", event.id)?.claim !== attemptId) throw Error("Event claim lost");
        applyOutcome(registry, event, attemptId, services.runId ?? actor, spec, {
          type, reason, detail, emitted: type === "finalized" ? staged : staged.filter((item) => item.durable === true),
        }, catalog);
        disposed = true;
      };
      try {
        if (!spec) dispose("failed", "unknown_event_kind", { message: `No handler registered for kind ${event.kind}` });
        else if (spec.terminal) dispose("finalized", null, { terminal: true });
        else {
          await spec.handler(handlerContext(registry, event, services, staged, dispose, () => disposed));
          if (!disposed) dispose("failed", "missing_disposition", { message: "Handler completed without a bucket disposition" });
        }
      } catch (error) {
        if (!(error instanceof Disposed) && !disposed) dispose("failed", error instanceof ConflictError ? "emission_conflict" : "execution_error", {
          message: String(error?.message ?? error), stack: String(error?.stack ?? ""),
        });
        else if (!(error instanceof Disposed)) {
          const attempt = registry.get("SELECT detail FROM event_attempts WHERE id=?", attemptId);
          registry.run("UPDATE event_attempts SET detail=? WHERE id=?", json({
            ...JSON.parse(attempt.detail ?? "{}"), postDispositionError: { message: String(error?.message ?? error), stack: String(error?.stack ?? "") },
          }), attemptId);
        }
      }
      const outcome = registry.get("SELECT outcome FROM event_attempts WHERE id=?", attemptId).outcome;
      summary[outcome]++;
      await onOutcome?.(getEvent(registry, event.id));
    };
    for (;;) {
      if (!running.size && yieldWhen?.()) { summary.stopped = "phase_handoff"; break; }
      while (running.size < concurrency && summary.dispatched < maxDispatches) {
        const claimed = registry.atomic(() => {
          wakeLocked(registry);
          const next = ready();
          if (!next) return null;
          const token = uuid();
          const changed = registry.run("UPDATE domain_events SET claim=?,wake_seq=?,updated_at=? WHERE id=? AND claim IS NULL AND bucket='ready'", token, maxSignalSeq(registry), now(), next.id);
          if (!changed.changes) return null;
          registry.run("INSERT INTO event_attempts(id,event_id,actor,outcome,started_at) VALUES (?,?,?,NULL,?)", token, next.id, actor, now());
          return { event: getEvent(registry, next.id), token };
        });
        if (!claimed) break;
        summary.dispatched++;
        runningIds.add(claimed.event.id);
        const task = execute(claimed.event, claimed.token);
        running.add(task);
        task.then(() => { running.delete(task); runningIds.delete(claimed.event.id); }, () => { running.delete(task); runningIds.delete(claimed.event.id); });
      }
      if (running.size) { await Promise.race(running); continue; }
      const remaining = registry.atomic(() => { wakeLocked(registry); return Boolean(ready()); });
      if (summary.dispatched >= maxDispatches) { summary.stopped = "max_dispatches"; break; }
      if (!remaining) { summary.complete = true; break; }
    }
    return summary;
  } finally {
    await Promise.allSettled(running);
    activeLoops.delete(registry.path);
  }
}

// Atomically bridge an idle accounting phase to its settlement event. Intake
// ordered before this transaction is observed; intake ordered after it belongs
// to the next accounting pass. Caller owns the tenant job lock across phases.
export function enqueueAtFixedPoint(registry, catalog, input, { phase = "accounting", phases = [phase], actor = "runner" } = {}) {
  if (activeLoops.has(registry.path)) throw Error("Cannot settle while handlers are in flight");
  return registry.atomic(() => {
    wakeLocked(registry);
    const active = registry.all("SELECT kind FROM domain_events WHERE bucket='ready' OR claim IS NOT NULL")
      .some((event) => phases.includes(catalog.spec(event.kind)?.phase ?? "accounting"));
    if (active) return { complete: false, event: null };
    return { complete: true, ...upsertLocked(registry, input, { actor, catalog }) };
  });
}

export function listEvents(registry, { bucket = null, kind = null, rootId = null, caseId = null, limit = 100, offset = 0 } = {}) {
  if (!Number.isSafeInteger(limit) || limit < 1 || limit > 1000) throw Error("Limit must be between 1 and 1000");
  if (!Number.isSafeInteger(offset) || offset < 0) throw Error("Offset must be a non-negative integer");
  return registry.all(
    `SELECT * FROM domain_events
     WHERE (? IS NULL OR bucket=?) AND (? IS NULL OR kind=?) AND (? IS NULL OR root_id=?) AND (? IS NULL OR case_id=?)
     ORDER BY created_at,id LIMIT ? OFFSET ?`,
    bucket, bucket, kind, kind, rootId, rootId, caseId, caseId, limit, offset,
  ).map((row) => mapRow(row, registry));
}

export function eventAttempts(registry, eventId) {
  return registry.all("SELECT * FROM event_attempts WHERE event_id=? ORDER BY started_at,id", eventId).map((row) => ({
    id: row.id, eventId: row.event_id, actor: row.actor, outcome: row.outcome, reason: row.reason,
    result: row.result === null ? null : JSON.parse(row.result),
    emitted: JSON.parse(row.emitted),
    detail: row.detail === null ? null : JSON.parse(row.detail),
    handlerVersion: row.handler_version, startedAt: row.started_at, finishedAt: row.finished_at,
  }));
}

export function inspectEvent(registry, id) {
  const event = getEvent(registry, id);
  if (!event) throw Error("Unknown event");
  return {
    event,
    attempts: eventAttempts(registry, id),
    children: registry.all("SELECT id FROM domain_events WHERE parent_id=? ORDER BY created_at,id", id).map((row) => row.id),
  };
}

export function inspectTree(registry, rootId) {
  const root = inspectEvent(registry, rootId);
  return { ...root, children: root.children.map((child) => inspectTree(registry, child)) };
}

// Explicit reprocessing: the SAME immutable envelope re-enters the loop once
// to run against current information, with its audit trail fully preserved.
// Corrected parameters are never written into an event; they require a NEW
// event. External effects are protected by deterministic successor
// identities and the handlers' own native idempotency/recovery contracts.
export function replayEvent(registry, id, { actor, reason } = {}) {
  if (!actor || !reason) throw Error("Replay actor and reason required");
  return registry.atomic(() => {
    const event = getEvent(registry, id);
    if (!event) throw Error("Unknown event");
    // Only scheduling/bookkeeping changes; the envelope is never touched.
    registry.run(
      "UPDATE domain_events SET bucket='ready', reason=NULL, result=NULL, detail=NULL, claim=NULL, updated_at=? WHERE id=?",
      now(), id,
    );
    if (event.caseId) registry.event(event.caseId, "domain_event_replay_requested", { eventId: id, actor, reason });
    return getEvent(registry, id);
  });
}

// Safely resume a decision tree: non-finalized events re-enter the loop;
// finalized work (including its external effects) is never automatically
// redone. Pass includeFinalized for deliberate full reprocessing.
export function replayTree(registry, rootId, { actor, reason, includeFinalized = false } = {}) {
  const tree = inspectTree(registry, rootId);
  const replayed = [];
  const walk = (node) => {
    if ((includeFinalized || node.event.bucket !== "finalized") && node.event.bucket !== "ready") {
      replayEvent(registry, node.event.id, { actor, reason });
      replayed.push(node.event.id);
    }
    node.children.forEach(walk);
  };
  walk(tree);
  return replayed;
}
