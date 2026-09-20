import {
  id,
  now,
  json,
  hash,
  Blocked,
  ReviewRequired,
  Skipped,
  ConflictError,
} from "./registry.mjs";

// Definitions are pinned code, not serialized closures. Node IDs identify economic
// components; branch names are reusable query labels, never effect identities.
export function defineWorkflow({ name, version, nodes }) {
  if (!name || !version || !Array.isArray(nodes) || !nodes.length)
    throw Error("Workflow definition required");
  const pending = new Map();
  for (const node of nodes) {
    if (
      !node.id ||
      !node.branch ||
      typeof node.run !== "function" ||
      pending.has(node.id)
    )
      throw Error("Unique node id, branch and run required");
    pending.set(node.id, { ...node, requires: [...(node.requires ?? [])] });
  }
  const ordered = [];
  while (pending.size) {
    const next = [...pending.values()].find((n) =>
      n.requires.every((d) => ordered.some((x) => x.id === d)),
    );
    if (!next) throw Error("Unknown dependency or cyclic graph");
    ordered.push(next);
    pending.delete(next.id);
  }
  return Object.freeze({ name, version, nodes: ordered });
}

export async function runWorkflow(
  registry,
  workflow,
  { caseId, actor, from = null, expectedRevision, services = {} },
) {
  const r = registry;
  if (!actor) throw Error("Execution actor required");
  const lease = await r.enterCase(caseId);
  let executionId;
  try {
    const current = r.case(caseId);
    r.checkRevision(caseId, expectedRevision);
    if (
      current.workflow !== workflow.name ||
      current.version !== workflow.version
    )
      throw new ConflictError("Pinned workflow version mismatch");
    if (from !== null && !workflow.nodes.some((n) => n.id === from))
      throw Error("Unknown restart node");
    const selected = new Set();
    for (const n of workflow.nodes)
      if (
        from === null ||
        n.id === from ||
        n.requires.some((d) => selected.has(d))
      )
        selected.add(n.id);
    const manifest = json(
      workflow.nodes.map((n) => ({
        id: n.id,
        branch: n.branch,
        requires: n.requires,
      })),
    );
    const known = r.get(
      "SELECT manifest FROM definitions WHERE name=? AND version=?",
      workflow.name,
      workflow.version,
    );
    if (known && known.manifest !== manifest)
      throw new ConflictError(
        "Workflow topology changed without a version change",
      );
    const previous = r.get(
      "SELECT id FROM executions WHERE case_id=? ORDER BY rowid DESC LIMIT 1",
      caseId,
    );
    executionId = id();
    r.atomic(() => {
      r.run(
        "INSERT OR IGNORE INTO definitions VALUES (?,?,?)",
        workflow.name,
        workflow.version,
        manifest,
      );
      // The separate OS-backed lock can only be acquired after the old holder has
      // exited/released it. No timeout can steal a running tenant execution.
      for (const e of r.all(
        "SELECT * FROM executions WHERE status='running'",
      )) {
        if (lease.job?.executions.has(e.id)) continue;
        r.run("UPDATE executions SET status='interrupted' WHERE id=?", e.id);
        r.event(e.case_id, "execution_interrupted", {}, { executionId: e.id });
        r.run(
          "UPDATE nodes SET status='interrupted',reason='process_interrupted' WHERE case_id=? AND status='running'",
          e.case_id,
        );
        r.bump(e.case_id);
      }
      r.run(
        "INSERT INTO executions VALUES (?,?,?,?,?,?,?,?,?)",
        executionId,
        caseId,
        actor,
        from === null ? "run" : "replay",
        from,
        workflow.version,
        "running",
        now(),
        previous?.id ?? null,
      );
      for (const n of workflow.nodes) {
        const existing = r.get(
          "SELECT branch FROM nodes WHERE case_id=? AND id=?",
          caseId,
          n.id,
        );
        if (existing && existing.branch !== n.branch)
          throw new ConflictError(
            "Definition changed without a version change",
          );
        r.run(
          "INSERT OR IGNORE INTO nodes(case_id,id,branch,status) VALUES (?,?,?,'pending')",
          caseId,
          n.id,
          n.branch,
        );
      }
      r.event(
        caseId,
        "execution_started",
        { actor, from, selected: [...selected], version: workflow.version },
        { executionId },
      );
      r.bump(caseId);
    });
    lease.job?.executions.add(executionId);
    for (const node of workflow.nodes) {
      if (!selected.has(node.id)) continue;
      const dependencies = node.requires.map((d) =>
        r.get("SELECT * FROM nodes WHERE case_id=? AND id=?", caseId, d),
      );
      const unavailable = dependencies.filter(
        (d) => !["completed", "skipped"].includes(d.status),
      );
      if (unavailable.length) {
        r.atomic(() => {
          r.run(
            "UPDATE nodes SET status='blocked',reason='dependency_unavailable' WHERE case_id=? AND id=?",
            caseId,
            node.id,
          );
          r.event(
            caseId,
            "node_blocked",
            {
              nodeId: node.id,
              reason: "dependency_unavailable",
              dependencies: unavailable.map((d) => ({
                id: d.id,
                status: d.status,
              })),
            },
            { executionId },
          );
          r.bump(caseId);
        });
        continue;
      }
      const attemptId = id(),
        scope = { executionId, attemptId };
      const consumed = dependencies.map((d) => ({
        caseId,
        nodeId: d.id,
        revision: d.revision,
      }));
      r.atomic(() => {
        r.run(
          "INSERT INTO attempts VALUES (?,?,?,?,?,?)",
          attemptId,
          executionId,
          caseId,
          node.id,
          json(consumed),
          now(),
        );
        r.run(
          "UPDATE nodes SET status='running',reason=NULL,latest_attempt=? WHERE case_id=? AND id=?",
          attemptId,
          caseId,
          node.id,
        );
        r.run(
          "DELETE FROM consumed_facts WHERE consumer_case=? AND consumer_node=?",
          caseId,
          node.id,
        );
        for (const d of consumed)
          recordDependency(r, caseId, node.id, attemptId, d);
        r.event(
          caseId,
          "step_started",
          { nodeId: node.id, branch: node.branch, dependencies: consumed },
          scope,
        );
        r.bump(caseId);
      });
      const emit = (type, payload) => r.event(caseId, type, payload, scope);
      const ctx = {
        case: r.case(caseId),
        evidence: r.evidence(caseId),
        services,
        inputs: Object.fromEntries(
          dependencies.map((d) => [d.id, JSON.parse(d.output)]),
        ),
        block: (reason, details) => {
          throw new Blocked(reason, details);
        },
        review: (reason, details) => {
          throw new ReviewRequired(reason, details);
        },
        skip: (reason, details) => {
          if (
            r.get(
              "SELECT id FROM effects WHERE case_id=? AND owner_node=?",
              caseId,
              node.id,
            )
          )
            throw new ReviewRequired("cannot_skip_native_effect", {
              nodeId: node.id,
              reason,
            });
          throw new Skipped(reason, details);
        },
        read: async (descriptor, fn) => {
          const callId = id();
          emit("read_started", { callId, descriptor });
          try {
            const value = await fn();
            emit("read_completed", { callId, descriptor, value });
            return value;
          } catch (error) {
            emit("read_failed", { callId, message: String(error.message) });
            throw error;
          }
        },
        ask: async (packet, options = {}) => {
          if (typeof services.ask !== "function")
            throw Error("services.ask required");
          const callId = id();
          emit("decision_requested", { callId, packet, options });
          try {
            const answer = await services.ask(packet, options);
            emit("decision_received", { callId, answer });
            return answer;
          } catch (error) {
            emit("decision_failed", { callId, message: String(error.message) });
            throw error;
          }
        },
        consume: (producerCase, producerNode) => {
          if (producerCase === caseId)
            throw Error(
              "Declare same-case dependencies with requires so replay can select their descendants",
            );
          const producer = r.get(
            "SELECT * FROM nodes WHERE case_id=? AND id=?",
            producerCase,
            producerNode,
          );
          if (lease.job?.cases.has(producerCase) || !producer || producer.status !== "completed")
            throw new Blocked("dependency_unavailable", {
              producerCase,
              producerNode,
            });
          const fact = {
            caseId: producerCase,
            nodeId: producerNode,
            revision: producer.revision,
          };
          r.atomic(() => {
            recordDependency(r, caseId, node.id, attemptId, fact);
            emit("fact_consumed", fact);
          });
          return JSON.parse(producer.output);
        },
        effect: (key, handlers) =>
          performEffect(r, { caseId, nodeId: node.id, scope }, key, handlers),
      };
      try {
        const context = node.buildContext
          ? await r.caseContext.run(caseId, () => node.buildContext(ctx))
          : { case: ctx.case.data, evidence: ctx.evidence, inputs: ctx.inputs };
        emit("context_built", { context });
        const output = await r.caseContext.run(caseId, () => node.run(ctx, context));
        json(output);
        r.atomic(() => {
          const old = r.get(
            "SELECT output FROM nodes WHERE case_id=? AND id=?",
            caseId,
            node.id,
          );
          const changed = old.output !== json(output);
          if (changed) invalidate(r, caseId, node.id, new Set());
          r.run(
            "UPDATE nodes SET status='completed',reason=NULL,output=?,revision=revision+? WHERE case_id=? AND id=?",
            json(output),
            changed ? 1 : 0,
            caseId,
            node.id,
          );
          emit("step_completed", { nodeId: node.id, output });
          r.bump(caseId);
        });
      } catch (error) {
        const status =
          error instanceof Skipped
            ? "skipped"
            : error instanceof ReviewRequired
              ? "needs_review"
              : error instanceof Blocked
                ? "blocked"
                : "failed";
        r.atomic(() => {
          invalidate(r, caseId, node.id, new Set());
          r.run(
            "UPDATE nodes SET status=?,reason=? WHERE case_id=? AND id=?",
            status,
            error.reason ?? "execution_error",
            caseId,
            node.id,
          );
          if (status === "skipped")
            r.run(
              "UPDATE nodes SET output=?,revision=revision+1 WHERE case_id=? AND id=?",
              "null",
              caseId,
              node.id,
            );
          emit("step_stopped", {
            nodeId: node.id,
            status,
            reason: error.reason ?? "execution_error",
            message: String(error.message),
            details: error.details ?? {},
          });
          r.bump(caseId);
        });
      }
    }
    r.atomic(() => {
      const complete = r
        .nodes(caseId)
        .every((n) => ["completed", "skipped"].includes(n.status));
      r.run(
        "UPDATE executions SET status=? WHERE id=?",
        complete ? "completed" : "incomplete",
        executionId,
      );
      r.event(
        caseId,
        "execution_finished",
        { status: complete ? "completed" : "incomplete" },
        { executionId },
      );
      r.bump(caseId);
    });
    return r.inspect(caseId);
  } catch (error) {
    if (
      executionId &&
      r.get("SELECT id FROM executions WHERE id=?", executionId)
    )
      r.atomic(() => {
        r.run("UPDATE executions SET status='failed' WHERE id=?", executionId);
        r.event(
          caseId,
          "execution_failed",
          { message: String(error.message) },
          { executionId },
        );
        r.bump(caseId);
      });
    throw error;
  } finally {
    lease.job?.executions.delete(executionId);
    lease.release();
  }
}

function recordDependency(r, caseId, nodeId, attemptId, d) {
  r.run(
    `INSERT INTO consumed_facts VALUES (?,?,?,?,?,?) ON CONFLICT(consumer_case,consumer_node,producer_case,producer_node)
 DO UPDATE SET producer_revision=excluded.producer_revision,attempt_id=excluded.attempt_id`,
    caseId,
    nodeId,
    d.caseId,
    d.nodeId,
    d.revision,
    attemptId,
  );
}
function invalidate(r, caseId, nodeId, visited) {
  const key = json([caseId, nodeId]);
  if (visited.has(key)) return;
  visited.add(key);
  for (const d of r.all(
    "SELECT * FROM consumed_facts WHERE producer_case=? AND producer_node=?",
    caseId,
    nodeId,
  )) {
    if (visited.has(json([d.consumer_case, d.consumer_node]))) continue;
    r.run(
      "UPDATE nodes SET status='stale',reason='dependency_changed' WHERE case_id=? AND id=?",
      d.consumer_case,
      d.consumer_node,
    );
    r.event(d.consumer_case, "dependency_invalidated", {
      nodeId: d.consumer_node,
      producerCase: caseId,
      producerNode: nodeId,
      consumedRevision: d.producer_revision,
    });
    r.bump(d.consumer_case);
    invalidate(r, d.consumer_case, d.consumer_node, visited);
  }
}

async function performEffect(
  r,
  { caseId, nodeId, scope },
  key,
  { plan, recover, dispatch, verify },
) {
  if (
    !key ||
    typeof recover !== "function" ||
    typeof dispatch !== "function" ||
    typeof verify !== "function"
  )
    throw Error("Effect key, recovery, dispatch and verification required");
  const emit = (type, payload) =>
    r.event(caseId, type, { nodeId, key, ...payload }, scope);
  const planHash = hash(plan);
  let effect = r.get(
    "SELECT * FROM effects WHERE case_id=? AND logical_key=?",
    caseId,
    key,
  );
  if (effect && effect.plan_hash !== planHash)
    throw new ReviewRequired("effect_plan_changed", {
      key,
      effectId: effect.id,
    });
  if (!effect) {
    const effectId = id();
    r.atomic(() => {
      r.run(
        "INSERT INTO effects VALUES (?,?,?,?,?,?,?,?,?,?)",
        effectId,
        caseId,
        key,
        json(plan),
        planHash,
        "planned",
        null,
        null,
        now(),
        nodeId,
      );
      emit("effect_planned", { effectId, plan });
    });
    effect = r.get("SELECT * FROM effects WHERE id=?", effectId);
  }
  const operation = {
    id: effect.id,
    key,
    plan: JSON.parse(effect.plan),
    identity: r.identity,
  };
  const save = (status, value = null, records = []) =>
    r.atomic(() => {
      r.run(
        "UPDATE effects SET status=?,value=?,records=? WHERE id=?",
        status,
        json(value),
        json(records),
        effect.id,
      );
      emit("effect_state", { effectId: effect.id, status, value, records });
    });
  // Recovery is mandatory even on a first dispatch: the registry is not atomic
  // with Odoo and the ledger may contain a previously established operation.
  let recovered;
  try {
    recovered = await recover(operation);
    emit("effect_recovery", { effectId: effect.id, result: recovered });
  } catch (error) {
    throw new ReviewRequired("effect_recovery_failed", {
      key,
      message: String(error.message),
    });
  }
  if (
    !recovered ||
    !["applied", "absent", "unknown"].includes(recovered.status)
  )
    throw new ReviewRequired("invalid_effect_recovery", { key });
  let value, records;
  if (recovered.status === "unknown")
    throw new ReviewRequired("effect_outcome_unknown", { key });
  if (recovered.status === "applied") {
    ({ value, records } = recovered);
    validateRecords(records, r.identity);
    json(value);
    if (
      ["verified", "confirmed_applied"].includes(effect.status) &&
      (effect.value !== json(value) || effect.records !== json(records))
    )
      throw new ReviewRequired("native_effect_identity_changed", {
        key,
        effectId: effect.id,
      });
    save("confirmed_applied", value, records);
    emit("effect_reused", { effectId: effect.id });
  } else {
    if (["verified", "confirmed_applied"].includes(effect.status))
      throw new ReviewRequired("native_effect_missing", { key });
    // A mere empty search is not proof after an uncertain dispatch. Adapters must
    // establish absence against a durable native idempotency/recovery contract.
    if (effect.status !== "planned" && recovered.safeToDispatch !== true)
      throw new ReviewRequired("effect_outcome_unknown", { key });
    save("confirmed_not_applied");
    save("dispatch_started");
    try {
      const result = await dispatch(operation);
      ({ value, records } = result);
      validateRecords(records, r.identity);
      json(value);
    } catch (error) {
      save("outcome_unknown");
      throw new ReviewRequired("effect_outcome_unknown", {
        key,
        message: String(error.message),
      });
    }
    save("confirmed_applied", value, records);
  }
  let verification;
  try {
    verification = await verify({ ...operation, value, records });
    emit("effect_verification", { effectId: effect.id, result: verification });
  } catch (error) {
    throw new ReviewRequired("native_effect_verification_failed", {
      key,
      message: String(error.message),
    });
  }
  if (verification?.ok !== true)
    throw new ReviewRequired("native_effect_drift", {
      key,
      verification: verification ?? null,
    });
  save("verified", value, records);
  return value;
}
function validateRecords(records, identity) {
  if (
    !Array.isArray(records) ||
    !records.length ||
    records.some(
      (r) =>
        r.ledgerId !== identity.ledgerId ||
        r.companyId !== identity.companyId ||
        !r.model ||
        !Number.isSafeInteger(r.id) ||
        r.id < 1,
    )
  )
    throw Error("Scoped native record identities required");
}
