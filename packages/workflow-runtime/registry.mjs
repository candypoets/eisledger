import { AsyncLocalStorage } from "node:async_hooks";
import { DatabaseSync } from "node:sqlite";
import { randomUUID, createHash } from "node:crypto";
import {
  mkdirSync,
  openSync,
  closeSync,
  lstatSync,
  readFileSync,
} from "node:fs";
import { dirname, resolve } from "node:path";

export const id = () => randomUUID();
export const now = () => new Date().toISOString();
export function json(value) {
  const seen = new Set();
  function check(v) {
    if (v === null || typeof v === "string" || typeof v === "boolean") return v;
    if (typeof v === "number" && Number.isFinite(v)) return v;
    if (
      typeof v !== "object" ||
      seen.has(v) ||
      (!Array.isArray(v) && Object.getPrototypeOf(v) !== Object.prototype)
    )
      throw Error("Finite plain JSON required");
    if (Object.getOwnPropertySymbols(v).length)
      throw Error("Symbol keys not supported");
    seen.add(v);
    const result = Array.isArray(v)
      ? Array.from(v, check)
      : Object.fromEntries(
          Object.keys(v)
            .sort()
            .map((k) => [k, check(v[k])]),
        );
    seen.delete(v);
    return result;
  }
  return JSON.stringify(check(value));
}
export const hash = (value) =>
  createHash("sha256").update(json(value)).digest("hex");
export const textHash = (text) =>
  createHash("sha256").update(text).digest("hex");
export class BusyError extends Error {
  constructor() {
    super("An accounting execution already holds this tenant registry");
    this.name = "BusyError";
  }
}
export class ConflictError extends Error {
  constructor(message) {
    super(message);
    this.name = "ConflictError";
  }
}
export class Blocked extends Error {
  constructor(reason, details = {}) {
    super(reason);
    this.name = "Blocked";
    this.reason = reason;
    this.details = details;
  }
}
export class ReviewRequired extends Blocked {
  constructor(reason, details = {}) {
    super(reason, details);
    this.name = "ReviewRequired";
  }
}
export class Skipped extends Blocked {
  constructor(reason, details = {}) {
    super(reason, details);
    this.name = "Skipped";
  }
}

function privateFile(path) {
  mkdirSync(dirname(path), { recursive: true, mode: 0o700 });
  try {
    const fd = openSync(path, "wx", 0o600);
    closeSync(fd);
  } catch (e) {
    if (e.code !== "EEXIST") throw e;
  }
  const s = lstatSync(path);
  if (!s.isFile() || s.isSymbolicLink() || s.mode & 0o077)
    throw Error("Registry must be a private regular file");
}

export class Registry {
  constructor({ path, tenantId, ledgerId, companyId }) {
    if (
      !path ||
      !tenantId ||
      !ledgerId ||
      !Number.isSafeInteger(companyId) ||
      companyId < 1
    )
      throw Error("Registry identity required");
    this.path = resolve(path);
    this.identity = { tenantId, ledgerId, companyId };
    this.held = false;
    this.jobContext = new AsyncLocalStorage();
    this.caseContext = new AsyncLocalStorage();
    this.activeJob = null;
    privateFile(this.path);
    privateFile(this.path + ".lock");
    this.db = new DatabaseSync(this.path);
    try {
      this.db.exec(
        "PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL; PRAGMA foreign_keys=ON; PRAGMA busy_timeout=5000;",
      );
      if (this.db.prepare("SELECT name FROM sqlite_master WHERE type='table' AND name='domain_events'").get() &&
          !this.db.prepare("PRAGMA table_info(domain_events)").all().some((column) => column.name === "tags"))
        this.db.exec("ALTER TABLE domain_events ADD COLUMN tags TEXT NOT NULL DEFAULT '{}'");
      if (this.db.prepare("SELECT name FROM sqlite_master WHERE type='table' AND name='event_dependencies'").get())
        this.db.exec("DROP TABLE event_dependencies");
      this.db.exec(
        readFileSync(new URL("./schema.sql", import.meta.url), "utf8"),
      );
      this.atomic(() => {
        const prior = this.get(
          "SELECT value FROM metadata WHERE key=?",
          "identity",
        );
        if (prior && prior.value !== json(this.identity))
          throw new ConflictError("Tenant or ledger identity mismatch");
        this.run(
          "INSERT OR IGNORE INTO metadata VALUES (?,?)",
          "identity",
          json(this.identity),
        );
        const version = this.get(
          "SELECT value FROM metadata WHERE key=?",
          "schema",
        );
        // Version 1 registries predate event execution; schema.sql's additive
        // CREATE TABLE IF NOT EXISTS above already upgraded the shape. Legacy
        // case/node rows are projected into domain events separately by the
        // application catalog (see events.mjs projectLegacyExecution).
        if (version && !["1", "2"].includes(version.value))
          throw Error("Unsupported registry schema");
        this.run(
          "INSERT OR REPLACE INTO metadata VALUES (?,?)",
          "schema",
          "2",
        );
      });
    } catch (e) {
      this.db.close();
      throw e;
    }
    this.lockDb = new DatabaseSync(this.path + ".lock");
    this.lockDb.exec("PRAGMA busy_timeout=0;");
  }
  run(sql, ...args) {
    return this.db.prepare(sql).run(...args);
  }
  get(sql, ...args) {
    return this.db.prepare(sql).get(...args);
  }
  all(sql, ...args) {
    return this.db.prepare(sql).all(...args);
  }
  atomic(fn) {
    this.db.exec("BEGIN IMMEDIATE");
    try {
      const result = fn();
      this.db.exec("COMMIT");
      return result;
    } catch (e) {
      this.db.exec("ROLLBACK");
      throw e;
    }
  }
  async withJob(fn, { concurrency = 32 } = {}) {
    if (!Number.isInteger(concurrency) || concurrency < 1 || concurrency > 32)
      throw Error("Job concurrency must be 1..32");
    this.acquire();
    const job = { registry: this, open: true, live: true, concurrency,
      cases: new Set(), executions: new Set(), waiting: [], active: 0, pending: 0,
      drained: null };
    this.activeJob = job;
    try {
      return await this.jobContext.run(job, () => fn(job));
    } finally {
      job.open = false;
      if (job.pending) await new Promise(resolve => { job.drained = resolve; });
      job.live = false;
      this.activeJob = null;
      this.release();
    }
  }
  ownedJob() {
    const job = this.jobContext.getStore();
    return job && job === this.activeJob && job.live ? job : null;
  }
  async enterCase(caseId) {
    const job = this.ownedJob();
    if (this.jobContext.getStore() && !job) throw new BusyError();
    if (this.caseContext.getStore()) throw new ConflictError("Schedule dependent cases from the job coordinator, not inside a case");
    if (!job) {
      this.acquire();
      return { job: null, release: () => this.release() };
    }
    if (!job.open || job.cases.has(caseId)) throw new BusyError();
    // Changing a producer while a running consumer uses it is not independent work.
    for (const relation of this.all("WITH RECURSIVE dependants(consumer_case) AS (SELECT consumer_case FROM consumed_facts WHERE producer_case=? UNION SELECT f.consumer_case FROM consumed_facts f JOIN dependants d ON f.producer_case=d.consumer_case) SELECT consumer_case FROM dependants", caseId))
      if (job.cases.has(relation.consumer_case)) throw new BusyError();
    job.cases.add(caseId);job.pending++;
    if (job.active >= job.concurrency) await new Promise(resolve => job.waiting.push(resolve));
    else job.active++;
    return { job, release: () => {
      job.cases.delete(caseId);job.pending--;
      const next = job.waiting.shift();if (next) next();else job.active--;
      if (!job.pending) job.drained?.();
    }};
  }
  assertCaseIdle(caseId) {
    if (this.activeJob?.cases.has(caseId)) throw new BusyError();
    for (const r of this.all("WITH RECURSIVE dependants(consumer_case) AS (SELECT consumer_case FROM consumed_facts WHERE producer_case=? UNION SELECT f.consumer_case FROM consumed_facts f JOIN dependants d ON f.producer_case=d.consumer_case) SELECT consumer_case FROM dependants", caseId))
      if (this.activeJob?.cases.has(r.consumer_case)) throw new BusyError();
  }
  acquire() {
    if (this.held) throw new BusyError();
    try {
      this.lockDb.exec("BEGIN IMMEDIATE");
    } catch {
      throw new BusyError();
    }
    this.held = true;
  }
  release() {
    if (this.held) {
      this.lockDb.exec("ROLLBACK");
      this.held = false;
    }
  }
  close() {
    if (this.activeJob) throw new BusyError();
    this.release();
    this.lockDb.close();
    this.db.close();
  }
  exclusive(fn) {
    if (this.ownedJob()) return fn();
    if (this.jobContext.getStore()) throw new BusyError();
    this.acquire();
    try {
      return fn();
    } finally {
      this.release();
    }
  }
  event(caseId, type, payload, { executionId = null, attemptId = null } = {}) {
    this.run(
      "INSERT INTO events(case_id,execution_id,attempt_id,type,payload,created_at) VALUES (?,?,?,?,?,?)",
      caseId,
      executionId,
      attemptId,
      type,
      json(payload),
      now(),
    );
  }
  case(caseId) {
    const row = this.get("SELECT * FROM cases WHERE id=?", caseId);
    if (!row) throw Error("Unknown case");
    return { ...row, data: JSON.parse(row.data) };
  }
  createCase({ caseId = id(), workflow, version, data = {} }) {
    if (!workflow || !version) throw Error("Workflow and version required");
    return this.exclusive(() =>
      this.atomic(() => {
        this.run(
          "INSERT INTO cases(id,workflow,version,data,created_at) VALUES (?,?,?,?,?)",
          caseId,
          workflow,
          version,
          json(data),
          now(),
        );
        this.event(caseId, "case_registered", { workflow, version, data });
        return this.case(caseId);
      }),
    );
  }
  reviseCase(caseId, { data, expectedRevision, reason }) {
    this.assertCaseIdle(caseId);
    if (!reason) throw Error("A correction reason is required");
    return this.exclusive(() =>
      this.atomic(() => {
        this.checkRevision(caseId, expectedRevision);
        this.event(caseId, "case_revised", {
          previous: this.case(caseId).data,
          data,
          reason,
        });
        this.run(
          "UPDATE cases SET data=?,revision=revision+1 WHERE id=?",
          json(data),
          caseId,
        );
        this.invalidateEvidence(caseId);
        return this.case(caseId);
      }),
    );
  }
  addExtraction({
    documentId = id(),
    extractionId = id(),
    sourceHash,
    text,
    provenance,
  }) {
    if (
      !/^[a-f0-9]{64}$/.test(sourceHash) ||
      typeof text !== "string" ||
      !provenance
    )
      throw Error("Source hash, text and extraction provenance required");
    return this.exclusive(() =>
      this.atomic(() => {
        this.run(
          "INSERT OR IGNORE INTO documents VALUES (?,?)",
          documentId,
          now(),
        );
        this.run(
          "INSERT INTO extractions VALUES (?,?,?,?,?,?,?)",
          extractionId,
          documentId,
          sourceHash,
          textHash(text),
          text,
          json(provenance),
          now(),
        );
        return { documentId, extractionId };
      }),
    );
  }
  attachEvidence(caseId, { extractionId, role, expectedRevision }) {
    this.assertCaseIdle(caseId);
    return this.exclusive(() =>
      this.atomic(() => {
        this.checkRevision(caseId, expectedRevision);
        const e = this.get(
          "SELECT * FROM extractions WHERE id=?",
          extractionId,
        );
        if (!e || !role) throw Error("Unknown extraction or missing role");
        this.run(
          "INSERT INTO case_evidence VALUES (?,?,?,?) ON CONFLICT(case_id,document_id,role) DO UPDATE SET extraction_id=excluded.extraction_id",
          caseId,
          e.document_id,
          role,
          extractionId,
        );
        this.event(caseId, "evidence_attached", {
          extractionId,
          documentId: e.document_id,
          role,
        });
        this.bump(caseId);
        this.invalidateEvidence(caseId);
      }),
    );
  }
  invalidateEvidence(caseId) {
    // Until a node declares finer-grained evidence dependencies, invalidate all
    // completed conclusions for this case and their cross-case consumers.
    const pending = this.nodes(caseId).map((n) => [caseId, n.id]),
      seen = new Set();
    while (pending.length) {
      const [owner, node] = pending.shift(),
        key = json([owner, node]);
      if (seen.has(key)) continue;
      seen.add(key);
      for (const d of this.all(
        "SELECT consumer_case,consumer_node FROM consumed_facts WHERE producer_case=? AND producer_node=?",
        owner,
        node,
      ))
        pending.push([d.consumer_case, d.consumer_node]);
      this.run(
        "UPDATE nodes SET status='stale',reason='evidence_changed' WHERE case_id=? AND id=? AND status IN ('completed','skipped')",
        owner,
        node,
      );
      this.event(owner, "evidence_invalidated", {
        nodeId: node,
        sourceCase: caseId,
      });
      this.bump(owner);
    }
  }
  evidence(caseId) {
    this.case(caseId);
    return this.all(
      "SELECT e.*,c.role FROM case_evidence c JOIN extractions e ON e.id=c.extraction_id WHERE c.case_id=? ORDER BY e.document_id,c.role",
      caseId,
    ).map((e) => ({ ...e, provenance: JSON.parse(e.provenance) }));
  }
  extraction(extractionId) {
    const e = this.get("SELECT * FROM extractions WHERE id=?", extractionId);
    return e ? { ...e, provenance: JSON.parse(e.provenance) } : null;
  }
  linkCases(sourceCase, targetCase, relation) {
    this.assertCaseIdle(sourceCase);
    return this.exclusive(() =>
      this.atomic(() => {
        this.case(sourceCase);
        this.case(targetCase);
        if (!relation) throw Error("Relation required");
        this.run(
          "INSERT OR IGNORE INTO case_links VALUES (?,?,?)",
          sourceCase,
          targetCase,
          relation,
        );
        this.event(sourceCase, "case_linked", { targetCase, relation });
        this.bump(sourceCase);
      }),
    );
  }
  checkRevision(caseId, revision) {
    if (
      !Number.isSafeInteger(revision) ||
      this.case(caseId).revision !== revision
    )
      throw new ConflictError("Stale case revision; query again before replay");
  }
  bump(caseId) {
    this.run("UPDATE cases SET revision=revision+1 WHERE id=?", caseId);
  }
  nodes(caseId) {
    return this.all(
      "SELECT * FROM nodes WHERE case_id=? ORDER BY id",
      caseId,
    ).map((n) => ({
      ...n,
      output: n.output === null ? null : JSON.parse(n.output),
    }));
  }
  query({
    branch = null,
    status = null,
    reason = null,
    workflow = null,
    limit = 100,
    offset = 0,
  } = {}) {
    if (!Number.isSafeInteger(limit) || limit < 1 || limit > 1000)
      throw Error("Limit must be between 1 and 1000");
    if (!Number.isSafeInteger(offset) || offset < 0)
      throw Error("Offset must be a non-negative integer");
    return this.all(
      `SELECT c.id,c.workflow,c.version,c.revision,n.id AS node_id,n.branch,n.status,n.reason,n.latest_attempt FROM cases c LEFT JOIN nodes n ON n.case_id=c.id
   WHERE (? IS NULL OR n.branch=?) AND (? IS NULL OR n.status=?) AND (? IS NULL OR n.reason=?) AND (? IS NULL OR c.workflow=?) ORDER BY c.id,n.id LIMIT ? OFFSET ?`,
      branch,
      branch,
      status,
      status,
      reason,
      reason,
      workflow,
      workflow,
      limit,
      offset,
    );
  }
  history(caseId) {
    this.case(caseId);
    return this.all(
      "SELECT * FROM events WHERE case_id=? ORDER BY sequence",
      caseId,
    ).map((e) => ({ ...e, payload: JSON.parse(e.payload) }));
  }
  inspect(caseId) {
    return {
      case: this.case(caseId),
      nodes: this.nodes(caseId),
      evidence: this.evidence(caseId),
      links: this.all(
        "SELECT * FROM case_links WHERE source_case=? OR target_case=?",
        caseId,
        caseId,
      ),
      executions: this.all(
        "SELECT * FROM executions WHERE case_id=? ORDER BY created_at,id",
        caseId,
      ),
      attempts: this.all(
        "SELECT * FROM attempts WHERE case_id=? ORDER BY created_at,id",
        caseId,
      ),
      effects: this.all("SELECT * FROM effects WHERE case_id=?", caseId).map(
        (e) => ({
          ...e,
          plan: JSON.parse(e.plan),
          value: e.value ? JSON.parse(e.value) : null,
          records: e.records ? JSON.parse(e.records) : [],
        }),
      ),
      history: this.history(caseId),
    };
  }
}
