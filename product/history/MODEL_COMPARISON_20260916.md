# Same payroll job: Luna low / Luna max / Sol low

Authorized budget: exactly three fresh simulation jobs; sequential model switches
on the existing HTTP-test orchestrator, one fixed harness and identical source
documents/body. No external mail, filing, payment, client-database template, new
Odoo server or deletion. Production keeps its original Sol profile.

Command:

```sh
EISLEDGER_RUN_MODEL_COMPARISON=1 EISLEDGER_RUN_HTTP_ACCEPTANCE=1 \
  .venv/bin/python -u acceptance/model_comparison.py --execute
```

Aggregate evidence:
`/srv/eisledger-test-library/accounting/runs/model-comparison-60ca803c759e625bd01eaf1e/report.json`.
The controller retains fixture/source hashes, image IDs, per-case reports, gate
results, timings and raw reported usage counters. Those counters are not a billed
cost estimate. One sample per profile is not a statistical model ranking.

## Readiness and rollout

- 1,329 host tests passed; agent-context validation and diff checks passed.
- Native evidence/payroll suite: 91 tests, 0 failed, 0 errors, using only nominated
  synthetic `acct_tnt_918eb7909be9c169c76e`; no accounting jobs on that tenant.
- Native proof: `runs/evidence-application-1537773bf84181d6c72b/report.json`;
  detailed log: `runs/allocator-orm-a31813fdfa40a38afd36/orm.private.log`.
- Controlled addon rollout and paired image deployment passed; source/image hash
  checks and read-only consumer-contract discovery passed. All 104 pre-rollout
  database entries and 101 ledger fingerprints remained unchanged.
- Rollout evidence: `runs/comparison-rollout-a319e98f6b47f0e4075c/report.json`.
  Previous addon directories are recoverable at
  `/root/odoo-docker/backups/comparison-a319e98f6b47f0e4075c`.

## Completed results

| Profile | Existing gates | Job wall time | Additional semantic inspection |
| --- | --- | --- | --- |
| Luna low | 24/24 | 425.34 s | Incorrect supplied hours: 184 instead of 173 |
| Luna max | Not reached: runtime timeout | 1,801.02 s | Same 184-versus-173 hours error; partial monetary checks pass |
| Sol low | 24/24 | 832.54 s | Correct supplied hours: 173 in Odoo and payslip PDF |

Luna low: `tnt_e2a5489b756ff73a334a`, `acct_tnt_e2a5489b756ff73a334a`,
`job_3844b31a250d471d907f`; focused evidence `focused-2636b93ef19fdc3cb3f0fecf`.
Passes 236.133 / 95.555 / 83.542 s, no correction pass or capacity retry;
40 commands, two nonzero exits and one masked traceback. It used the new evidence
contract/application tools and reviewed the failed-call receipts.

Important: 24/24 is **not full semantic success**. The fixture explicitly supplies
173 paid and theoretical hours. Read-only follow-up found `lu_paid_hours=0` and
`lu_theoretical_hours=0`, with all three effective-hour fields equal to 184. The
generated payslip prints 184. Source `lu_engine._lu_effective_hours` uses calendar
hours when explicit fields are unset, so this is an unapplied supplied input, not
a PDF byte/export error. Monetary golden values pass, including net EUR 3,085.88.
The existing evaluator lacks an hours gate. The original harness is kept frozen
for all three runs; this supplemental check must be applied equally to each.

Luna max: `tnt_3caa4b45e32297714b70`, `acct_tnt_3caa4b45e32297714b70`,
`job_aa93b502af294444ac5e`; focused evidence `focused-5e61cb384a26f42715f512d3`.
The process/reconcile phases took 1,455.446 / 222.564 seconds. Verification started
but the runtime's 30-minute deadline stopped the job. Completed commands by phase:
284 / 34 / 10, including 19 nonzero exits in the first phase. No capacity retry
was observed. A payslip exists in Odoo, and all five checked monetary golden
values match; both explicit hours inputs remain zero, producing effective hours
of 184. The generated PDF was not exported to the workspace before timeout.
This is a failed end-to-end job, not a passed payroll case.

The original controller stopped safely because its wait deadline preceded runtime
settlement by roughly one second. It did not deploy over an active agent. After
the control-store job was terminal and its container absent, a guarded manual
continuation launched only the remaining authorized Sol-low job. Neither Luna
job was retried. The original report is preserved byte-for-byte; continuation
evidence is at
`runs/model-comparison-60ca803c759e625bd01eaf1e/sol-continuation/report.json`.
Future harness work should allow a bounded runtime-finalization margin without
increasing the paid-job retry budget.

Sol low: `tnt_2dc1e422f286147a87d7`, `acct_tnt_2dc1e422f286147a87d7`,
`job_630c892a6128443583dd`; focused evidence `focused-8c7f494bc665a87f1a6eae87`.
Passes 362.207 / 241.950 / 218.799 seconds, each one attempt;
51 commands, six nonzero exits, one JSON error and no masked traceback.
All 24 original gates passed, including exact identifiers, five monetary golden
values, source preservation, one reply/job, vault retrieval of the matching
payslip PDF and duplicate-message idempotency. Supplemental read-only checks
confirm both supplied effective-hours fields equal 173 and the exported PDF
prints 173. Sol was about twice as slow as Luna low on this one case, but was
the only profile to complete with the supplied hours correctly applied.

The same supplemental audit was applied to all three completed/failed tenants.
Evidence: `runs/model-comparison-60ca803c759e625bd01eaf1e/sol-continuation/supplemental-hours.json`.
This does not rewrite or silently change the original gate results. Luna low's
green original report must not be interpreted as full semantic success.

## Final boundaries and retained resources

- The continuation finished successfully. Exactly three paid jobs were launched,
  one on each fresh opaque tenant, without retrying either Luna job. Each tenant
  has exactly one job; no job or agent container remains active.
- Email-body and all five PDF attachment hashes are identical across profiles.
  The source manifest stayed frozen. Application and agent image hashes stayed
  identical through the profile switches and final paired deployment.
- HTTP-test configuration is restored to **Luna low**; production retains its
  original Sol profile. No model switch changed production's model/effort.
- All 104 pre-run database inventory entries remain present; fingerprints of
  `account_move` and `account_move_line` in all 101 applicable protected databases
  are unchanged. This is a scoped ledger fingerprint check, not a claim that
  every internal Odoo table was byte-identical.
- The only new databases are the three exact `acct_tnt_...` names listed above.
  Test databases, workspaces and evidence are retained for diagnosis; nothing
  was deleted. No external email, submission or payment was performed.
- Original aggregate report remains byte-for-byte unchanged. The completed
  continuation report is the authoritative combined outcome; its `finished`
  status means the comparison and restoration finished, not that all models passed.

Frozen image IDs:

```text
application sha256:9a280fd73501eb4d2d9b3e05fff537d2c1ef3d03cfdc9fe3a67e4a9f654cff14
agent       sha256:176761e570c4f1c57bd2351c0eb4a222a4d5766769e3a21df3a27b739a30dd73
```

Recommended next harness change: compare every explicitly supplied payroll input
with its effective Odoo value and printed output, starting with paid/theoretical
hours. More reasoning alone did not fix this omission. Preserve generality by
checking source-to-ledger facts rather than hard-coding a model-specific prompt.
Reported resumed-session token counters may be cumulative; do not sum them to
infer billed cost. This single case establishes neither broad model superiority
nor a cost ranking.

## Source changes for this comparison

- Guarded operator-only profiles in `src/eisledger/agent_runner.py`, forwarding in
  `runtime.py`, test-only Compose reasoning variable. No production default change.
- `acceptance/focused_regressions.py` and `proactive_preparation.py`: exact profile
  checks and input fingerprints; same accounting gates.
- New `acceptance/model_comparison.py`: opt-in three-job controller, source/image
  parity, idle switches, protected-ledger checks and Luna-low restoration.
- `acceptance/FOCUSED_REGRESSIONS.md`; model/focused regression tests and new
  `tests/test_model_comparison.py`. No commit; unrelated changes preserved.

OpenAI Docs was used to check the explicitly requested model/effort options.
The official [Luna model page](https://developers.openai.com/api/docs/models/gpt-5.6-luna)
lists `low` and `max`; installed Codex 0.147.0 also accepted the max setting in a
network-disabled, credential-free configuration parse before paid execution.
