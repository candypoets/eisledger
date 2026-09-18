import test from "node:test";
import assert from "node:assert/strict";
import {
  mkdtempSync,
  mkdirSync,
  writeFileSync,
  readFileSync,
  rmSync,
} from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { spawnSync } from "node:child_process";

test("POS assessment distinguishes duplicate avoidance from actual crash recovery", (t) => {
  const directory = mkdtempSync(join(tmpdir(), "pos48-assess-"));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const write = (name, data) =>
    writeFileSync(join(directory, name), JSON.stringify(data));
  const invoices = Array.from({ length: 48 }, (_, index) => ({
    id: index + 1,
    ref: "receipt-" + index,
    state: "posted",
  }));
  const crashed = invoices[23];
  write("baseline.json", {
    results: invoices.map((r) => ({ group: "invoice", identity: r.ref })),
  });
  write("interrupted-exit.json", { code: null, signal: "SIGKILL" });
  const phases = {};
  for (const phase of ["interrupted", "recovered", "replayed"]) {
    phases[phase] = { mutations: phase === "replayed" ? 0 : 48 };
    write(phase + "-snapshot.json", { invoices, bank: [] });
    if (phase !== "interrupted") {
      mkdirSync(join(directory, phase));
      write(phase + "/report.json", {
        results: [
          {
            phase: "sale",
            reference: crashed.ref,
            status: "unresolved",
            recordId: null,
          },
        ],
      });
    }
  }
  write("summary.json", {
    phases,
    crash: { posted: 24 },
    crashedRecords: {
      interrupted: [crashed],
      recovered: [crashed],
      replayed: [crashed],
    },
    replayNativeStateEqual: true,
  });
  const result = spawnSync(
    process.execPath,
    [
      new URL("../integration/pos48-assess.mjs", import.meta.url).pathname,
      directory,
      join(directory, "baseline.json"),
    ],
    { encoding: "utf8" },
  );
  assert.equal(result.status, 0, result.stderr);
  const { checks } = JSON.parse(
    readFileSync(join(directory, "assessment.json")),
  );
  assert.equal(checks.noDuplicateExpectedReferences, true);
  assert.equal(checks.replayHasZeroNativeWriteCalls, true);
  assert.equal(checks.all48ExpectedSalesPosted, true);
  assert.equal(checks.crashedSaleAutomaticallyRecovered, false);
});
