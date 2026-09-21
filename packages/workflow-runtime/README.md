# Durable workflow registry

The production JS runner uses `events.mjs` as its sole execution engine. It
supervises accounting and vault loops, then final correspondence outside both.
The outer coordinator owns verified email, tenant isolation, workspaces and delivery.

The legacy case/node runtime (`runtime.mjs`) remains for historical adapters and
regression tests. Its API documentation below does not authorize introducing a
nested scheduler into production accounting handlers. Dossiers retain evidence
and audit links; events own scheduling, dependencies, replay and completion.

## Event execution

Every domain event has the same JSON envelope:

```json
{
  "id": "deterministic identity for deduplication",
  "timestamp": "occurrence time",
  "kind": "document.received",
  "content": { "task": "parameters, JSON-compatible" },
  "dependencies": ["payments.updated"],
  "tags": { "run_id": "creation-run" }
}
```

`dependencies` are immutable event **kind** names that may wake this event for another
attempt. Parking cannot override them. The SQL subscription view projects exactly
these names; no independently mutable subscription list exists. All envelope fields,
including tags, are immutable. Everything else — bucket, attempt history, stop reasons/details,
parent/root correlation, dossier link, revision, wake watermark, claim marker
— is execution bookkeeping in separate columns/tables, not a second domain
model. The catalog (`defineEventCatalog`) maps each kind to a handler or
declares it explicitly terminal; terminal kinds are accepted into FINALIZED at
insert. Kinds with no handler and no terminal declaration fail as
`unknown_event_kind` — they never silently finalize.

Handlers compose ordinary code, classifiers, LLM calls and Odoo operations.
Each completed attempt is triaged into exactly three buckets:

| bucket | meaning |
| --- | --- |
| `failed` | technical failure, unknown kind, or interpretation needing intervention; reason and attempts preserved |
| `replayable` | missing information; reason + dependency kinds preserved; wakes on a newly finalized subscribed kind |
| `finalized` | processing and successor publication complete (one transaction), or terminal acceptance; never automatically re-enters |

Semantics that hold by construction:

- Wake-ups: finalizing an event appends one signal row; parked subscribers of
  that kind wake in the same transaction. A parked event records a watermark,
  so only signals newer than its park wake it — re-parking never self-wakes
  and never spins; there is no busy retry of missing information.
- Dedup: re-delivering the same id with an identical envelope is a no-op.
  Conflicting content, dependencies, tags or an explicit different timestamp are
  rejected. Corrected information requires a new event. Children receive stable
  hierarchical IDs. Successor publication is atomic with parent finalization;
  `durable: true` emissions additionally survive a park/failure.
- Handlers call `enqueue`, `finalize`, `park` or `fail` directly. Returned values
  are ignored; a handler that exits without disposition fails visibly. Outputs
  belong in successor content, diagnostics and reasons in attempts/bookkeeping.
- The bounded asynchronous runner waits for admitted handlers and awaited bucket
  operations. A dispatch budget stops an incomplete run. `phase` filters the same
  engine for accounting, vault and correspondence. `enqueueAtFixedPoint` combines
  the final wake/ready check with settlement insertion in one intake-serialized
  SQLite transaction, while the caller retains the tenant job lock.
- Attempts retain reason, emitted IDs, actor and handler version. A process killed
  mid-attempt leaves an interrupted attempt on restart; native writes require
  handler-owned recovery before retry.
- Replay preserves the exact envelope and prior history. An older resolved event
  keeps its original run tag; a successor can carry the current run,
  `resolved_event_id` and actual `unblocked_by` evidence.

```js
import { Registry, defineEventCatalog, upsertEvent, runEventLoop } from "./packages/workflow-runtime/index.mjs";

const catalog = defineEventCatalog({
  "payment.received": { version: "1", handler: async (ctx) => {
    if (!ctx.services.ledger.has(ctx.event.content.ref))
      ctx.park("no_matching_invoice");
    ctx.enqueue("payment.reconciled", { ref: ctx.event.content.ref });
    ctx.finalize();
  } },
  "invoice.recorded": { terminal: true },
  "payment.reconciled": { terminal: true },
});
await upsertEvent(registry, { id: "payment:1", kind: "payment.received",
  content: { ref: "INV-1" }, dependencies: ["invoice.recorded"] }, { catalog });
await runEventLoop(registry, catalog, { actor: "job:1", services });
```

Legacy case/node state is upgraded additively (schema version 2); the
application catalog projects it into events once — see the tenant-workflows
package for the shipped projection.

## Run the tests

Node 22.12 or newer with `node:sqlite` support (experimental in Node 22.12):

```sh
cd packages/workflow-runtime
npm test
```

There are no npm dependencies. Tests use temporary registries and a separate,
durable fake native ledger. They never connect to live Odoo. The cash-deposit
example copies supplied facts; it performs no accounting calculations.

The separately enabled [POS-48 integration probe](integration/README.md) runs the
existing Jev executor against a fresh synthetic Odoo tenant, kills its process
after a native posting, and performs restart/replay. It establishes the legacy
executor's recovery baseline; it does not claim that executor has been migrated
to this runtime. It is never run by `npm test`.

## Legacy case/node API reference

The remaining sections document the retained historical case/node API and its
native-effect protocol. They are not the production event scheduling architecture
and must not be embedded as another engine inside accounting handlers.

### Ownership and identities

```mermaid
flowchart TD
    Document[Source document] --> OCR[Immutable extraction versions]
    OCR --> Case[Economic case]
    Case --> Nodes[Named node instances and current status]
    Case --> Execution[Execution: actor, version, replay boundary]
    Execution --> Attempt[Immutable branch attempts]
    Attempt --> Audit[Context, reads, prompts, decisions, outputs]
    Attempt --> Effect[Stable native operation and immutable plan]
    Effect --> Native[One or more scoped Odoo records]
    Nodes --> Dependencies[Consumed output revisions]
    Dependencies --> Related[Dependent cases and nodes]
```

An economic case might be a sale, deposit, provider settlement or return. It is
not necessarily one document or one Odoo record. Several documents can support
one case; one document can support several cases. Related cases use `linkCases`.

Four identities must remain separate:

| Identity                   | Example                                     | Stability                                     |
| -------------------------- | ------------------------------------------- | --------------------------------------------- |
| Source document/extraction | `bank-document` / generated extraction UUID | Corrected OCR creates a new extraction        |
| Economic case              | `deposit-42`                                | Same deposit even if OCR changes or rows move |
| Node instance              | `cash-leg`, or `refund:return-2:post`       | Component identity, not array position        |
| Native operation           | case + `deposit.cash`                       | Same intended posting across every replay     |

`branch` is a query label shared by many node instances. Never derive a case or
effect identity solely from a file hash, OCR row number or fresh execution ID.
If evidence does not establish whether two inputs represent the same economic
case, record a review exception rather than guessing or posting both.

## What is persisted

| Table                      | Purpose                                                                           |
| -------------------------- | --------------------------------------------------------------------------------- |
| `cases`                    | Stable economic identity, workflow/version, current facts, optimistic revision    |
| `nodes`                    | Per-instance branch/status/blocker and current output revision                    |
| `executions`               | Run/replay, actor, selected boundary, parent execution and result                 |
| `attempts`                 | Immutable attempt identity and declared consumed dependencies                     |
| `events`                   | Append-only audit of transitions, full contexts, reads, prompts, answers, effects |
| `documents`, `extractions` | Document identity and immutable OCR text, hashes and provenance                   |
| `case_evidence`            | Current extraction selected for each document/role; changes remain in events      |
| `case_links`               | Many-to-many business relationships, including correction relationships           |
| `consumed_facts`           | Current dependency index with producer output revision and consumer attempt       |
| `effects`                  | Immutable native intent/identity and current recovery/verification projection     |
| `definitions`              | Pinned topology manifest for each workflow/version                                |

Historical cross-case dependencies are in `fact_consumed` events; the mutable
dependency index describes the latest attempt. A completed node's old output
remains readable in history even after its current conclusion becomes stale.

The full OCR text is in SQLite. Raw document bytes remain in the tenant's durable
document store: put their content-addressed locator, extraction engine/version
and any page/row mapping in `provenance`. This package does not copy or fetch raw
files. Preserve those files independently and verify their source hash on retrieval.

## Minimal integration

```js
import {
  Registry,
  defineWorkflow,
  runWorkflow,
} from "./packages/workflow-runtime/index.mjs";

const registry = new Registry({
  path: `${tenantWorkspace}/workflows/registry.sqlite`,
  tenantId, // opaque tenant ID
  ledgerId, // durable Odoo database incarnation, not hostname
  companyId,
});

const workflow = defineWorkflow({
  name: "provider-settlement",
  version: "1",
  nodes: [
    {
      id: "identify-provider",
      branch: "settlement.provider",
      buildContext: async (ctx) => ({
        transaction: ctx.case.data,
        evidence: ctx.evidence,
        journals: await ctx.read(
          {
            source: "odoo",
            model: "account.journal",
            method: "search_read",
            companyId,
          },
          () => readCompanyJournals(companyId),
        ),
      }),
      run: async (ctx, context) => {
        const answer = await ctx.ask(buildExistingQuestion(context), {
          node: "identify-provider",
        });
        if (!answer.provider)
          ctx.block("missing_provider_documentation", {
            requested: "Provider statement",
          });
        return { provider: answer.provider };
      },
    },
  ],
});

registry.createCase({
  caseId,
  workflow: workflow.name,
  version: workflow.version,
  data: sourceFacts,
});
// Import/attach evidence before the run; examples below.
const result = await runWorkflow(registry, workflow, {
  caseId,
  actor: "tenant-agent",
  expectedRevision: registry.case(caseId).revision,
  services: { ask: (packet, options) => jev.ask(packet, options) },
});
registry.close();
```

`run` must return finite plain JSON, including explicit `null` for no output.
Do not return `undefined`, dates, class instances or opaque SDK response objects.
Map the adapter response to its durable JSON representation first. All asynchronous
work must be awaited; detached promises must not outlive the branch attempt.

Each node automatically records start, built context, completion/failure and
output. `ctx.read` records fresh queries including empty results. `ctx.ask` records
the exact packet/options and answer, with a call ID for concurrent questions. Do
not put credentials or SDK clients in those payloads. `services` is not serialized.

Branch controls:

- `ctx.block(reason, details)` → `blocked`: a named missing fact/configuration.
- `ctx.review(reason, details)` → `needs_review`: ambiguity, conflicting evidence or unsafe native state.
- `ctx.skip(reason, details)` → `skipped`: explicitly inapplicable branch; its downstream input is `null`.
- Unhandled exceptions → `failed`, with an audited error. Independent branches continue.

Dependencies (`requires: ['other-node']`) are topologically ordered. Completed or
skipped prerequisites allow execution; other statuses block dependent nodes.
Joins must explicitly handle a skipped prerequisite's `null` value. A node that
already owns an effect plan cannot silently become skipped: it stops for review.
Changed economic treatment requires a separately authorized correction path.

## Evidence and queries

```js
const extraction = registry.addExtraction({
  documentId: stableDocumentId,
  sourceHash: rawDocumentSha256,
  text: ocrText,
  provenance: {
    sourceUri: durableDocumentUri,
    engine: "ocr-engine",
    version: "pinned-version",
  },
});
registry.attachEvidence(caseId, {
  extractionId: extraction.extractionId,
  role: "provider_statement",
  expectedRevision: registry.case(caseId).revision,
});

const selected = registry.query({
  branch: "settlement.provider",
  status: "blocked",
  reason: "missing_provider_documentation",
});
const audit = registry.inspect(caseId);
const originalOcr = registry.extraction(extraction.extractionId);
```

Evidence changes conservatively invalidate **all completed/skipped nodes in the
case and their dependent consumers**. There is no unproven field-level dependency
inference. Replay the earliest stale node (or run the full workflow); selecting a
later branch with stale prerequisites stops at `dependency_unavailable`.
`reviseCase(caseId, {data, reason, expectedRevision})` changes source facts with the
same invalidation policy and retains the previous data in history.

For a related-case input use `ctx.consume(producerCaseId, producerNodeId)`. It
records the exact consumed output revision. Changed producer outputs invalidate
transitive consumers across cases without executing them or deleting their effects.
Identical outputs retain their revision. `linkCases` alone expresses a business
relationship, not a consumed-fact dependency.

## Explicit replay

```js
const selected = registry.query({
  branch: "deposit.cash_posting",
  status: "needs_review",
});
for (const row of selected) {
  await runWorkflow(registry, depositWorkflow, {
    caseId: row.id,
    from: row.node_id,
    expectedRevision: row.revision,
    actor: "operator:alice",
    services,
  });
}
```

Replay executes the selected node and its **declared same-case descendants**.
Unaffected prior outputs are retained; context/read/ask calls in selected nodes
run again. Historical prompts and answers are never overwritten. There is no
background scheduling of stale cases, no subscription to Odoo changes and no
automatic expansion into related cases. Query and replay those explicitly.

Deduplicate a selection by case and choose its earliest required boundary. If
multiple selected rows refer to one case, the first replay changes its revision;
the next old selection correctly fails with `ConflictError`. Requery, do not
blindly bypass that check. Concurrent execution fails with `BusyError`.

If a prerequisite's Odoo facts changed, select that earlier prerequisite too.
Saved outputs are evidence of a past conclusion, not proof of current ledger state.
Every native adapter must also check fresh Odoo preconditions immediately before
writing; the registry lock cannot lock out human Odoo users.

## Native-effect contract: the deliberate explicit boundary

```js
const posted = await ctx.effect("deposit.cash", {
  plan: immutablePostingInputs,
  recover: (operation) => nativeAdapter.recover(operation),
  dispatch: (operation) => nativeAdapter.post(operation),
  verify: (operation) => nativeAdapter.verify(operation),
});
```

The runtime provides `{id, key, plan, identity}` to the adapter. Use the durable
operation `id` as a native marker where Odoo supports it. `identity` pins tenant,
ledger incarnation and company. Dispatch returns:

```js
{
  value: {moveId: 123},
  records: [{ledgerId, companyId, model: 'account.move', id: 123}],
}
```

List **all** relevant native records for an operation; one operation may create
several records. Configuration writes need effect tracking too. Verification
returns `{ok: true, ...evidence}` only after checking the intended native outcome
and invariants, including exact reconciliation counterparts when relevant.

Recovery returns one of:

- `{status: 'applied', value, records}`: established operation found; verify before reuse.
- `{status: 'absent', safeToDispatch: true, ...evidence}`: established absence with a safe native retry contract.
- `{status: 'unknown', ...evidence}`: cannot determine outcome; stop for review.

A first, never-dispatched plan may dispatch after `absent` without
`safeToDispatch`. Once a dispatch may have occurred, that explicit guarantee is
required. An empty search alone is **not** a safe retry guarantee: a remote request
might still be committing. Without durable native uniqueness/idempotency or
conclusive reconciliation, report `unknown`.

```mermaid
flowchart LR
    Planned[planned] --> Recovery{recover}
    Recovery -->|established absence| Dispatch[dispatch_started]
    Dispatch -->|response lost| Unknown[outcome_unknown]
    Unknown --> Recovery
    Dispatch --> Applied[confirmed_applied]
    Recovery -->|found| Applied
    Applied --> Verify{verify native outcome}
    Verify -->|matches| Verified[verified]
    Verify -->|drift| Review[needs_review]
```

Every dispatch intent is committed locally **before** the remote call. There is
no distributed transaction with Odoo and no claim of universal exactly-once
delivery. A disappeared, cancelled or identity-changed previously confirmed effect
is reviewable and never automatically recreated. A changed plan under the same
operation key is also reviewable, even when not yet dispatched: choose an explicit
revision/correction procedure instead of changing history in place.

For multi-write native methods, break operations into recoverable sub-effects
(create draft → fill lines → post), or implement a recovery routine that can
conclusively finish the partial operation. Finding a draft does not establish a
posted result. Additional legitimate partial returns need distinct economic return
case/component IDs. Corrections can be separate cases linked with `corrects`;
this package does not automatically reverse, supersede or authorize postings.

## Jev migration checklist

1. Import this independent package into the Jev worktree; no experimental Jev
   files were copied into this branch or changed under the active agent.
2. Start with `examples/cash-deposit.mjs`: eligibility, cash posting, bank posting,
   exact-pair reconciliation. Supply a real native adapter only after its recovery
   and fresh-precondition contracts have been proven in the dedicated test ledger.
3. Split each existing switch branch into a named node with stable component IDs.
   Keep existing prompt-building code inside `buildContext`/`run`; pass `ctx.ask`
   instead of the raw judge function. Wrap Odoo reads with `ctx.read`.
4. Replace source-hash/array-index native keys with stable economic operation
   identities. Wrap native writes with `ctx.effect`. Do not wrap an entire opaque
   executor and claim branch-level restart: only declared boundaries are replayable.
5. Remove the local JSON decision cache for migrated paths. Historical decisions
   remain in audit; a new attempt can judge new facts. An old native plan remains
   immutable even if the new judge would choose a different treatment.
6. Register each case before execution, even if it completes immediately. Preserve
   existing inbound message idempotency and use one canonical registry per tenant.
7. Keep legacy paths on the old executor until independently migrated. Do not run
   both executors for the same case. Backfill existing postings only through a
   reviewed evidence-to-native mapping; never assume absent history means unposted.
8. Pin workflow versions to immutable code artifacts. Topology is checked, but
   JavaScript function bodies cannot be versioned reliably by this registry. Old
   cases cannot silently switch version; explicit version migration is future work.

## CLI

A **trusted local module** exports `registryOptions`, `workflow`, and `services`.
The latter two are required only for replay. It is executable application code,
never a module supplied in an email or attachment.

```sh
node --experimental-sqlite packages/workflow-runtime/cli.mjs ./tenant-workflow.mjs list '{"branch":"deposit.configuration","status":"blocked"}'
node --experimental-sqlite packages/workflow-runtime/cli.mjs ./tenant-workflow.mjs inspect deposit-42
node --experimental-sqlite packages/workflow-runtime/cli.mjs ./tenant-workflow.mjs extraction EXTRACTION_UUID
node --experimental-sqlite packages/workflow-runtime/cli.mjs ./tenant-workflow.mjs replay deposit-42 eligibility 8 operator:alice
```

Queries are parameterized, limited to 1–1000 rows (default 100), support `offset`,
and return the case revision needed for replay. Collect a selection before executing
it; paging a changing result set is not a snapshot. This is a local CLI/library, not an authenticated
HTTP administration endpoint. Query results contain sensitive tenant evidence.

## Durability and boundaries

- SQLite WAL + FULL synchronous transactions; immutable-event/extraction triggers.
  Projections and audit updates at transition boundaries commit atomically.
- A second SQLite file (`registry.sqlite.lock`) holds an OS-backed write lock for
  the entire execution. Audit writes use the primary database. Process exit releases
  the lock automatically; a timeout never steals it from a running process.
- Use local durable storage and one canonical registry per tenant. This is **not**
  a distributed lock across separate tenant registries, hosts or network filesystems.
  The orchestrator must retain its tenant job exclusivity across legacy/new paths.
- A dead process leaves a visible `running` execution until the next explicit run
  marks it interrupted and reconciles its native effects. There is no background
  liveness poller. A process interrupted during a read/decision runs that step anew.
- Files are owner-only. The database is not encrypted or tamper-proof against an
  administrator. Restrict workspace access; back up using SQLite's online backup
  mechanism or a quiesced database/WAL-consistent snapshot, not a live main-file copy.
- Restoring only the registry to an older backup can lose native operation IDs.
  Stop execution and reconcile against Odoo before resuming. Changing ledger
  incarnation intentionally fails identity checks. Disaster recovery is not automatic.
- Context and OCR retention consume disk and can contain personal information.
  No pruning, archival, UI, HTTP API, external-effect approvals, schema upgrade
  engine or general workflow-version migration is supplied here.
- Tests prove the protocol against a controlled fake ledger, including process
  death and lost responses. They do not certify Odoo recovery predicates or live
  accounting behavior. No production migration or live Odoo call is made by this package.

## Legacy case/node compatibility (not the production scheduler)

`await registry.withJob(async () => { await Promise.all(caseRuns); }, {concurrency: 32})`
keeps the tenant's process-safe lock for the entire job while admitting at most 32
independent `runWorkflow` executions. Pass each case's `expectedRevision` as usual.
Same-case execution and producer replay while an active consumer depends on it
are rejected. Consumers cannot read a producer that is still running. Schedule
child cases from the coordinator, not inside a running node; nested case execution
is rejected to avoid semaphore deadlock. On coordinator failure, admitted work
drains before the tenant lock is released. Outside a job, the existing exclusive
single-execution API remains supported. One canonical registry path per tenant is
required; different registry files cannot enforce mutual exclusion.

`resolveBankIdentities` resolves a complete extraction batch before native writes.
It assigns opaque movement IDs and stable operation markers, retaining extraction
hashes and row occurrence indices separately. It accepts exact source strings,
not independently calculated amounts. A bank transaction ID, when explicitly
available, is scoped to the ledger/account. Otherwise only a unique unchanged
movement in the same logical document is reused. Indistinguishable duplicate
rows, cross-document lookalikes, changed facts and unmatched corrected rows are
held for review. Corrected physical files need an explicitly retained logical
`documentId`; source hashes alone cannot establish that relationship. This API
does not perform fuzzy matching or automatically correct posted accounting.

The historical Jev year driver uses this registry for bank-row cases, with one fixed
`bank.import-reconcile` node. Its row import marker survives OCR reordering.
Standalone legacy probes without a supplied registry retain their original mode.
The driver accepts `registryPath` to reopen the same tenant/ledger registry; its
default is `workflow.sqlite` in the run directory. Node 22.12 needs
`--experimental-sqlite` (the Python year launcher supplies it).

**Historical legacy-driver limitation:** split legacy executor mutations into durable
native effects, particularly posting and source-evidence attachment. The coarse
bank-row wrapper records attempts and outcome but does not make every internal
RPC crash-recoverable. Do not claim recovery between posting and attachment, or
silently rerun an uncertain native operation. Add a real disposable-Odoo kill /
restart test before claiming this gap is closed.
