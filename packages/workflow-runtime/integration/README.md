# Jev POS-48 crash/restart probe

This is an **explicit synthetic integration test**, separate from `npm test`.
It runs a frozen copy of the Jev agent's staged retail POS runner against a fresh,
owned disposable Odoo tenant and uses actual Typesafe calls. It does not migrate
that runner to the durable runtime, and must not be cited as proof of that integration.

The retained baseline suite expects 48 individual POS sales. At the time this
probe was added, its original v2 report matched 47 source records and settled 34.
The new probe records gaps as gaps; it does not redefine them as successes.

```sh
POS48_ALLOW_SYNTHETIC_ODOO=1 node packages/workflow-runtime/integration/pos48-live.mjs \
  /path/to/worktree-jev \
  /private/new-output-directory
```

The output directory must not exist. The script requires the existing lab's
retained retail intake, installed dependencies and private Typesafe key setup.
It uses the existing host-side orchestrator maintenance provisioner with a **new
private lifecycle manifest**; it never takes over the Jev agent's active manifest,
uses an existing client database as a template, or changes deployed images.

Progress inspection is read-only and does not connect to Odoo:

```sh
node packages/workflow-runtime/integration/pos48-status.mjs /private/output-directory
```

1. Freeze runner sources and record their hashes.
2. Provision an isolated synthetic company/database/workspace.
3. Run all staged inputs; inject `SIGKILL` after the 24th confirmed native sale
   posting, before the transport promise returns to the workflow. Retain and fsync
   the exact killed operation's native IDs and RPC result.
4. Capture native state after the crash.
5. Start a fresh process against the **same** database and original staged inputs.
   This is a full-input restart, not yet a branch checkpoint resume.
6. Run the inputs again as a duplicate replay and compare the native snapshots,
   mutation counts, duplicate business references and the killed operation's state.
7. Remove only the newly owned test database/workspace using the provisioner's
   checked cleanup. Logs and snapshots remain in the output directory.

The preload fault hook is test-only. `POS48_CRASH_AFTER=0` disables it. It wraps
the existing RPC journal's write call and kills only the child runner, never the
provisioner, Odoo server or Jev agent. No retry is injected around native RPCs.

All three phases carry forward dispatch reservations, including the last request
before a crash. The existing runner enforces its cumulative $15 reservation cap;
this is not reported billing. The probe has its own budget chain; it does not
share or mutate the other agent's active budget.

Do not interpret a zero-exit process or zero duplicate postings as full recovery.
Review `summary.json`, each phase's `report.json`, RPC journal and native snapshot.
A posted record left without its evidence attachment can safely avoid a duplicate
while still remain blocked: that is a recovery gap, not a successful resume.

After all phases finish, compare against the baseline's 48 expected references:

```sh
node packages/workflow-runtime/integration/pos48-assess.mjs /private/output-directory \
  /path/to/worktree-jev/experiments/jev/runs/pos-retail-48-v2/expected-state-comparison.json
```

This writes `assessment.json` once. It checks reference coverage, native-state
stability, write counts and the interrupted sale's workflow status. It does not
recalculate amounts or replace the full accounting-field evaluator. Private
expectations are only read after execution and are never sent to Jev.
