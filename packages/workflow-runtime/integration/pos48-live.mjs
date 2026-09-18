// Explicit integration test, excluded from npm test. Runs the actual Jev POS
// batch against a fresh disposable Odoo tenant, not the new registry adapter.
import fs from "node:fs";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { spawn } from "node:child_process";
import { createHash } from "node:crypto";

const [sourceArg, outArg] = process.argv.slice(2);
if (!sourceArg || !outArg || process.env.POS48_ALLOW_SYNTHETIC_ODOO !== "1")
  throw Error(
    "Usage: POS48_ALLOW_SYNTHETIC_ODOO=1 node pos48-live.mjs JEV_WORKTREE NEW_OUTPUT",
  );
const source = resolve(sourceArg),
  out = resolve(outArg),
  python = "/root/code/eisledger/.venv/bin/python";
fs.mkdirSync(out, { mode: 0o700 });
const read = (p) => JSON.parse(fs.readFileSync(p, "utf8"));
const save = (name, data) =>
  fs.writeFileSync(join(out, name), JSON.stringify(data, null, 2) + "\n", {
    flag: "wx",
    mode: 0o600,
    flush: true,
  });
const lab = join(source, "experiments/jev"),
  frozen = join(out, "source"),
  frozenLab = join(frozen, "experiments/jev");
// Validate external runtime assets before provisioning any synthetic database.
fs.accessSync(join(lab, "local-ocr/root/usr/bin/tesseract"), fs.constants.X_OK);
fs.accessSync(join(lab, "node_modules/@typesafe-ai/sdk"), fs.constants.R_OK);
fs.mkdirSync(frozenLab, { recursive: true, mode: 0o700 });
for (const directory of ["workflows", "branching", "mapping"])
  fs.cpSync(join(lab, directory), join(frozenLab, directory), {
    recursive: true,
    filter: (p) => !p.includes("__pycache__"),
  });
fs.cpSync(join(source, "src"), join(frozen, "src"), {
  recursive: true,
  filter: (p) => !p.includes("__pycache__"),
});
fs.symlinkSync(
  join(lab, "node_modules"),
  join(frozenLab, "node_modules"),
  "dir",
);
fs.symlinkSync(join(lab, "local-ocr"), join(frozenLab, "local-ocr"), "dir");
const hashes = {};
for (const entry of fs.readdirSync(frozenLab, {
  recursive: true,
  withFileTypes: true,
}))
  if (entry.isFile()) {
    const path = join(entry.parentPath ?? entry.path, entry.name);
    hashes[path.slice(frozen.length + 1)] = createHash("sha256")
      .update(fs.readFileSync(path))
      .digest("hex");
  }
save("source-hashes.json", hashes);
const intake = join(lab, "runs/scenario-comparison-v1/full-year-intake/retail");
const company = read(join(intake, "stage-0/0-request.json")).packet.state
  .tenantCompany.name;
const manifest = join(out, "tenant.json"),
  lifecycle = fileURLToPath(new URL("./pos48-lifecycle.py", import.meta.url));
const fault = fileURLToPath(new URL("./pos48-fault.mjs", import.meta.url));
const runner = join(frozenLab, "workflows/pos_batch_live.mjs");
const snapshot = join(frozenLab, "evaluation/snapshot.py");
fs.cpSync(join(lab, "evaluation"), join(frozenLab, "evaluation"), {
  recursive: true,
  filter: (p) => !p.includes("__pycache__"),
});
function command(binary, args, log, extraEnv = {}) {
  return new Promise((resolve, reject) => {
    const fd = fs.openSync(join(out, log), "wx", 0o600);
    const child = spawn(binary, args, {
      cwd: frozen,
      env: { ...process.env, ...extraEnv },
      stdio: ["ignore", fd, fd],
    });
    fs.closeSync(fd);
    child.on("error", reject);
    child.on("close", (code, signal) => resolve({ code, signal }));
  });
}
async function checked(binary, args, log) {
  const result = await command(binary, args, log);
  if (result.code !== 0)
    throw Error(`${log}: command failed (${result.code}, ${result.signal})`);
}
function latestBudget(directory) {
  const requests = fs
    .readdirSync(directory)
    .filter((n) => /^\d+-request\.json$/.test(n))
    .sort((a, b) => Number(a.split("-")[0]) - Number(b.split("-")[0]));
  return requests.length
    ? read(join(directory, requests.at(-1))).budget
    : { calls: 0, reserved: 0, priorDispatchReservations: 0 };
}
function rpcCounts(directory) {
  const events = fs
    .readFileSync(join(directory, "odoo-events.jsonl"), "utf8")
    .trim()
    .split("\n")
    .filter(Boolean)
    .map(JSON.parse);
  const writes = new Set([
    "create",
    "write",
    "unlink",
    "action_post",
    "reconcile",
    "reverse_moves",
  ]);
  const mutations = events.filter(
    (e) => e.event === "rpc_intent" && writes.has(e.request.method),
  );
  return {
    mutations: mutations.length,
    byOperation: Object.fromEntries(
      [
        ...new Set(
          mutations.map((e) => e.request.model + "." + e.request.method),
        ),
      ].map((k) => [
        k,
        mutations.filter((e) => e.request.model + "." + e.request.method === k)
          .length,
      ]),
    ),
  };
}
let failure = null;
try {
  console.log("Provisioning separate synthetic tenant");
  await checked(
    python,
    [lifecycle, source, manifest, "create", company],
    "provision.log",
  );
  save("budget-start.json", {
    budget: { calls: 0, reserved: 0, priorDispatchReservations: 0 },
  });
  let prior = join(out, "budget-start.json");
  for (const phase of ["interrupted", "recovered", "replayed"]) {
    const execution = join(out, phase);
    const config = {
      manifest,
      priorReport: prior,
      out: execution,
      intakeDirectory: intake,
      stageCount: fs
        .readdirSync(intake)
        .filter((n) => /^stage-\d+-inputs.json$/.test(n)).length,
      retryPolicy: {
        maxRetries: 6,
        baseDelayMs: 1000,
        maxDelayMs: 30000,
        baseTimeoutMs: 30000,
        maxTimeoutMs: 60000,
      },
    };
    save(phase + "-config.json", config);
    console.log(`Starting ${phase}`);
    const exit = await command(
      process.execPath,
      ["--import", fault, runner, join(out, phase + "-config.json")],
      phase + ".log",
      {
        POS48_CRASH_AFTER: phase === "interrupted" ? "24" : "0",
        POS48_CRASH_MARKER: join(out, "crash.json"),
      },
    );
    save(phase + "-exit.json", exit);
    if (
      phase === "interrupted" &&
      (exit.signal !== "SIGKILL" || !fs.existsSync(join(out, "crash.json")))
    )
      throw Error("The requested crash point was not reached");
    if (phase !== "interrupted" && exit.code !== 0)
      throw Error(`${phase} process failed`);
    save(phase + "-budget.json", { budget: latestBudget(execution) });
    prior = join(out, phase + "-budget.json");
    await checked(
      python,
      [snapshot, manifest, join(out, phase + "-snapshot.json")],
      phase + "-snapshot.log",
    );
    save(phase + "-mutations.json", rpcCounts(execution));
    if (phase !== "interrupted" && read(join(execution, "report.json")).failure)
      throw Error(`${phase}: workflow reported failure`);
    console.log(`Finished ${phase}; native snapshot retained`);
  }
  const snapshots = Object.fromEntries(
    ["interrupted", "recovered", "replayed"].map((p) => [
      p,
      read(join(out, p + "-snapshot.json")),
    ]),
  );
  const duplicateRefs = (s) =>
    Object.entries(Object.groupBy(s.invoices, (r) => r.ref))
      .filter(([, rows]) => rows.length > 1)
      .map(([reference, rows]) => ({ reference, ids: rows.map((r) => r.id) }));
  const crash = read(join(out, "crash.json"));
  const reports = Object.fromEntries(
    ["recovered", "replayed"].map((p) => [
      p,
      read(join(out, p, "report.json")),
    ]),
  );
  save("summary.json", {
    scope:
      "Actual Jev 48-POS staged suite, original executor, full-process restart; NOT durable-runtime integration",
    crash,
    phases: Object.fromEntries(
      Object.entries(snapshots).map(([p, s]) => [
        p,
        {
          invoices: s.invoices.length,
          bank: s.bank.length,
          duplicateReferences: duplicateRefs(s),
          ...rpcCounts(join(out, p)),
        },
      ]),
    ),
    crashedRecords: Object.fromEntries(
      Object.entries(snapshots).map(([p, s]) => [
        p,
        s.invoices.filter((r) => crash.moveIds.includes(r.id)),
      ]),
    ),
    stops: Object.fromEntries(
      Object.entries(reports).map(([p, r]) => [
        p,
        r.results.filter(
          (x) =>
            x.phase === "sale" &&
            !["posted_verified", "existing_source_verified"].includes(x.status),
        ),
      ]),
    ),
    replayNativeStateEqual:
      JSON.stringify(snapshots.recovered) ===
      JSON.stringify(snapshots.replayed),
  });
} catch (error) {
  failure = String(error.message);
  save("failure.json", { failure });
  console.error(failure);
  process.exitCode = 1;
} finally {
  if (fs.existsSync(manifest) && read(manifest).phase === "ready") {
    console.log("Cleaning up this test tenant only");
    await checked(
      python,
      [lifecycle, source, manifest, "cleanup"],
      "cleanup.log",
    );
  }
}
