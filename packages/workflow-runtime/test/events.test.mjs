import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, rmSync } from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { Registry } from "../registry.mjs";
import {
  Parked,
  defineEventCatalog,
  upsertEvent,
  getEvent,
  runEventLoop,
  enqueueAtFixedPoint,
  listEvents,
  eventAttempts,
  inspectTree,
  replayEvent,
  replayTree,
} from "../events.mjs";

function fixture(t) {
  const dir = mkdtempSync(join(tmpdir(), "events-test-"));
  const registry = new Registry({ path: join(dir, "registry.sqlite"), tenantId: "tenant", ledgerId: "ledger", companyId: 1 });
  t.after(() => { registry.close(); rmSync(dir, { recursive: true, force: true }); });
  return registry;
}

const loop = (registry, catalog, extra = {}) =>
  runEventLoop(registry, catalog, { actor: "test", ...extra });

test("a handler chain finalizes root and successor with attempts and tree correlation", async (t) => {
  const registry = fixture(t);
  const catalog = defineEventCatalog({
    "one.received": { version: "3", handler: (ctx) => {
      ctx.emit("two.received", { value: ctx.event.content.value + 1 });
      return ctx.finalize();
    } },
    "two.received": { handler: (ctx) => ctx.finalize() },
  });
  await upsertEvent(registry, { id: "root", kind: "one.received", content: { value: 1 } }, { actor: "intake" });
  const summary = await loop(registry, catalog);
  assert.deepEqual(summary, { dispatched: 2, finalized: 2, replayable: 0, failed: 0, stopped: null, complete: true });
  const root = getEvent(registry, "root");
  assert.equal(root.bucket, "finalized");
  assert.equal(root.result, null);
  const [child] = listEvents(registry, { kind: "two.received" });
  assert.equal(child.bucket, "finalized");
  assert.equal(child.parentId, "root");
  assert.equal(child.rootId, "root");
  const attempts = eventAttempts(registry, "root");
  assert.equal(attempts.length, 1);
  assert.equal(attempts[0].outcome, "finalized");
  assert.equal(attempts[0].handlerVersion, "3");
  assert.deepEqual(attempts[0].emitted, [child.id]);
});

test("an explicitly terminal kind is accepted without a handler and stays in the audit trail", async (t) => {
  const registry = fixture(t);
  const catalog = defineEventCatalog({
    "mail.received": { handler: (ctx) => { ctx.emit("mail.spam", { why: "unsolicited" }); return ctx.finalize(); } },
    "mail.spam": { terminal: true },
  });
  await upsertEvent(registry, { id: "mail:1", kind: "mail.received", content: {} });
  await loop(registry, catalog);
  const spam = listEvents(registry, { kind: "mail.spam" })[0];
  assert.equal(spam.bucket, "finalized");
  assert.equal(spam.detail.terminal, true);
  assert.equal(eventAttempts(registry, spam.id)[0].outcome, "finalized");
  const tree = inspectTree(registry, "mail:1");
  assert.equal(tree.children[0].event.kind, "mail.spam");
});

test("an unknown kind is triaged to failed and never silently finalized", async (t) => {
  const registry = fixture(t);
  const catalog = defineEventCatalog({});
  await upsertEvent(registry, { id: "mystery", kind: "bogus.kind", content: {} });
  const summary = await loop(registry, catalog);
  assert.equal(summary.failed, 1);
  const event = getEvent(registry, "mystery");
  assert.equal(event.bucket, "failed");
  assert.equal(event.reason, "unknown_event_kind");
  assert.equal(eventAttempts(registry, "mystery")[0].outcome, "failed");
});

test("a handler exception fails with the recorded reason and message", async (t) => {
  const registry = fixture(t);
  const catalog = defineEventCatalog({ "explode.now": { handler: (ctx) => { throw Error("provider down"); } } });
  await upsertEvent(registry, { id: "x", kind: "explode.now", content: {} });
  await loop(registry, catalog);
  const event = getEvent(registry, "x");
  assert.equal(event.bucket, "failed");
  assert.equal(event.reason, "execution_error");
  assert.equal(event.detail.message, "provider down");
});

test("a parked event wakes on a subscribed kind, re-parks quietly, and never spins", async (t) => {
  const registry = fixture(t);
  let payments = 0, runs = 0;
  const catalog = defineEventCatalog({
    "invoice.reconciliation": { handler: (ctx) => {
      runs++;
      if (!payments) ctx.park("no_matching_payment");
      return ctx.finalize();
    } },
    "bank.import": { handler: (ctx) => { payments++; ctx.emit("payments.updated", { source: ctx.event.id }, { id: `payments:${payments}` }); return ctx.finalize(); } },
    "payments.updated": { terminal: true },
    "unrelated.signal": { terminal: true },
  });
  await upsertEvent(registry, { id: "inv-rec", kind: "invoice.reconciliation", content: {}, dependencies: ["payments.updated"] });
  let summary = await loop(registry, catalog);
  assert.equal(getEvent(registry, "inv-rec").bucket, "replayable");
  assert.equal(getEvent(registry, "inv-rec").reason, "no_matching_payment");
  assert.deepEqual(getEvent(registry, "inv-rec").dependencies, ["payments.updated"]);
  // An unrelated notification must not wake it.
  await upsertEvent(registry, { id: "noise", kind: "unrelated.signal", content: {} });
  summary = await loop(registry, catalog);
  assert.equal(runs, 1);
  assert.equal(getEvent(registry, "inv-rec").bucket, "replayable");
  // A duplicate delivery of an already-recorded signal changes nothing.
  await upsertEvent(registry, { id: "noise", kind: "unrelated.signal", content: {} });
  await loop(registry, catalog);
  assert.equal(runs, 1);
  // The relevant signal wakes it exactly once; success finalizes it.
  await upsertEvent(registry, { id: "bank:1", kind: "bank.import", content: {} });
  summary = await loop(registry, catalog);
  assert.equal(runs, 2);
  assert.equal(getEvent(registry, "inv-rec").bucket, "finalized");
  assert.equal(eventAttempts(registry, "inv-rec").length, 2);
  // No further work is pending; a quiet loop does nothing.
  summary = await loop(registry, catalog);
  assert.equal(summary.dispatched, 0);
});

test("a woken event that re-parks does not emit a new wake-up or loop forever", async (t) => {
  const registry = fixture(t);
  let runs = 0;
  const catalog = defineEventCatalog({
    "wait.for_it": { handler: (ctx) => { runs++; ctx.park("still_missing"); } },
    "for_it.available": { terminal: true },
  });
  await upsertEvent(registry, { id: "w", kind: "wait.for_it", content: {}, dependencies: ["for_it.available"] });
  await loop(registry, catalog);
  await upsertEvent(registry, { id: "sig", kind: "for_it.available", content: {} });
  const summary = await loop(registry, catalog);
  assert.equal(runs, 2); // one wake, one re-park, loop settles
  assert.equal(summary.dispatched, 2);
  assert.equal(getEvent(registry, "w").bucket, "replayable");
  const summary2 = await loop(registry, catalog);
  assert.equal(summary2.dispatched, 0);
  assert.equal(runs, 2);
});

test("deterministic emission ids deduplicate descendants across duplicate deliveries", async (t) => {
  const registry = fixture(t);
  let children = 0;
  const catalog = defineEventCatalog({
    "doc.received": { handler: (ctx) => {
      ctx.emit("doc.classified", { id: ctx.event.content.doc }, { id: `classified:${ctx.event.content.doc}` });
      return ctx.finalize();
    } },
    "doc.classified": { handler: (ctx) => { children++; return ctx.finalize(); } },
  });
  const input = { id: "doc:1", kind: "doc.received", content: { doc: "d1" } };
  await upsertEvent(registry, input);
  await upsertEvent(registry, input); // duplicate intake delivery
  await loop(registry, catalog);
  assert.equal(children, 1);
  assert.equal(listEvents(registry, {}).length, 2);
  const again = await upsertEvent(registry, input);
  assert.equal(again.outcome, "deduplicated");
  await loop(registry, catalog);
  assert.equal(children, 1);
});

test("a conflicting envelope for an existing id is rejected, never overwritten", async (t) => {
  const registry = fixture(t);
  const seen = [];
  const catalog = defineEventCatalog({ "cfg.check": { handler: (ctx) => { seen.push(ctx.event.content.mode); return ctx.finalize(); } } });
  await upsertEvent(registry, { id: "cfg", kind: "cfg.check", content: { mode: "a" } });
  await loop(registry, catalog);
  assert.throws(() => upsertEvent(registry, { id: "cfg", kind: "cfg.check", content: { mode: "b" } }), /conflicting envelope/);
  assert.throws(() => upsertEvent(registry, { id: "cfg", kind: "other.kind", content: { mode: "a" } }), /conflicting envelope/);
  assert.throws(() => upsertEvent(registry, { id: "cfg", kind: "cfg.check", content: { mode: "a" }, dependencies: ["x.y"] }), /conflicting envelope/);
  assert.throws(() => upsertEvent(registry, { id: "cfg", kind: "cfg.check", timestamp: "2030-01-01T00:00:00Z", content: { mode: "a" } }), /conflicting envelope/);
  // Identical redelivery — including an explicitly matching timestamp — dedups.
  const stored = getEvent(registry, "cfg");
  const again = await upsertEvent(registry, { id: "cfg", kind: "cfg.check", timestamp: stored.timestamp, content: { mode: "a" } });
  assert.equal(again.outcome, "deduplicated");
  await loop(registry, catalog);
  assert.deepEqual(seen, ["a"]);
});

test("omitted timestamps default once, keeping duplicate delivery well-defined", async (t) => {
  const registry = fixture(t);
  await upsertEvent(registry, { id: "e", kind: "some.kind", content: {} });
  const first = getEvent(registry, "e");
  assert.ok(first.timestamp);
  const second = await upsertEvent(registry, { id: "e", kind: "some.kind", content: {} });
  assert.equal(second.outcome, "deduplicated");
  assert.equal(getEvent(registry, "e").timestamp, first.timestamp);
});

test("default successor ids encode creation ancestry and stay stable across retries", async (t) => {
  const registry = fixture(t);
  const runs = [];
  const catalog = defineEventCatalog({
    "root.task": { handler: (ctx) => {
      ctx.emit("child.a", { n: 1 });
      ctx.emit("child.a", { n: 2 });
      runs.push("root");
      return ctx.finalize();
    } },
    "child.a": { handler: (ctx) => ctx.finalize() },
  });
  await upsertEvent(registry, { id: "root", kind: "root.task", content: {} });
  await loop(registry, catalog);
  assert.deepEqual(listEvents(registry, { kind: "child.a" }).map((e) => e.id), ["root_1", "root_2"]);
  // Re-running the parent reuses the same children (envelope match), no new ids.
  replayEvent(registry, "root", { actor: "test", reason: "retry" });
  await loop(registry, catalog);
  assert.deepEqual(listEvents(registry, { kind: "child.a" }).map((e) => e.id), ["root_1", "root_2"]);
  // A child with new parameters is a NEW event with the next number.
  const catalog2 = defineEventCatalog({
    "root.task": { handler: (ctx) => {
      ctx.emit("child.a", { n: 1 });
      ctx.emit("child.a", { n: 2 });
      ctx.emit("child.a", { n: 3 });
      return ctx.finalize();
    } },
    "child.a": { handler: (ctx) => ctx.finalize() },
  });
  replayEvent(registry, "root", { actor: "test", reason: "new parameters" });
  await loop(registry, catalog2);
  assert.deepEqual(listEvents(registry, { kind: "child.a" }).map((e) => e.id), ["root_1", "root_2", "root_3"]);
  assert.equal(getEvent(registry, "root_3").parentId, "root");
  assert.equal(getEvent(registry, "root_3").rootId, "root");
});

test("replay runs the same immutable envelope against current information", async (t) => {
  const registry = fixture(t);
  let flag = false;
  const catalog = defineEventCatalog({
    "check.now": { handler: (ctx) => (flag ? ctx.finalize() : (() => { throw Error("not yet"); })()) },
  });
  await upsertEvent(registry, { id: "c", kind: "check.now", content: { q: 1 } });
  await loop(registry, catalog);
  assert.equal(getEvent(registry, "c").bucket, "failed");
  flag = true;
  replayEvent(registry, "c", { actor: "test", reason: "conditions changed" });
  await loop(registry, catalog);
  const event = getEvent(registry, "c");
  assert.equal(event.bucket, "finalized");
  assert.deepEqual(event.content, { q: 1 });
  assert.equal(eventAttempts(registry, "c").length, 2);
});

test("one email fans out multiple children, each tracked in the tree", async (t) => {
  const registry = fixture(t);
  const catalog = defineEventCatalog({
    "email.received": { handler: (ctx) => {
      for (const doc of ctx.event.content.docs) ctx.emit("document.received", { doc }, { id: `document:${doc}` });
      return ctx.finalize();
    } },
    "document.received": { handler: (ctx) => ctx.finalize() },
  });
  await upsertEvent(registry, { id: "mail:1", kind: "email.received", content: { docs: ["a", "b", "c"] } });
  await loop(registry, catalog);
  const tree = inspectTree(registry, "mail:1");
  assert.equal(tree.children.length, 3);
  assert.ok(tree.children.every((node) => node.event.bucket === "finalized"));
});

test("an interrupted attempt is marked and the event dispatches again on the next loop", async (t) => {
  const registry = fixture(t);
  let calls = 0;
  const catalog = defineEventCatalog({ "flaky.step": { handler: (ctx) => { calls++; return ctx.finalize(); } } });
  await upsertEvent(registry, { id: "f", kind: "flaky.step", content: {} });
  // Simulate a crashed process: claim + unfinished attempt, no outcome.
  registry.atomic(() => {
    registry.run("UPDATE domain_events SET claim='dead' WHERE id='f'");
    registry.run("INSERT INTO event_attempts(id,event_id,actor,outcome,started_at) VALUES ('a1','f','test',NULL,'2020-01-01T00:00:00.000Z')");
  });
  const summary = await loop(registry, catalog);
  assert.equal(calls, 1);
  assert.equal(summary.finalized, 1);
  const attempts = eventAttempts(registry, "f");
  assert.equal(attempts[0].outcome, "interrupted");
  assert.equal(attempts[1].outcome, "finalized");
});

test("replay resumes pending work without duplicating finalized external effects", async (t) => {
  const registry = fixture(t);
  const effects = [];
  const catalog = defineEventCatalog({
    "root.task": { handler: (ctx) => {
      ctx.emit("child.effect", {}, { id: "child-effect" });
      ctx.emit("child.blocked", {}, { id: "child-blocked" });
      return ctx.finalize();
    } },
    "child.effect": { handler: (ctx) => { effects.push("posted"); return ctx.finalize(); } },
    "child.blocked": { handler: (ctx) => { if (effects.length < 2) ctx.review("needs_human", {}); return ctx.finalize(); } },
  });
  await upsertEvent(registry, { id: "root", kind: "root.task", content: {} });
  await loop(registry, catalog);
  assert.equal(getEvent(registry, "child-blocked").bucket, "failed");
  const replayed = replayTree(registry, "root", { actor: "operator", reason: "retry blocked" });
  assert.deepEqual(replayed, ["child-blocked"]); // finalized root/effect untouched
  effects.push("unblocked");
  await loop(registry, catalog);
  assert.equal(getEvent(registry, "child-blocked").bucket, "finalized");
  assert.equal(effects.filter((e) => e === "posted").length, 1);
  assert.equal(eventAttempts(registry, "child-effect").length, 1);
});

test("a client information request parks as replayable with the request preserved", async (t) => {
  const registry = fixture(t);
  const catalog = defineEventCatalog({
    "invoice.work": { handler: (ctx) => ctx.block("missing_invoice", { owner: "client", request: "Please send INV-7." }) },
  });
  await upsertEvent(registry, { id: "w", kind: "invoice.work", content: {}, dependencies: ["document.classified"] });
  await loop(registry, catalog);
  const event = getEvent(registry, "w");
  assert.equal(event.bucket, "replayable");
  assert.equal(event.detail.request, "Please send INV-7.");
  assert.deepEqual(event.dependencies, ["document.classified"]);
});

test("an internal block fails as an intervention item", async (t) => {
  const registry = fixture(t);
  const catalog = defineEventCatalog({
    "work.item": { handler: (ctx) => ctx.block("fiscal_period_resolution_required", { owner: "internal_workflow" }) },
  });
  await upsertEvent(registry, { id: "w", kind: "work.item", content: {} });
  await loop(registry, catalog);
  assert.equal(getEvent(registry, "w").bucket, "failed");
  assert.equal(getEvent(registry, "w").detail.statusHint, "blocked");
});

test("successor publication is atomic with finalization; conflicts fail visibly", async (t) => {
  const registry = fixture(t);
  const catalog = defineEventCatalog({
    "parent.task": { handler: (ctx) => { ctx.emit("kid", { v: 2 }, { id: "kid" }); return ctx.finalize(); } },
    "kid": { handler: (ctx) => ctx.finalize() },
  });
  await upsertEvent(registry, { id: "kid", kind: "kid", content: { v: 1 } });
  await upsertEvent(registry, { id: "p", kind: "parent.task", content: {} });
  const summary = await loop(registry, catalog);
  assert.equal(summary.failed, 1);
  assert.equal(summary.finalized, 1);
  const parent = getEvent(registry, "p");
  assert.equal(parent.bucket, "failed");
  assert.equal(parent.reason, "emission_conflict");
  // The conflicting successor keeps its original content; nothing duplicated.
  assert.deepEqual(getEvent(registry, "kid").content, { v: 1 });
});

test("the dispatch bound leaves remaining work ready for a later run", async (t) => {
  const registry = fixture(t);
  let runs = 0;
  const catalog = defineEventCatalog({ "tick.tock": { handler: (ctx) => { runs++; return ctx.finalize(); } } });
  for (let i = 0; i < 5; i++) await upsertEvent(registry, { id: `t${i}`, kind: "tick.tock", content: {} });
  const summary = await loop(registry, catalog, { maxDispatches: 2 });
  assert.equal(summary.stopped, "max_dispatches");
  assert.equal(runs, 2);
  assert.equal(listEvents(registry, { bucket: "ready" }).length, 3);
  await loop(registry, catalog);
  assert.equal(runs, 5);
});

test("durable emissions survive a park; staged ones do not", async (t) => {
  const registry = fixture(t);
  const catalog = defineEventCatalog({
    "half.done": { handler: (ctx) => {
      ctx.emit("side.effect", {}, { id: "durable-side", durable: true });
      ctx.emit("staged.side", {}, { id: "staged-side" });
      ctx.park("waiting");
    } },
    "side.effect": { terminal: true },
    "staged.side": { terminal: true },
  });
  await upsertEvent(registry, { id: "h", kind: "half.done", content: {} });
  await loop(registry, catalog);
  assert.equal(getEvent(registry, "h").bucket, "replayable");
  assert.equal(getEvent(registry, "durable-side").bucket, "finalized");
  assert.equal(getEvent(registry, "staged-side"), null);
});

test("signals finalized while an async handler runs are not lost on parking", async (t) => {
  const registry = fixture(t);
  let runs = 0;
  const catalog = defineEventCatalog({
    "wait.work": { handler: async (ctx) => {
      runs++;
      if (runs === 1) {
        await Promise.resolve();
        upsertEvent(registry, { id: "new-fact", kind: "fact.available" }, { catalog });
        ctx.park("read_preceded_new_fact");
      }
      return ctx.finalize();
    } },
    "fact.available": { terminal: true },
  });
  upsertEvent(registry, { id: "waiting", kind: "wait.work", dependencies: ["fact.available"] });
  const summary = await loop(registry, catalog);
  assert.equal(runs, 2);
  assert.equal(summary.replayable, 1);
  assert.equal(summary.finalized, 1);
  assert.equal(getEvent(registry, "waiting").bucket, "finalized");
});

test("SQL bookkeeping updates cannot mutate or delete an event envelope", (t) => {
  const registry = fixture(t);
  upsertEvent(registry, { id: "immutable", kind: "some.kind", content: { n: 1 } });
  for (const column of ["id", "kind", "timestamp", "content", "dependencies", "tags"])
    assert.throws(() => registry.run(`UPDATE domain_events SET ${column}=? WHERE id=?`, "changed", "immutable"), /immutable domain event/);
  assert.throws(() => registry.run("DELETE FROM domain_events WHERE id=?", "immutable"), /immutable domain event/);
});


test("parking cannot override immutable dependencies or their projection", async (t) => {
  const registry = fixture(t);
  const catalog = defineEventCatalog({ "accounting.wait": { handler: (ctx) => ctx.park("missing", { dependencies: ["other.kind"] }) } });
  upsertEvent(registry, { id: "wait", kind: "accounting.wait", dependencies: ["original.kind"], tags: { run_id: "original" } });
  await loop(registry, catalog);
  const event = getEvent(registry, "wait");
  assert.equal(event.bucket, "failed");
  assert.match(event.detail.message, /immutable/);
  assert.deepEqual(event.dependencies, ["original.kind"]);
  assert.deepEqual(registry.all("SELECT kind FROM event_dependencies WHERE event_id=?", "wait").map(x => x.kind), ["original.kind"]);
  assert.deepEqual(event.tags, { run_id: "original" });
  assert.throws(() => registry.run("INSERT INTO event_dependencies VALUES (?,?)", "wait", "other.kind"), /view/);
  assert.throws(() => registry.run("DELETE FROM event_dependencies WHERE event_id=?", "wait"), /view/);
});

test("bounded handlers remain in flight through awaited publication and concurrent intake", async (t) => {
  const registry = fixture(t);
  let active = 0, peak = 0, release;
  const gate = new Promise(resolve => { release = resolve; });
  const catalog = defineEventCatalog({
    "work.async": { handler: async (ctx) => {
      active++; peak = Math.max(peak, active);
      await gate;
      await ctx.enqueue("work.done", { source: ctx.event.id });
      await ctx.finalize();
      active--;
    } },
    "work.done": { terminal: true },
  });
  for (let i = 0; i < 5; i++) upsertEvent(registry, { id: `work-${i}`, kind: "work.async" });
  let finished = false;
  const execution = loop(registry, catalog, { concurrency: 2 }).then(result => { finished = true; return result; });
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(peak, 2);
  assert.equal(finished, false);
  upsertEvent(registry, { id: "new-intake", kind: "work.async" });
  release();
  const result = await execution;
  assert.equal(result.dispatched, 6);
  assert.equal(result.complete, true);
  assert.equal(peak, 2);
  assert.equal(listEvents(registry, { kind: "work.done" }).length, 6);
});

test("missing disposition fails and returned values are never registered", async (t) => {
  const registry = fixture(t);
  const catalog = defineEventCatalog({ "work.return": { handler: () => ({ success: true }) } });
  upsertEvent(registry, { id: "missing", kind: "work.return" });
  await loop(registry, catalog);
  assert.equal(getEvent(registry, "missing").reason, "missing_disposition");
  assert.equal(getEvent(registry, "missing").result, null);
  assert.equal(eventAttempts(registry, "missing")[0].result, null);
});

test("failed atomic publication rolls back earlier successors too", async (t) => {
  const registry = fixture(t);
  const catalog = defineEventCatalog({
    "work.parent": { handler: (ctx) => {
      ctx.enqueue("work.child", { value: 1 }, { id: "first" });
      ctx.enqueue("work.child", { value: 2 }, { id: "conflict" });
      ctx.finalize();
    } },
    "work.child": { terminal: true },
  });
  upsertEvent(registry, { id: "conflict", kind: "work.child", content: { value: 0 } }, { catalog });
  upsertEvent(registry, { id: "parent", kind: "work.parent" });
  await loop(registry, catalog);
  assert.equal(getEvent(registry, "first"), null);
  assert.equal(getEvent(registry, "parent").reason, "emission_conflict");
});

test("old pending work resolves using a new run without rewriting provenance", async (t) => {
  const registry = fixture(t);
  let evidence = null;
  const catalog = defineEventCatalog({
    "invoice.match": { handler: (ctx) => {
      if (!evidence) ctx.park("payment_missing");
      ctx.enqueue("invoice.matched", { payment: evidence }, { tags: {
        run_id: ctx.services.runId, resolved_event_id: ctx.event.id, unblocked_by: [evidence],
      } });
      ctx.finalize();
    } },
    "invoice.matched": { terminal: true },
    "payments.updated": { terminal: true },
  });
  upsertEvent(registry, { id: "old", kind: "invoice.match", dependencies: ["payments.updated"], tags: { run_id: "old-run" } });
  await loop(registry, catalog, { services: { runId: "old-run" } });
  evidence = "payment-batch";
  upsertEvent(registry, { id: evidence, kind: "payments.updated" }, { catalog });
  await loop(registry, catalog, { services: { runId: "new-run" } });
  assert.deepEqual(getEvent(registry, "old").tags, { run_id: "old-run" });
  assert.deepEqual(getEvent(registry, "old_1").tags, { run_id: "new-run", resolved_event_id: "old", unblocked_by: [evidence] });
});

test("dispatch budget is incomplete, and phases dispatch only their own kinds", async (t) => {
  const registry = fixture(t);
  const catalog = defineEventCatalog({
    "accounting.work": { handler: ctx => ctx.finalize() },
    "vault.work": { phase: "vault", handler: ctx => ctx.finalize() },
  });
  for (let i = 0; i < 2; i++) upsertEvent(registry, { id: `a-${i}`, kind: "accounting.work" });
  upsertEvent(registry, { id: "v", kind: "vault.work" });
  const first = await loop(registry, catalog, { phase: "accounting", maxDispatches: 1 });
  assert.equal(first.complete, false);
  assert.equal(first.stopped, "max_dispatches");
  assert.equal(getEvent(registry, "v").bucket, "ready");
  assert.equal((await loop(registry, catalog, { phase: "accounting" })).complete, true);
  assert.equal(getEvent(registry, "v").bucket, "ready");
  await loop(registry, catalog, { phase: "vault" });
  assert.equal(getEvent(registry, "v").bucket, "finalized");
});

test("a competing runner cannot reclaim active asynchronous work", async (t) => {
  const registry = fixture(t);
  let release;
  const gate = new Promise(resolve => { release = resolve; });
  const catalog = defineEventCatalog({ "work.async": { handler: async ctx => { await gate; ctx.finalize(); } } });
  upsertEvent(registry, { id: "active", kind: "work.async" });
  const execution = loop(registry, catalog);
  await assert.rejects(loop(registry, catalog), /already active/);
  release();
  await execution;
  assert.equal(eventAttempts(registry, "active").length, 1);
});

test("settlement insertion shares the idle transaction and observes intervening intake", async (t) => {
  const registry = fixture(t);
  const catalog = defineEventCatalog({
    "accounting.work": { handler: ctx => ctx.finalize() },
    "accounting.settled": { phase: "vault", handler: ctx => ctx.finalize() },
  });
  assert.equal((await loop(registry, catalog, { phase: "accounting" })).complete, true);
  upsertEvent(registry, { id: "late", kind: "accounting.work" });
  const event = { id: "settled", kind: "accounting.settled" };
  assert.equal(enqueueAtFixedPoint(registry, catalog, event).complete, false);
  assert.equal(getEvent(registry, "settled"), null);
  await loop(registry, catalog, { phase: "accounting" });
  assert.equal(enqueueAtFixedPoint(registry, catalog, event).complete, true);
  assert.equal(enqueueAtFixedPoint(registry, catalog, event).outcome, "deduplicated");
});

test("handlers receive deeply frozen envelopes and staged envelopes are copied", async (t) => {
  const registry = fixture(t);
  const catalog = defineEventCatalog({
    "work.root": { handler: ctx => {
      assert.throws(() => { ctx.event.tags.run_id = "changed"; }, TypeError);
      assert.throws(() => { ctx.event.dependencies.push("other.fact"); }, TypeError);
      assert.throws(() => { ctx.event.content.nested.value = 2; }, TypeError);
      const body = { value: 1 };
      ctx.enqueue("work.child", body);
      body.value = 2;
      ctx.finalize();
    } },
    "work.child": { terminal: true },
  });
  upsertEvent(registry, { id: "frozen", kind: "work.root", content: { nested: { value: 1 } } });
  await loop(registry, catalog);
  assert.equal(getEvent(registry, "frozen_1").content.value, 1);
});

test("vault handoff drains handlers before yielding and draft retry selects one event", async (t) => {
  const registry = fixture(t);
  let handoff = false;
  const catalog = defineEventCatalog({
    "vault.work": { phase: "vault", handler: async ctx => {
      // Direct runEventLoop must establish owned registry context for helpers.
      registry.createCase({caseId:'helper-case',workflow:'fixture',version:'1'});
      await ctx.finalize();
      handoff = true;
    } },
    "reply.draft": { phase: "correspondence", handler: ctx => ctx.finalize() },
  });
  upsertEvent(registry,{id:'vault',kind:'vault.work'});
  upsertEvent(registry,{id:'old-draft',kind:'reply.draft'});
  upsertEvent(registry,{id:'current-draft',kind:'reply.draft'});
  const result = await loop(registry,catalog,{phase:'vault',concurrency:1,yieldWhen:()=>handoff});
  assert.equal(result.stopped,'phase_handoff');
  assert.equal(result.complete,false);
  assert.equal(getEvent(registry,'vault').bucket,'finalized');
  await loop(registry,catalog,{phase:'correspondence',eventIds:['current-draft']});
  assert.equal(getEvent(registry,'old-draft').bucket,'ready');
  assert.equal(getEvent(registry,'current-draft').bucket,'finalized');
});

test("global economic child IDs deduplicate across runs preserving creation tags", async (t) => {
  const registry = fixture(t);
  const catalog = defineEventCatalog({
    "vault.prepare": { handler: ctx => {
      ctx.enqueue("vault.artifact",{fingerprint:'same'},{id:'global:artifact:same'});
      ctx.finalize();
    } },
    "vault.artifact": { terminal:true },
  });
  upsertEvent(registry,{id:'run-one',kind:'vault.prepare'});
  await loop(registry,catalog,{services:{runId:'one'}});
  upsertEvent(registry,{id:'run-two',kind:'vault.prepare'});
  await loop(registry,catalog,{services:{runId:'two'}});
  assert.equal(getEvent(registry,'run-two').bucket,'finalized');
  assert.deepEqual(getEvent(registry,'global:artifact:same').tags,{run_id:'one'});
  assert.equal(eventAttempts(registry,'global:artifact:same').length,1);
  assert.equal(getEvent(registry,'global:artifact:same').parentId,'run-one');
});

test('vault settlement atomically checks accounting intake as well as vault work', async t => {
  const registry=fixture(t);
  const catalog=defineEventCatalog({
    'accounting.work':{handler:ctx=>ctx.finalize()},
    'vault.work':{phase:'vault',handler:ctx=>ctx.finalize()},
    'vault.settled':{phase:'vault',terminal:true},
  });
  const input={id:'vault-idle',kind:'vault.settled'};
  const options={phases:['accounting','vault']};
  upsertEvent(registry,{id:'intake',kind:'accounting.work'},{catalog});
  assert.equal(enqueueAtFixedPoint(registry,catalog,input,options).complete,false);
  assert.equal(getEvent(registry,input.id),null);
  await loop(registry,catalog,{phase:'accounting'});
  upsertEvent(registry,{id:'artifact',kind:'vault.work'},{catalog});
  assert.equal(enqueueAtFixedPoint(registry,catalog,input,options).complete,false);
  await loop(registry,catalog,{phase:'vault'});
  assert.equal(enqueueAtFixedPoint(registry,catalog,input,options).complete,true);
  assert.equal(getEvent(registry,input.id).bucket,'finalized');
});

test('fresh evidence drains before broad subscribers replay, coalescing a notification burst', async t => {
  const registry=fixture(t);
  const catalog=defineEventCatalog({
    waiter:{handler:ctx=>ctx.park('still_waiting')},
    evidence:{handler:ctx=>ctx.finalize()},
  });
  for(let i=0;i<20;i++)await upsertEvent(registry,{id:`wait-${i}`,kind:'waiter',content:{},dependencies:['evidence']});
  await loop(registry,catalog);
  for(let i=0;i<40;i++)await upsertEvent(registry,{id:`fact-${i}`,kind:'evidence',content:{}});
  const result=await loop(registry,catalog,{concurrency:4,maxDispatches:100});
  assert.equal(result.complete,true);
  assert.equal(result.finalized,40);
  assert.equal(result.replayable,20);
  for(let i=0;i<20;i++)assert.equal(eventAttempts(registry,`wait-${i}`).length,2);
});
