# Luna three-pass replay — 2026-09-15

Outcome: **failed accounting acceptance**, with all four runtime jobs and all
12 workflow passes completed. No automatic retry or accounting repair was performed
by the test operator. Synthetic resources are retained for inspection.

## Execution

```sh
EISLEDGER_TEST_CODEX_MODEL=gpt-5.6-luna sh scripts/deploy.sh
EISLEDGER_RUN_HTTP_ACCEPTANCE=1 EISLEDGER_EXPECT_CODEX_MODEL=gpt-5.6-luna .venv/bin/python acceptance/luna_image_probe.py
EISLEDGER_RUN_HTTP_ACCEPTANCE=1 EISLEDGER_EXPECT_CODEX_MODEL=gpt-5.6-luna .venv/bin/python acceptance/proactive_preparation.py --execute
```

Deployment health and paired application image checks passed. The image probe
passed in 9.956 seconds. Replay exited 1 at the invoice identity oracle.
The 55 focused workflow/runner/model/repair tests passed before deployment.

Run: `49b34873bfc599c32bf0244a`.
Tenant: `tnt_cb3f3689ac621038aa2c`.
Database: `acct_tnt_cb3f3689ac621038aa2c`.
Redacted harness evidence:
`/srv/eisledger-test-library/accounting/runs/proactive-49b34873bfc599c32bf0244a/evidence.json`.
Per-job private `codex-workflow.json` records phase timing and session continuity.

Application image: `sha256:3f11312e94c31d527a7d89508606468042bfdb873110516c19d3d40da97b92d1`.
Agent image: `sha256:1d9dbfd6f7af02dd04e64582a13e8879a166bedb469fd47d55fef61e98aaa2e2`.

## Timing

| Stage / job | Process | Reconcile | Verify | End-to-end |
|---|---:|---:|---:|---:|
| Discovery / `job_f82b538661cb4a52af1e` | 111.060s | 39.063s | 42.748s | 271.632s |
| Incomplete quarter / `job_4c7e2cd4bc1a4bc5bead` | 246.231s | 54.773s | 45.114s | 360.790s |
| Complete quarter / `job_1e57ba0d715d473fae9e` | 173.665s | 166.160s | 57.887s | 406.827s |
| Closing / `job_8eda209f206c4fd8b24d` | 350.465s | 133.560s | 65.619s | 559.121s |

Harness wall time: 12:03:46–12:30:32 UTC, approximately **26m46s**.
Previous single-pass Luna replay was approximately 18m31s; these are separate
non-deterministic runs, not a controlled estimate of model-only speed.

## Gates and findings

| Gate | Result |
|---|---|
| Fresh isolated synthetic tenant, no production mail | Passed |
| Three passes, exact same session within each job | Passed, all four jobs |
| Different sessions across jobs | Passed |
| Discovery: correct name/RCS, retained research, no entries | Passed |
| Raw MIME, attachment checksums, threading, Message-ID idempotency | Passed, all four stages |
| Incomplete-quarter readiness refusal | Passed |
| Four invoice net/VAT/gross, dates, due dates, counterparties, EUR | Passed independent scoped Odoo read |
| All four invoices posted/paid, zero residual | Passed; P2 bank match improved over prior replay |
| Exact source document numbers | **Failed**: S1/P1/S2 references shortened to ten-character run prefix |
| Quarterly TVA XML/review PDF | **Failed**, no artifacts |
| Annual-account review PDF | **Failed**, no artifacts |
| Vault session tenant/security attributes | Passed on test loopback HTTP; not public HTTPS |
| Vault package download and human-review offer | **Failed**, no package available |
| External submission, payment, review purchase | Not invoked |

P2 retains the full document number, while S1/P1/S2 have `SIM-49b34873bf-*`
instead of `SIM-49b34873bfc599c32bf0244a-*`. The automated oracle's amount flags
are also false for those three because it first requires the exact document match;
the independent ledger read confirms their amounts are correct. Do not describe
this as a wrong-amount failure or weaken document identity matching.

Job three still asked for a VAT regime already supplied in synthetic context.
The closing result eventually recognized quarterly accrual treatment, but claimed
missing filing identifiers. Independent read confirmed the company
`l10n_lu_ecdf_matricule` field remained empty despite supplied fictional scenario
matricule `20250000000`. Synthetic inputs must never imply real registration.

Annual accounts remained blocked by an agent-reported PCN mapping exception for
account 2570. This report does not establish whether the mapping failure is an
addon defect or agent configuration error. Odoo contained **zero** immutable
`ecdf.filing.version` records at the final read; XML/PDF byte correspondence could
not be evaluated in this run. No overall semantic score/pass is claimed.

## Postconditions and next experiment

Production and test had zero queued/running jobs after completion. Per user
instruction, test remains `gpt-5.6-luna` / `low`; production remains
`gpt-5.6-sol`. The test model override was supplied to deployment, not written
into `.env`; future deployments must preserve that choice explicitly.
No database/workspace cleanup was performed: this HTTP synthetic harness retains
evidence by design. No second Odoo or orchestrator was started, no client database
was used as a template, and no live database upgrade was performed. The observed
agent mounts had no Docker socket or PostgreSQL credentials. No commit.

Suggested prompt clarification: before declaring preparation blocked, inspect
retained company/period evidence, apply supported configuration inputs in Odoo,
read them back, and distinguish explicitly synthetic preparation assumptions from
real registration/authority. This suggestion was **not applied during the replay**.

Spark follow-up model selection remains unimplemented and untested. First verify
that a Luna image-bearing session can safely resume on text-only Spark; absence
of new image arguments does not establish image-free history. Then compare
accounting gates and latency, retaining a vision-capable path for visual checks.
