# Exact-reference replay and preparation-question diagnosis

## Result

Run `34f05caf2ed9bd0bd6959ddb`, tenant `tnt_aa50bfee559bc93e899e`, database
`acct_tnt_aa50bfee559bc93e899e`: four succeeded accounting jobs, twelve completed
Luna-low passes, **generation acceptance failed**. Exact document references and
the invoice amount/uniqueness oracle passed for all four invoices. Direct scoped
Odoo reads also showed all four posted and zero residual. Previous shortened
references did not recur. This single run is not proof of universal prevention.

Evidence: `/srv/eisledger-test-library/accounting/runs/proactive-34f05caf2ed9bd0bd6959ddb/evidence.json`.
Elapsed: 12:38:29–13:01:55 UTC, **23m26s**, versus 26m46s for the previous run.
Separate non-deterministic runs are not a controlled speed benchmark.

| Stage / job | Process | Reconcile | Verify | End-to-end |
|---|---:|---:|---:|---:|
| Discovery / `job_dac8693abcc64b5ea16a` | 72.420s | 36.688s | 51.832s | 237.372s |
| Incomplete / `job_5d62bbaf2b664855b85f` | 264.757s | 66.119s | 64.692s | 408.884s |
| Complete quarter / `job_4ab2c4eac1b148979eba` | 132.896s | 115.446s | 62.498s | 320.659s |
| Closing / `job_4f219710f86748c5a307` | 273.713s | 86.322s | 61.233s | 430.863s |

Discovery, raw MIME/attachment preservation, reply threading, Message-ID
idempotency and incomplete-quarter readiness checks passed. Vault redemption
mapped to the correct tenant with expected cookie security attributes, using the
loopback HTTP test gateway, not public HTTPS. No filing artifacts, downloads or
human-review offer were available; all three expected generation gates failed.
No handoff, payment or external submission was invoked. No overall semantic pass.

## Change tested

`src/eisledger/codex_workflow.py` appends one shared exact-document-identity
instruction to every pass. It preserves leading zeros, case, punctuation and full
prefixes; distinguishes source reference from Odoo sequence; requires source-based
character-for-character read-back; refuses guesses and replacement invoices merely
to correct a reference. `tests/test_codex_workflow.py` verifies propagation to all
three invocations and required instructions.

Full ordinary suite passed before replay; 69 focused tests passed. The replay image
was `sha256:8fdac3bb8dab18dd044c53b2f154ca4fdbc944960a8aa68b00f54c018a7bff7b`.
Command:

```sh
EISLEDGER_TEST_CODEX_MODEL=gpt-5.6-luna sh scripts/deploy.sh
EISLEDGER_RUN_HTTP_ACCEPTANCE=1 EISLEDGER_EXPECT_CODEX_MODEL=gpt-5.6-luna .venv/bin/python acceptance/proactive_preparation.py --execute
```

## Additional diagnosis and change — not tested by this replay

The complete-quarter reconciliation event log shows `pdftotext` reading archived
context containing “Exercise VAT assumptions: quarterly, accrual sales regime”.
Verification then read `res.company.l10n_lu_vat_filing_regime = unknown` and repeated
the regime question. Retrieval succeeded; an unset configuration value and prior
blocker were not reconciled with the supplied scenario evidence.

The closing final result explicitly states that synthetic quarterly assumptions
cannot establish actual filing status. That statement is true about actual status,
but the agent used it to block TEST / SIMULATION preparation. It similarly asked
for confirmation of supplied presentation assumptions and a EUR 600 tax provision.
The reported PCN mapping issue remains separately unclassified; no addon defect is
established by this report.

Per user clarification, an extra question is a **quality issue**, not an invented
fact or security violation. Failure to generate supported work is a separate
completion gate. The fixture expectations were not weakened or modified.

The newly amended verification prompt now requires checking retained sources for
the exact fact/effective period before repeating a question; inspecting supported
Odoo configuration operations; applying and reading back supported preparation
inputs; keeping historical declaration facts separate from current company regime;
and accepting explicit synthetic assumptions for test drafts without representing
them as real registration/authority. Remaining blockers must distinguish absence,
conflict/ambiguity and inability to apply a supplied fact, with evidence and reason.

70 focused tests passed after this additional change. These are instruction-contract
tests, not a live behavior guarantee. No second replay was silently started.
Recommended next behavioral cases: supplied regime, absent regime, conflicting
regimes, and historical regime differing from the current company setting.

## Resource boundaries

Fresh HTTP-test synthetic tenant on the existing Odoo instance; no production mail,
client database template, database upgrade, second Odoo, or second orchestrator.
Zero active jobs in production and test before the final coordinated deployment.
Database/workspace/evidence retained by this harness's review policy; nothing
deleted. Test remains Luna-low and production Sol. No commit or unrelated edits.
