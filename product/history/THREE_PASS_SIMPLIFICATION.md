> **Superseded design (2026-09-16).** Accounting runs as a single solo Codex agent (`EISLEDGER_ACCOUNTING_STRATEGY=solo`); the three-pass baseline is legacy. See [solo operator tools](../SOLO_OPERATOR_TOOLS.md).

# Three-pass simplification and comparison

Deployed for the 2026-09-16 fresh comparison below. No measured latency or
accounting improvement is claimed until the new campaign is evaluated.

1. Process owns source review, supported inputs/configuration, record operations,
   their read-back and durable detailed source dispositions.
2. Reconcile owns bank matching, supported dependent adjustments, earlier blockers
   and a preparation handoff for affected periods.
3. Verify owns supported preparation generation, artifact inspection, per-item
   readiness and the sole complete client-facing result.

The first two passes return validated internal `WorkflowCheckpoint` objects with
completed work, actual Odoo IDs, evidence paths/hashes, periods, unresolved work
and preparation handoff. Detailed audits stay in referenced tenant evidence, not
repeated client replies. The schema rejects unknown fields, including `reply`, and
the wrapper verifies that the reported phase matches the current pass.

Final and correction passes retain the original result schema. The same exact
session, model, overall deadline, tenant claim, capacity rejection safeguards,
identity instruction and trusted simulation footer remain. No automatic restart
or additional unconditional pass is introduced. A malformed checkpoint fails closed.

These are responsibility scopes, not tool-permission restrictions. Later passes
can resolve omissions but must reuse already committed work. The final pass reuses
read-back evidence for unchanged records and verifies affected dependencies.

Offline tests cover checkpoint shape/phase, schema selection on resumed sessions,
three-pass continuity, bounded corrections, capacity retries and unchanged result
validation. A fresh paid comparison is still required before claiming faster or
better accounting. Compare total/pass duration, output size, duplicate records,
source coverage, justified blockers and artifact completion with the baseline;
schema validity alone is not accounting acceptance.

## Audit-driven follow-through

The 2026-09-16 campaign exposed distinct failures; this local candidate addresses
their reusable mechanisms, not individual synthetic companies:

| Observed mechanism | Change | Verification |
| --- | --- | --- |
| Guessed field names/selection values | `eisledger-odoo fields MODEL FIELD ...` returns live metadata and missing names | Mocked RPC tests; no record writes |
| Rendered PDF never exported | `export-pdf VERSION DEST [--statement pcn/balance/pnl]` reads the immutable cache, checks signature/hash and refuses overwrite | Byte, hash, missing-cache and symlink tests |
| Malformed nested evidence reported as capability failure | Annual addon validates the reference/digest array before ledger/allocator work; documented example | Host tests and dedicated-database native `TestAnnualEvidenceContract` passed |
| Earlier evidence forgotten or confused with applied inputs | Existing private audit retains source, effective period, Odoo destination and application status; no second ledger | Instruction improvement; behavioral replay still required |
| Settlement timing confused with contradiction; unfinished mappings reported as missing facts | Shared completion/reconciliation references separate dates, blocker ownership and supported configuration | Instruction improvement; accounting semantic review still required |
| Passes repeat broad instructions | Process records; reconcile resolves dependencies; verify prepares, exports and registers | Same-session/schema/retry tests; 109/140/219-word pass prompts |

No model, authority, retry budget, production data or existing campaign is changed.
Only the final pass returns the client-facing result. Export verifies bytes, not
accounting semantics or vault publication. A supported draft does not imply
eligibility, professional approval or external submission permission.

Comparison: use the separately authorized fresh Luna replay below. Compare false
missing-input requests, repeated tool errors, source-to-
Odoo completeness and exact-period/version artifacts, not merely successful jobs.
Complete-generation fixtures must establish required eligibility/employer inputs;
intentional missing-input cases must instead require correct scoped exceptions.
Full period/version-specific acceptance gates and semantic mapping audits remain
follow-up work; this change does not claim to have implemented those gates.

Validation: `.venv/bin/pytest tests -q -o addopts=''` passed 1,105 tests
(one existing Starlette/httpx deprecation warning). Skill validation, scoped
compilation and `git diff --check` passed. Subsequent native/deployment validation
and the newly authorized paid replay are recorded below. No commit.

Prompt design follows the official guidance to state instructions once, preserve
measured-gap examples and evaluate changes against the same cases:
[GPT-5.6 prompting guidance](https://developers.openai.com/api/docs/guides/latest-model?model=gpt-5.6#prompting-best-practices).

## Controlled deployment and fresh comparison, 2026-09-16

- Native ORM: two tests, zero failures/errors on the previously nominated
  synthetic `acct_tnt_918eb7909be9c169c76e`, using a non-serving maintenance
  process on the existing Odoo installation. Evidence-contract refusal and
  successful immutable annual XML generation both passed. Evidence:
  `/srv/eisledger-test-library/accounting/runs/allocator-orm-6b77cec1a93a8dbdb6f0/`.
- Paired deployment: `EISLEDGER_TEST_CODEX_MODEL=gpt-5.6-luna sh scripts/deploy.sh`
  passed. Application image `sha256:da709a23afe48baa20a7810cb1f081afd6ebe665b898b8bd8f526694d80269f2`;
  agent image `sha256:5a87d732d40b8be6e1af421613ea58cdad94c4e7d43b16639960db612cc495b2`.
  Test remains Luna/low; production remains Sol with its existing reasoning profile.
- Serving Odoo received only the changed annual-accounts and agent-access addon
  files, with recoverable originals retained. No existing-client database upgrade
  was performed. Before/after database inventory and accounting move/line
  fingerprints matched while workers and Odoo were stopped. Proof:
  `/root/odoo-docker/backups/harness-code-0eb2dc0a57c206221495/report.json`.
  An initial copy preserved private native-test source permissions, making the
  annual addon unreadable to the serving Odoo user. Corrected installation uses
  0755 source directories and 0644 non-secret source files; content hashes remain
  identical. Service-user readability and actual tenant RPC capabilities are
  checked before paid execution.
- Deployed CLI smoke passed against the nominated synthetic tenant only: exact
  XML bytes, exported PDF signature/hash, PDF-printed XML hash, overwrite refusal,
  and live `fields` metadata. XML report:
  `/srv/eisledger-test-library/accounting/runs/exact-xml-fd926dd22d0319b60a1ef0dc/report.json`.
  PDF export retained at that tenant's
  `workspace/reports/exact-byte-smoke-fd926dd22d0319b60a1ef0dc/exact.pdf`
  (SHA-256 `be59a7f0017c2068f1d1cb663a5233f65490e86e707b0a20480d235a8676b888`).

Fresh campaign command (explicitly authorized; do not rerun merely to inspect):

```sh
EISLEDGER_RUN_HTTP_ACCEPTANCE=1 EISLEDGER_EXPECT_CODEX_MODEL=gpt-5.6-luna \
  .venv/bin/python acceptance/full_year.py execute \
  --root /srv/eisledger-test-library/accounting/full-year-20260916-evidence-v2 \
  --scenarios consulting retail construction payroll international lending \
  --job-budget 48 --concurrency 6
```

Preflight attempt `execution-d03d33f6149c225b377cf398` stopped at the missing-addon
capability gate caused by those permissions. It is `aborted_before_paid_jobs`:
the exact three provisioned simulation tenants were proved to have zero jobs;
all three are retained and named in its report. No ambiguous intake was retried.
The corrected fresh comparison retains the same frozen 656 documents, eight
sequential stages per tenant and six concurrent journeys, within the original
48-job paid budget. Private expectations are withheld. No external email,
payment or filing; old tenants/artifacts are retained.

Corrected campaign: `execution-12802c93d8d52e64fe43bcba` beneath that same
fixture root. Its `report.json` is the durable live status. Three zero-job
preflight tenants passed all 16 capability checks through the serving Odoo
after the permission correction, before this fresh run was launched. This
entry records launch, not a passing accounting result or a speed improvement.

Baseline: `execution-c88cac8ee8aca63959db075c` in the same pack: all 48 jobs
succeeded in roughly 94 minutes, but all six scenarios failed artifact-generation
gates. Job completion must remain separate from semantic/accounting acceptance.

## Follow-up: Odoo execution helpers (local, not deployed)

The early comparison audit found 25 invalid-field diagnostics versus 11 in the
same eleven completed baseline jobs, wrong-journal statement imports and
cross-account/guessed-method reconciliation attempts. Thirteen new-run shell
commands contained tracebacks despite exit zero. These observations count logged
commands/diagnostics, not all underlying RPC round trips or server latency.

The next CLI/skill revision addresses that interaction surface:

- `fields MODEL` lists actual names/types; `--match TEXT` filters the directory;
  named fields retain their detailed help/selections. This avoids requiring the
  agent to guess a field name before it can discover it. Methods still come from
  installed knowledge/source, not field metadata.
- `bank-context [--journal-id ID]` inspects actual tenant bank/cash journals,
  effective currencies, suspense/default accounts, payment-method accounts and
  company defaults. It never selects/configures a journal or creates accounting.
- `reconcile-check ID ID ...` inspects one proposed group and reports structural
  blockers and partner/currency differences. It neither calculates, matches nor
  reconciles. A clean structural result is explicitly not a verified business match.
- `batch PLAN.json --receipt NEW.jsonl` uses one authenticated tenant client and
  result references, stops on RPC failure, and persists per-step outcomes. A
  one-use 0600 receipt, with file/directory sync, refuses existing files/symlinks
  before connecting. No automatic retry/resume/rollback: separate RPCs can commit
  independently, and an interrupted or lost-response operation needs read-back.
  A new receipt name is not permission to replay already committed operations.

The skill routes those helpers and explains concrete account-leg and recovery
semantics. The generic tenant-bound call remains unrestricted by an allowlist;
the agent retains accounting decisions and Odoo retains calculations. No extra
agent pass, different model, serving addon change, deployment or paid run is part
of this revision. Existing campaign `12802c93d8d52e64fe43bcba` keeps its frozen images.

Offline regression coverage includes actual returned IDs, bad/forward references,
malformed later steps, a failed middle write, a lost response after simulated
commit, interrupted execution, receipt write failure/reuse, credential redaction,
wrong journals, foreign-company records, mismatched accounts, posted/reconciled
states, and Odoo's liquidity-account exception. The documented JSON plan is executed
against a fake client. Focused checks: 109 passed; skill validation passed.
Full offline suite: `.venv/bin/pytest tests -q -o addopts=''` passed 1,165 tests
in 79.28 seconds (one existing Starlette/httpx deprecation warning); compile and
diff checks passed. The new helpers have not yet been exercised against live Odoo
or by a paid agent. No commit or deployment was performed for this follow-up.

These helpers do not establish evidence completeness. Consulting's onboarding
marked five TVA preparations complete before trading batches arrived; that remains
a distinct semantic-readiness failure. New PDF files or a successful job alone do
not establish a correct preparation. General adoption, speed and accounting quality
remain unproven until a subsequent authorized replay uses this revision.

## Consulting readiness feedback and isolated restart

The user authorized a fresh consulting replay on 2026-09-16. The old consulting
scenario in `execution-12802c93d8d52e64fe43bcba` already stopped at Q2; its failed
job `job_7a2c399f7963405a9307` and tenant `tnt_8210da644f35b41ced2a` are retained,
not reset or replayed against their partially changed ledger.

The actual failure was an omitted static diagnostic in the final-feedback adapter:
`Prepared package requires exact period and no blockers` escaped the correction
loop. Both TVA and year-end rows said `prepared` despite blocked completeness and
reconciliation checks and explicit missing-document blockers. The adapter now
returns that diagnostic to the existing same-session, maximum-two-corrections
loop under the original deadline. It does not silently downgrade readiness or
restart accounting operations. Unknown validation failures still stop the job.

The completion reference distinguishes generated partial files from readiness,
requires evidenced source coverage, and explains `needs_input`, `preparing` and
`unsupported`. The final/correction prompts route this distinction and explicitly
preserve blockers, checks and supported artifacts rather than laundering readiness.
No accounting contract or authority boundary was relaxed.

Regression tests exercise the real validator and feedback loop with scripted model
outputs: one/two successful corrections, exhaustion, preserved rejected candidate,
retained blockers/checks/artifacts/record references, no candidate-data disclosure,
and unrelated-error refusal. Full offline suite: 1,170 passed in 76.72 seconds;
focused tests: 42 passed; skill/context/schema checks passed. These are not proof
of live model compliance. The same 90-document consulting fixture verified intact.

The requested eight-job replay must use a new opaque tenant and frozen fixture,
with no external email, filing or payment. It must wait for the five unaffected
journeys to finish and both deployments to be idle before `scripts/deploy.sh`;
test remains Luna low, production remains Sol. The old evidence is not deleted.
