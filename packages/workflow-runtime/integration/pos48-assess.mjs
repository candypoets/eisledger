// Offline, post-run assessment. Expected identities never enter Jev's context.
import fs from "node:fs";
import { join, resolve } from "node:path";
const [directory, baselinePath] = process.argv.slice(2);
if (!directory || !baselinePath)
  throw Error("Usage: pos48-assess.mjs RUN_DIRECTORY BASELINE_COMPARISON_JSON");
const root = resolve(directory),
  read = (p) => JSON.parse(fs.readFileSync(p, "utf8"));
const summary = read(join(root, "summary.json")),
  baseline = read(baselinePath);
const expected = baseline.results
  .filter((r) => r.group === "invoice")
  .map((r) => r.identity);
if (expected.length !== 48 || new Set(expected).size !== 48)
  throw Error("Expected 48 distinct POS reference identities");
const phases = {};
for (const phase of ["interrupted", "recovered", "replayed"]) {
  const snapshot = read(join(root, phase + "-snapshot.json"));
  const groups = Object.groupBy(snapshot.invoices, (r) => r.ref);
  const report =
    phase === "interrupted" ? null : read(join(root, phase, "report.json"));
  phases[phase] = {
    expectedReferenceCount: expected.length,
    observedNativeSaleCount: snapshot.invoices.length,
    postedExpectedReferenceCount: expected.filter(
      (ref) => groups[ref]?.length === 1 && groups[ref][0].state === "posted",
    ).length,
    missingReferences: expected.filter((ref) => !groups[ref]),
    duplicateReferences: expected.filter(
      (ref) => (groups[ref]?.length ?? 0) > 1,
    ),
    unexpectedReferences: Object.keys(groups).filter(
      (ref) => !expected.includes(ref),
    ),
    nativeSaleIds: snapshot.invoices.map((r) => r.id),
    nativeBankIds: snapshot.bank.map((r) => r.id),
    mutationCalls: summary.phases[phase].mutations,
    crashedSaleNativeState: summary.crashedRecords[phase],
    crashedSaleWorkflowState:
      report?.results.filter(
        (r) =>
          r.phase === "sale" &&
          summary.crashedRecords[phase].some((n) => n.ref === r.reference),
      ) ?? null,
  };
}
const report = {
  scope:
    "Post-run reference/replay assessment only; not a replacement for accounting-field oracles and not durable-runtime integration",
  phases,
  checks: {
    killedAtNativePosting:
      summary.crash.posted === 24 &&
      read(join(root, "interrupted-exit.json")).signal === "SIGKILL",
    noDuplicateExpectedReferences: Object.values(phases).every(
      (p) => !p.duplicateReferences.length,
    ),
    replayHasZeroNativeWriteCalls: phases.replayed.mutationCalls === 0,
    replayHasIdenticalNativeSnapshot: summary.replayNativeStateEqual,
    crashedSaleAutomaticallyRecovered:
      phases.replayed.crashedSaleWorkflowState?.every(
        (r) => r.status === "existing_source_verified" && r.recordId !== null,
      ) === true && phases.replayed.crashedSaleWorkflowState.length > 0,
    all48ExpectedSalesPosted:
      phases.replayed.postedExpectedReferenceCount === 48,
  },
};
fs.writeFileSync(
  join(root, "assessment.json"),
  JSON.stringify(report, null, 2) + "\n",
  { flag: "wx", mode: 0o600, flush: true },
);
console.log(
  JSON.stringify(
    {
      checks: report.checks,
      phases: Object.fromEntries(
        Object.entries(phases).map(([k, v]) => [
          k,
          {
            nativeSales: v.observedNativeSaleCount,
            postedExpected: v.postedExpectedReferenceCount,
            missing: v.missingReferences,
            mutations: v.mutationCalls,
          },
        ]),
      ),
    },
    null,
    2,
  ),
);
