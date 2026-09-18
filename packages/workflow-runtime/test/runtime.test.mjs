import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { spawnSync } from "node:child_process";
import {
  Registry,
  defineWorkflow,
  runWorkflow,
  BusyError,
  ConflictError,
} from "../index.mjs";
import { workflow } from "../examples/cash-deposit.mjs";
import { FakeLedger } from "./fake-ledger.mjs";

function fixture(t) {
  const directory = mkdtempSync(join(tmpdir(), "workflow-registry-"));
  const options = {
    path: directory + "/registry.sqlite",
    tenantId: "tenant-opaque",
    ledgerId: "ledger-incarnation",
    companyId: 1,
  };
  let registry = new Registry(options),
    ledger = new FakeLedger(directory + "/ledger.sqlite");
  const f = {
    directory,
    options,
    get r() {
      return registry;
    },
    get ledger() {
      return ledger;
    },
    reopen() {
      registry.close();
      ledger.close();
      registry = new Registry(options);
      ledger = new FakeLedger(directory + "/ledger.sqlite");
    },
    register(w = workflow, caseId = "deposit") {
      registry.createCase({
        caseId,
        workflow: w.name,
        version: w.version,
        data: {
          depositReference: "deposit-42",
          amount: "100.00",
          currency: "EUR",
        },
      });
    },
    evidence(text = "Bank document", documentId = "bank-document") {
      const e = registry.addExtraction({
        documentId,
        sourceHash: "a".repeat(64),
        text,
        provenance: {
          engine: "test-ocr",
          version: "1",
          sourceUri: "workspace://documents/bank.pdf",
        },
      });
      registry.attachEvidence("deposit", {
        ...e,
        role: "bank_document",
        expectedRevision: registry.case("deposit").revision,
      });
      return e;
    },
    run(w = workflow, overrides = {}) {
      return runWorkflow(registry, w, {
        caseId: "deposit",
        actor: "test",
        expectedRevision: registry.case("deposit").revision,
        services: { ledger },
        ...overrides,
      });
    },
  };
  t.after(() => {
    registry.close();
    ledger.close();
    rmSync(directory, { recursive: true, force: true });
  });
  return f;
}
const node = (r, id) => r.nodes.find((n) => n.id === id);

test("missing configuration is queryable; fresh context survives restart and explicit replay", async (t) => {
  const f = fixture(t);
  f.register();
  f.evidence();
  let result = await f.run();
  assert.equal(node(result, "eligibility").reason, "missing_transfer_account");
  assert.equal(
    f.r.query({
      branch: "deposit.configuration",
      status: "blocked",
      reason: "missing_transfer_account",
    }).length,
    1,
  );
  assert.equal(f.ledger.count(), 0);
  const firstContext = result.history.find((e) => e.type === "context_built")
    .payload.context;
  assert.equal(firstContext.configuration.transferAccount, null);
  f.ledger.configure("transfer-account");
  f.reopen();
  result = await f.run(workflow, { from: "eligibility" });
  assert.ok(result.nodes.every((n) => n.status === "completed"));
  assert.equal(f.ledger.count(), 3);
  assert.equal(result.executions.length, 2);
  assert.equal(
    result.history.filter((e) => e.type === "context_built").at(-4).payload
      .context.configuration.transferAccount,
    "transfer-account",
  );
  await f.run(workflow, { from: "cash-leg" });
  assert.equal(f.ledger.count(), 3);
  assert.equal(f.r.inspect("deposit").effects.length, 3);
});

test("new immutable OCR evidence can unblock replay without losing old extraction", async (t) => {
  const f = fixture(t);
  f.register();
  f.ledger.configure("transfer");
  let result = await f.run();
  assert.equal(node(result, "eligibility").reason, "missing_bank_document");
  const first = f.evidence("original OCR");
  f.reopen();
  result = await f.run(workflow, { from: "eligibility" });
  assert.ok(result.nodes.every((n) => n.status === "completed"));
  const corrected = f.evidence("corrected OCR; rows reordered");
  assert.notEqual(first.extractionId, corrected.extractionId);
  assert.equal(f.r.extraction(first.extractionId).text, "original OCR");
  assert.equal(
    f.r.evidence("deposit")[0].text,
    "corrected OCR; rows reordered",
  );
  assert.ok(f.r.nodes("deposit").every((n) => n.status === "stale"));
  result = await f.run(workflow, { from: "eligibility" });
  assert.ok(result.nodes.every((n) => n.status === "completed"));
  assert.equal(f.ledger.count(), 3);
  assert.throws(() =>
    f.r.run(
      "UPDATE extractions SET text=? WHERE id=?",
      "mutated",
      first.extractionId,
    ),
  );
  assert.throws(() => f.r.run("DELETE FROM events WHERE case_id=?", "deposit"));
});

for (const crash of ["deposit.cash", "deposit.bank", "deposit.reconcile"])
  test(`separate process crash after ${crash} native commit recovers without duplicate effects`, async (t) => {
    const f = fixture(t);
    f.register();
    f.evidence();
    f.ledger.configure("transfer");
    const child = spawnSync(
      process.execPath,
      [
        "--experimental-sqlite",
        new URL("./worker.mjs", import.meta.url).pathname,
        f.directory,
        crash,
      ],
      { encoding: "utf8" },
    );
    assert.equal(child.status, 73, child.stderr);
    const before = f.r.inspect("deposit");
    assert.equal(before.executions[0].status, "running");
    assert.ok(before.effects.some((e) => e.status === "dispatch_started"));
    // A new process must acquire the abandoned lock and reconcile native effects.
    const resumed = spawnSync(
      process.execPath,
      [
        "--experimental-sqlite",
        new URL("./worker.mjs", import.meta.url).pathname,
        f.directory,
      ],
      { encoding: "utf8" },
    );
    assert.equal(resumed.status, 0, resumed.stderr);
    const result = f.r.inspect("deposit");
    assert.ok(result.nodes.every((n) => n.status === "completed"));
    assert.equal(result.executions[0].status, "interrupted");
    assert.equal(f.ledger.count(), 3);
    assert.ok(result.history.some((e) => e.type === "effect_reused"));
  });

test("lost native response is reviewable and recovered on next attempt", async (t) => {
  const f = fixture(t);
  f.register();
  f.evidence();
  f.ledger.configure("transfer");
  f.ledger.lostResponse = "deposit.cash";
  let result = await f.run();
  assert.equal(node(result, "cash-leg").status, "needs_review");
  assert.equal(result.effects[0].status, "outcome_unknown");
  f.reopen();
  result = await f.run(workflow, { from: "cash-leg" });
  assert.ok(result.nodes.every((n) => n.status === "completed"));
  assert.equal(f.ledger.count(), 3);
});

test("tenant lock rejects overlap, then stale selection revision rejects an old replay", async (t) => {
  const f = fixture(t);
  let unblock, started;
  const ready = new Promise((resolve) => (started = resolve)),
    wait = new Promise((resolve) => (unblock = resolve));
  const w = defineWorkflow({
    name: "waiting",
    version: "1",
    nodes: [
      {
        id: "wait",
        branch: "wait",
        run: async () => {
          started();
          await wait;
          return { done: true };
        },
      },
    ],
  });
  f.register(w);
  const revision = f.r.case("deposit").revision;
  const running = f.run(w);
  await ready;
  const other = new Registry(f.options);
  try {
    await assert.rejects(
      runWorkflow(other, w, {
        caseId: "deposit",
        actor: "overlap",
        expectedRevision: revision,
      }),
      BusyError,
    );
    assert.throws(
      () => other.createCase({ workflow: "waiting", version: "1" }),
      BusyError,
    );
    const child = spawnSync(
      process.execPath,
      [
        "--experimental-sqlite",
        new URL("./worker.mjs", import.meta.url).pathname,
        f.directory,
      ],
      { encoding: "utf8" },
    );
    assert.notEqual(child.status, 0);
    assert.match(child.stderr, /BusyError/);
    unblock();
    await running;
    await assert.rejects(
      runWorkflow(other, w, {
        caseId: "deposit",
        actor: "old-selection",
        expectedRevision: revision,
      }),
      ConflictError,
    );
  } finally {
    unblock();
    other.close();
  }
});

test("cancelled native operation is never recreated", async (t) => {
  const f = fixture(t);
  f.register();
  f.evidence();
  f.ledger.configure("transfer");
  await f.run();
  f.ledger.db.prepare("UPDATE native SET active=0 WHERE id=1").run();
  const result = await f.run(workflow, { from: "cash-leg" });
  assert.equal(node(result, "cash-leg").reason, "native_effect_missing");
  assert.equal(f.ledger.count(), 3);
  assert.notEqual(node(result, "reconcile").status, "completed");
});

test("changed posting plan requires correction and preserves original intent", async (t) => {
  const f = fixture(t);
  f.register();
  f.evidence();
  f.ledger.configure("transfer");
  await f.run();
  f.ledger.configure("different-transfer");
  const result = await f.run(workflow, { from: "eligibility" });
  assert.equal(node(result, "cash-leg").reason, "effect_plan_changed");
  assert.equal(f.ledger.count(), 3);
  assert.equal(
    result.effects.find((e) => e.logical_key === "deposit.cash").plan
      .transferAccount,
    "transfer",
  );
});

test("decision packets and answers are immutable history; each replay asks anew", async (t) => {
  const f = fixture(t);
  let calls = 0;
  const packet = {
    question: "Does source evidence establish this classification?",
    context: { ocr: "literal source" },
  };
  const w = defineWorkflow({
    name: "judge",
    version: "1",
    nodes: [
      {
        id: "judge",
        branch: "classification",
        run: (ctx) => ctx.ask(packet, { node: "judge" }),
      },
    ],
  });
  f.register(w);
  const services = {
    ask: async () => ({
      answers: [{ answer: ++calls === 1 ? "unknown" : "yes" }],
    }),
  };
  await f.run(w, { services });
  const result = await f.run(w, { from: "judge", services });
  assert.equal(calls, 2);
  assert.deepEqual(
    result.history.find((e) => e.type === "decision_requested").payload.packet,
    packet,
  );
  assert.deepEqual(
    result.history
      .filter((e) => e.type === "decision_received")
      .map((e) => e.payload.answer.answers[0].answer),
    ["unknown", "yes"],
  );
});

test("changed producer output invalidates cross-case dependent conclusions, not effects", async (t) => {
  const f = fixture(t);
  let fact = "one";
  const producer = defineWorkflow({
    name: "producer",
    version: "1",
    nodes: [{ id: "fact", branch: "fact", run: async () => ({ fact }) }],
  });
  const consumer = defineWorkflow({
    name: "consumer",
    version: "1",
    nodes: [
      {
        id: "use",
        branch: "use",
        run: async (ctx) => ctx.consume("deposit", "fact"),
      },
    ],
  });
  f.register(producer);
  f.register(consumer, "settlement");
  await f.run(producer);
  await f.run(consumer, {
    caseId: "settlement",
    expectedRevision: f.r.case("settlement").revision,
  });
  const before = f.r.nodes("deposit")[0].revision;
  await f.run(producer);
  assert.equal(f.r.nodes("deposit")[0].revision, before);
  assert.equal(f.r.nodes("settlement")[0].status, "completed");
  fact = "two";
  await f.run(producer);
  assert.equal(f.r.nodes("settlement")[0].status, "stale");
  const result = await f.run(consumer, {
    caseId: "settlement",
    from: "use",
    expectedRevision: f.r.case("settlement").revision,
  });
  assert.equal(result.nodes[0].output.fact, "two");
});

test("tenant and pinned version mismatches fail closed; graph validates", async (t) => {
  const f = fixture(t);
  f.register();
  assert.throws(
    () => new Registry({ ...f.options, tenantId: "other" }),
    ConflictError,
  );
  assert.throws(
    () => new Registry({ ...f.options, ledgerId: "restored-different-db" }),
    ConflictError,
  );
  const changed = defineWorkflow({ ...workflow, version: "2" });
  await assert.rejects(f.run(changed), ConflictError);
  assert.throws(() =>
    defineWorkflow({
      name: "cycle",
      version: "1",
      nodes: [{ id: "x", branch: "x", requires: ["x"], run: async () => null }],
    }),
  );
});

test("unproven absence after uncertain dispatch must not retry a write", async (t) => {
  const f = fixture(t);
  let attempts = 0;
  const w = defineWorkflow({
    name: "uncertain",
    version: "1",
    nodes: [
      {
        id: "write",
        branch: "write",
        run: (ctx) =>
          ctx.effect("stable-operation", {
            plan: { operation: "test" },
            recover: async () => ({ status: "absent" }),
            dispatch: async () => {
              attempts++;
              throw Error("timeout");
            },
            verify: async () => ({ ok: true }),
          }),
      },
    ],
  });
  f.register(w);
  await f.run(w);
  const result = await f.run(w, { from: "write" });
  assert.equal(attempts, 1);
  assert.equal(result.nodes[0].reason, "effect_outcome_unknown");
});

test("independent branches continue, skipped inputs are explicit, replay stays in descendant closure", async (t) => {
  const f = fixture(t);
  let available = false,
    independentRuns = 0;
  const w = defineWorkflow({
    name: "branches",
    version: "1",
    nodes: [
      {
        id: "missing",
        branch: "route",
        run: async (ctx) => {
          if (!available) ctx.block("missing_evidence");
          return { ready: true };
        },
      },
      {
        id: "dependent",
        branch: "dependent",
        requires: ["missing"],
        run: async () => ({ done: true }),
      },
      {
        id: "not-applicable",
        branch: "route",
        run: async (ctx) => ctx.skip("not_applicable"),
      },
      {
        id: "independent",
        branch: "join",
        requires: ["not-applicable"],
        run: async (ctx) => {
          independentRuns++;
          assert.equal(ctx.inputs["not-applicable"], null);
          return { done: true };
        },
      },
    ],
  });
  f.register(w);
  let result = await f.run(w);
  assert.equal(node(result, "missing").status, "blocked");
  assert.equal(node(result, "dependent").status, "blocked");
  assert.equal(node(result, "not-applicable").status, "skipped");
  assert.equal(node(result, "independent").status, "completed");
  available = true;
  result = await f.run(w, { from: "missing" });
  assert.equal(independentRuns, 1);
  assert.equal(result.executions.at(-1).status, "completed");
  assert.equal(f.r.query({ branch: "route", limit: 1 }).length, 1);
  assert.notEqual(
    f.r.query({ branch: "route", limit: 1 })[0].node_id,
    f.r.query({ branch: "route", limit: 1, offset: 1 })[0].node_id,
  );
});

test("source fact corrections are versioned and a later replay cannot bypass stale prerequisites", async (t) => {
  const f = fixture(t);
  f.register();
  f.evidence();
  f.ledger.configure("transfer");
  await f.run();
  f.r.reviseCase("deposit", {
    data: {
      depositReference: "corrected-reference",
      amount: "100.00",
      currency: "EUR",
    },
    reason: "Source correction",
    expectedRevision: f.r.case("deposit").revision,
  });
  const result = await f.run(workflow, { from: "bank-leg" });
  assert.equal(node(result, "bank-leg").reason, "dependency_unavailable");
  assert.equal(f.ledger.count(), 3);
  const revised = result.history.find((e) => e.type === "case_revised");
  assert.equal(revised.payload.previous.depositReference, "deposit-42");
});

test("topology changes cannot silently reuse the same version", async (t) => {
  const f = fixture(t);
  f.register();
  await f.run();
  const changed = defineWorkflow({
    ...workflow,
    nodes: workflow.nodes.slice(0, 1),
  });
  await assert.rejects(f.run(changed), /topology changed/);
  assert.equal(f.r.inspect("deposit").executions.length, 1);
});

test("multi-record effects keep every native identity and reject drift", async (t) => {
  const f = fixture(t);
  let stored = null,
    valid = true,
    dispatches = 0;
  const w = defineWorkflow({
    name: "multi",
    version: "1",
    nodes: [
      {
        id: "post",
        branch: "post",
        run: (ctx) =>
          ctx.effect("multi-write", {
            plan: { kind: "multi" },
            recover: async () =>
              stored ? { status: "applied", ...stored } : { status: "absent" },
            dispatch: async (op) => {
              dispatches++;
              stored = {
                value: { moveId: 1, lineIds: [2, 3] },
                records: [
                  { ...op.identity, model: "account.move", id: 1 },
                  { ...op.identity, model: "account.move.line", id: 2 },
                  { ...op.identity, model: "account.move.line", id: 3 },
                ],
              };
              return stored;
            },
            verify: async () => ({ ok: valid, checked: "exact counterparts" }),
          }),
      },
    ],
  });
  f.register(w);
  let result = await f.run(w);
  assert.equal(result.effects[0].records.length, 3);
  valid = false;
  result = await f.run(w, { from: "post" });
  assert.equal(result.nodes[0].reason, "native_effect_drift");
  assert.equal(dispatches, 1);
  valid = true;
  stored = {
    ...stored,
    records: stored.records.map((r) => ({ ...r, id: r.id + 10 })),
  };
  result = await f.run(w, { from: "post" });
  assert.equal(result.nodes[0].reason, "native_effect_identity_changed");
  assert.equal(dispatches, 1);
});

test("cross-tenant native record responses are uncertain, never accepted", async (t) => {
  const f = fixture(t);
  const w = defineWorkflow({
    name: "bad-adapter",
    version: "1",
    nodes: [
      {
        id: "post",
        branch: "post",
        run: (ctx) =>
          ctx.effect("wrong-ledger", {
            plan: { kind: "test" },
            recover: async () => ({ status: "absent" }),
            dispatch: async () => ({
              value: { id: 1 },
              records: [
                {
                  ledgerId: "another-ledger",
                  companyId: 1,
                  model: "account.move",
                  id: 1,
                },
              ],
            }),
            verify: async () => ({ ok: true }),
          }),
      },
    ],
  });
  f.register(w);
  const result = await f.run(w);
  assert.equal(result.nodes[0].reason, "effect_outcome_unknown");
  assert.equal(result.effects[0].status, "outcome_unknown");
});

test("a previously posted branch cannot quietly become inapplicable", async (t) => {
  const f = fixture(t);
  let skip = false;
  const w = defineWorkflow({
    name: "skip-posted",
    version: "1",
    nodes: [
      {
        id: "post",
        branch: "post",
        run: async (ctx) => {
          if (skip) ctx.skip("new_classification");
          return ctx.effect("posting", {
            plan: { kind: "test" },
            recover: (op) => f.ledger.recover(op),
            dispatch: (op) => f.ledger.post(op),
            verify: (op) => f.ledger.verify(op),
          });
        },
      },
    ],
  });
  f.register(w);
  await f.run(w);
  skip = true;
  const result = await f.run(w, { from: "post" });
  assert.equal(result.nodes[0].reason, "cannot_skip_native_effect");
  assert.equal(result.nodes[0].status, "needs_review");
  assert.equal(f.ledger.count(), 1);
});

test("CLI can inspect/query a reopened registry without executing it", async (t) => {
  const f = fixture(t);
  f.register();
  await f.run();
  // The static fixture gets only a temporary test directory, never credentials.
  const cli = new URL("../cli.mjs", import.meta.url).pathname;
  const config = new URL("./cli-config.mjs", import.meta.url).pathname;
  const result = spawnSync(
    process.execPath,
    ["--experimental-sqlite", cli, config, "list", '{"status":"blocked"}'],
    {
      encoding: "utf8",
      env: { ...process.env, WORKFLOW_TEST_DIRECTORY: f.directory },
    },
  );
  assert.equal(result.status, 0, result.stderr);
  assert.equal(JSON.parse(result.stdout).length, 4);
  const bad = spawnSync(
    process.execPath,
    [
      "--experimental-sqlite",
      cli,
      config,
      "replay",
      "deposit",
      "eligibility",
      "bad",
      "tester",
    ],
    {
      encoding: "utf8",
      env: { ...process.env, WORKFLOW_TEST_DIRECTORY: f.directory },
    },
  );
  assert.equal(bad.status, 1);
  assert.match(bad.stderr, /Replay requires/);
});
