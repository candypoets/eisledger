import { upsertEvent, getEvent } from "../workflow-runtime/index.mjs";
import { json, hash, now } from "../workflow-runtime/registry.mjs";
import { ensureAccountingCase } from "./accounting_events.mjs";

// One-time projection of pre-event case/node execution state into domain
// events. Legacy rows are never rewritten: each v1 node becomes an event in
// the matching terminal bucket, work that v1 admitted but never executed
// becomes ready events, and blocked settlement/reconciliation-shaped work
// becomes replayable events with their wake subscriptions. A completed v1
// accounting execution collapses the decomposed stage chain: p.received
// FINALIZED plus the terminal stage event (recorded / mapped /
// configuration_resolved) as its first hierarchical child; mid-chain stage
// events are never synthesized because their stage content is not
// recoverable from the v1 output. Re-running is safe: deterministic ids
// deduplicate already-projected rows.

const DOC_KIND_TO_EVENT = {
  invoice: "invoice.received", credit_note: "credit_note.received",
  pos_receipt: "pos_receipt.received", pos_exception: "pos_exception.received",
  bank_statement: "bank_statement.received", payroll_inputs: "payroll_inputs.received",
};
const CASE_KIND_TO_EVENT = {
  invoice: "invoice.received", credit_note: "credit_note.received",
  pos_receipt: "pos_receipt.received", pos_exception: "pos_exception.received",
  bank_statement: "bank_statement.received", payroll: "payroll_inputs.received",
};
// Terminal stage of each decomposed accounting chain, projected as the first
// hierarchical child of p.received for completed v1 executions. pos_exception
// has no stage chain: its received event carries the result alone.
const TERMINAL_STAGE_KIND = {
  invoice: "invoice.source_verified", credit_note: "credit_note.source_verified",
  pos_receipt: "pos_receipt.source_verified", bank_statement: "bank_statement.completed",
  payroll: "payroll.prepared", pos_exception: "pos_exception.completed",
};

function stopDetails(registry, caseId, node) {
  const stop = registry.history(caseId).findLast((e) => e.type === "step_stopped" && e.attempt_id === node.latest_attempt);
  return stop?.payload.reason === node.reason && stop?.payload.status === node.status ? stop.payload.details ?? {} : {};
}

function terminal(node, registry, caseId) {
  // Map a v1 terminal node state to a projected bucket.
  const details = stopDetails(registry, caseId, node);
  if (node.status === "completed") return { bucket: "finalized", result: node.output ?? null };
  if (node.status === "skipped") return { bucket: "finalized", result: null, detail: { skipped: node.reason } };
  if (details.owner === "client" && typeof details.request === "string")
    return { bucket: "replayable", reason: node.reason, detail: details };
  return { bucket: "failed", reason: node.reason, detail: { statusHint: node.status, ...details } };
}

const ready = (node) => ["pending", "running", "interrupted", "stale"].includes(node.status);

function projectCase(registry, caseId, workflow, actor) {
  const nodes = registry.nodes(caseId);
  const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
  const item = registry.case(caseId);
  const base = { timestamp: item.created_at, caseId, tags: { run_id: "legacy-projection", legacy_case_id: caseId } };
  const put = (input, projected) =>
    upsertEvent(registry, { actor, ...input }, { actor, projected: projected ?? null });

  if (workflow === "mail-intake") {
    const route = byId.route;
    if (!route) return;
    const documents = registry.all("SELECT target_case FROM case_links WHERE source_case=? AND relation='supplied_evidence'", caseId)
      .flatMap(({ target_case }) => {
        const extraction = registry.evidence(target_case).find((e) => e.role === "document");
        return extraction ? [{ documentId: extraction.document_id, caseId: target_case,
          sourcePath: extraction.provenance.sourcePath, sourceHash: extraction.source_hash }] : [];
      });
    const content = { ...(typeof item.data === "object" ? item.data : {}), documents };
    if (ready(route)) put({ ...base, id: caseId, kind: "email.received", content });
    else {
      const t = terminal(route, registry, caseId);
      put({ ...base, id: caseId, kind: "email.received", content }, { ...t, revision: route.revision });
    }
    const gate = byId["requested-work"];
    if (gate && gate.status !== "skipped") {
      const input = { ...base, id: `${caseId}:requested-work`, kind: "email.accounting_requested",
        content: { route: route.output?.route ?? null }, parentId: caseId };
      if (ready(gate)) put(input);
      else put(input, { ...terminal(gate, registry, caseId), revision: gate.revision });
    }
    return;
  }

  if (workflow === "evidence-import-review") {
    const node = byId.import;
    if (!node) return;
    const parentId = caseId.split(":evidence-import")[0];
    const error = item.data?.error ?? null;
    const input = { ...base, id: `${caseId}:${hash({ error }).slice(0, 16)}`, kind: "email.evidence_import",
      content: { error }, parentId: getEvent(registry, parentId) ? parentId : null };
    if (ready(node)) put(input);
    else put(input, { ...terminal(node, registry, caseId), revision: node.revision });
    return;
  }

  if (workflow === "document-intake") {
    const classify = byId.classify;
    if (!classify) return;
    const documentId = caseId.slice("document:".length);
    const currentExtraction = registry.evidence(caseId).find((e) => e.role === "document");
    const received = { ...base, id: `${caseId}:${currentExtraction?.id ?? "none"}`, kind: "document.received",
      content: { documentId, extractionId: currentExtraction?.id ?? null } };
    if (ready(classify)) put(received);
    else put(received, { ...terminal(classify, registry, caseId), revision: classify.revision });
    if (classify.status !== "completed") return;
    const classification = classify.output;
    const archive = byId.archive, readiness = byId.readiness;
    const classifiedId = `${received.id}:classified`;
    if (archive && readiness) {
      const input = { ...base, id: classifiedId, kind: "document.classified", parentId: received.id,
        content: { documentId, sourceId: classification.sourceId ?? null, classification } };
      if (archive.status === "skipped") put(input, { bucket: "finalized", result: null, detail: { skipped: archive.reason } });
      else if (archive.status !== "completed")
        put(input, { bucket: "failed", reason: archive.reason, detail: { statusHint: archive.status, ...stopDetails(registry, caseId, archive) } });
      else if (ready(readiness)) put(input);
      else put(input, { ...terminal(readiness, registry, caseId), revision: readiness.revision });
    }
    if (archive?.status === "completed") {
      const archived = archive.output;
      put({ ...base, id: `${classifiedId}_1`, kind: "document.archived", parentId: classifiedId,
        content: { documentId, category: classification.category, ...archived } },
        { bucket: "finalized", detail: { accepted: true } });
    }
    // Accounting admission for sources v1 accepted but never executed.
    const eventKind = DOC_KIND_TO_EVENT[classification.kind];
    if (eventKind && archive?.status === "completed" && classification.scope === "tenant" && !classification.reason) {
      const existing = registry.get("SELECT target_case FROM case_links WHERE source_case=? AND relation='accounting_source'", caseId);
      if (!existing) {
        const extraction = registry.evidence(caseId).find((e) => e.role === "document");
        const caseKind = classification.kind === "payroll_inputs" ? "payroll" : classification.kind;
        const accountingId = `accounting:${caseKind}:${hash([extraction.source_hash])}`;
        ensureAccountingCase(registry, { kind: caseKind, caseId: accountingId, sourceIds: [documentId], intakeCaseId: caseId });
        const mail = registry.get("SELECT source_case FROM case_links WHERE target_case=? AND relation='supplied_evidence'", caseId)?.source_case;
        put({ ...base, id: accountingId, kind: eventKind, caseId: accountingId,
          content: { documentId, sourceHash: extraction?.source_hash ?? null },
          parentId: classifiedId, rootId: mail && getEvent(registry, mail) ? mail : undefined, dependencies: ["document.classified", "document.archived", "payments.updated"] });
      }
    }
    return;
  }

  if (workflow.startsWith("accounting-")) {
    const caseKind = workflow.slice("accounting-".length);
    const eventKind = CASE_KIND_TO_EVENT[caseKind];
    if (!eventKind) return;
    const execute = byId.execute;
    if (!execute) return;
    const fullOutput = (() => {
      if (execute.status !== "completed") return null;
      const base = execute.output;
      const attachments = byId["source-attachments"]?.status === "completed" ? byId["source-attachments"].output?.attachments ?? [] : [];
      const artifacts = byId.deliverables?.status === "completed" ? byId.deliverables.output?.artifacts ?? [] : [];
      return { ...base, attachments, artifacts };
    })();
    const sourceCase = registry.get("SELECT source_case FROM case_links WHERE target_case=? AND relation='accounting_source'", caseId)?.source_case;
    const mail = sourceCase && registry.get("SELECT source_case FROM case_links WHERE target_case=? AND relation='supplied_evidence'", sourceCase)?.source_case;
    const parentId = sourceCase ? registry.get(
      "SELECT id FROM domain_events WHERE case_id=? AND kind='document.classified' ORDER BY created_at DESC,id DESC LIMIT 1", sourceCase,
    )?.id ?? null : null;
    const documentId = item.data?.sourceIds?.[0] ?? null;
    const sourceHash = sourceCase ? registry.evidence(sourceCase).find((e) => e.role === "document")?.source_hash ?? null : null;
    const input = { ...base, id: caseId, kind: eventKind,
      content: { documentId, sourceHash },
      parentId: parentId && getEvent(registry, parentId) ? parentId : null,
      rootId: mail && getEvent(registry, mail) ? mail : undefined, dependencies: ["document.classified", "document.archived", "payments.updated"] };
    const terminalKind = ["invoice", "credit_note", "pos_receipt"].includes(caseKind) &&
      (fullOutput?.records ?? []).some(record => record.model === "account.move" && record.state === "posted")
      ? `${caseKind}.posted` : TERMINAL_STAGE_KIND[caseKind] ?? null;
    // Id of the projected terminal stage event; null when the v1 execution
    // did not reach a successful outcome (or the kind has no stage chain).
    let stageId = null;
    if (ready(execute)) put(input);
    else if (execute.status === "completed") {
      const deliverables = byId.deliverables;
      if (!deliverables || deliverables.status === "completed" || deliverables.status === "skipped") {
        put(input, { bucket: "finalized", result: terminalKind ? undefined : fullOutput, revision: execute.revision });
        if (terminalKind) {
          stageId = `${caseId}_1`;
          const content = { documentId, sourceHash, ...fullOutput };
          put({ ...base, id: stageId, kind: terminalKind, content, parentId: caseId },
            { bucket: "finalized", result: fullOutput, revision: execute.revision });
        }
      } else {
        const details = stopDetails(registry, caseId, deliverables);
        put(input, { bucket: "failed", reason: deliverables.reason,
          detail: { statusHint: deliverables.status, ...details, output: fullOutput }, revision: execute.revision });
      }
    } else put(input, { ...terminal(execute, registry, caseId), revision: execute.revision });
    // Dependent events with their own wake semantics.
    if (fullOutput) {
      const settlement = byId.settlement;
      if (settlement && caseKind === "pos_receipt" && settlement.status !== "skipped") {
        const sInput = { ...base, id: stageId ? `${stageId}_1` : `${caseId}_2`, kind: "pos_receipt.settlement",
          parentId: stageId ?? caseId,
          content: { saleId: fullOutput.result?.id ?? null, documentId }, dependencies: ["document.classified", "document.archived", "payments.updated"] };
        if (ready(settlement)) put(sInput);
        else if (["blocked"].includes(settlement.status) && !stopDetails(registry, caseId, settlement).request)
          put(sInput, { bucket: "replayable", reason: settlement.reason, detail: stopDetails(registry, caseId, settlement) });
        else put(sInput, { ...terminal(settlement, registry, caseId), revision: settlement.revision });
      }
      const move = (fullOutput.records ?? []).find((r) => r.model === "account.move" && r.state === "posted");
      if (move && stageId && ["invoice", "credit_note"].includes(caseKind)) {
        const kind = caseKind === "invoice" ? "invoice.reconciliation" : "credit_note.reconciliation";
        put({ ...base, id: `${stageId}_1`, kind, caseId, parentId: stageId,
          content: { moveId: move.id, documentId }, dependencies: ["payments.updated"] });
      }
      if (caseKind === "bank_statement" && stageId && !fullOutput.needsReview && (fullOutput.records ?? []).length)
        put({ ...base, id: `${stageId}_1`, kind: "payments.updated", caseId, parentId: stageId,
          content: { statement: caseId, rows: fullOutput.records.map((r) => r.id) } }, { bucket: "finalized", detail: { accepted: true } });
    }
  }
}

export function projectLegacyExecution(registry, { actor = "legacy-projection" } = {}) {
  if (registry.get("SELECT value FROM metadata WHERE key='legacy_events_projection'")) return false;
  for (const { id, workflow } of registry.all("SELECT id,workflow FROM cases ORDER BY created_at,id"))
    projectCase(registry, id, workflow, actor);
  registry.atomic(() => {
    if (registry.get("SELECT value FROM metadata WHERE key='legacy_events_projection'")) return;
    registry.run("INSERT INTO metadata VALUES ('legacy_events_projection', ?)", json({ at: now(), actor }));
  });
  return true;
}
