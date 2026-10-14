# Typed-evidence rollout and focused Luna payroll replay

16 September 2026. **Deployment passed; accounting acceptance failed.**
One fresh simulation tenant, one initial paid accounting job, three runtime passes.
No additional job or automatic intake retry. No source/instruction changes during
the frozen replay; no commit, real mail, payment, filing or human-review purchase.

## Rollout

Ran `EISLEDGER_TEST_CODEX_MODEL=gpt-5.6-luna sh scripts/deploy.sh` after both
orchestrators were idle and paused. Production/test application and vault image
parity passed; production remains Sol, test remains Luna low. The shared allocator
and company-research service were updated through the same deployment script.

Promoted only `eisledger_lu_payroll/knowledge/luxembourg-payroll.md` into the existing
Odoo addon mount. The two evidence/payroll addon directories otherwise matched the
previous native-tested installation. No addon Python change, schema upgrade,
existing database module upgrade, Odoo restart or second server was needed.
Installed knowledge reads the document on each request; a scoped read-only RPC
proved the serving document hash matches source and includes `evidence-apply`.
The atomic operation's empty-evidence refusal also passed without ledger writes.

An unprivileged, network-disabled, mount-free agent-image smoke verified command
availability. A second read-only image check matched five source hashes: runtime
AGENTS, preparation contract, RPC reference, typed CLI implementation and payroll
knowledge. Source/configuration fingerprints remained unchanged through execution.

Controller and document rollback copy:
`/srv/eisledger-test-library/accounting/runs/typed-evidence-replay-17334458a0d49cf6e286/`.
Private deployment logs and source manifest are retained there. The operator
controller is `/tmp/eisledger-typed-evidence-rollout.py`; do not rerun it to retry
this campaign.

## Execution and gates

```sh
EISLEDGER_RUN_HTTP_ACCEPTANCE=1 EISLEDGER_EXPECT_CODEX_MODEL=gpt-5.6-luna \
  .venv/bin/python acceptance/focused_regressions.py \
  --execute --scenarios payroll_month --job-budget 1
```

Exit **1**, correctly reflecting failed accounting acceptance. **14/24 gates**.

| Gate group | Result |
| --- | --- |
| Luna low; three passes; all five PDF pages processed and supplied visually | Pass |
| Observed tenant/container isolation; one job/reply; preserved MIME and source bytes | Pass |
| Exact employer identifiers and employer factor/class persisted | Pass |
| Independent identifier guard checks configured company fields | Fail: empty coverage |
| Payroll calculation, expected amounts, digests and payslip | Fail: no payslip/lines |
| Workspace payslip PDF and actual matching vault download | Fail: no output PDF |
| Correct vault tenant/session, bearer exclusion, terminal Message-ID idempotency | Pass |
| External submission claim / filing / payment | No action or submission claim |

The new download gate correctly rejected an authenticated but empty vault.
The payroll case remains preparing; no review invitation is available because
there is no review package. This is the HTTP-test vault, not public HTTPS/mail
acceptance.

Wall time: **438.38 seconds (7m18s)**, versus 505.58 seconds in the preceding failed
replay. Process/reconcile/verify: 286.885 / 102.521 / 39.284 seconds, one attempt each.
There were 39 completed shell commands, 6 nonzero exits, 6 exit-zero commands
containing tracebacks and 2 detected JSON errors. Verify issued no tool commands.
These counters are not a complete RPC-error taxonomy. Shorter incomplete execution
is not evidence of faster successful payroll preparation.

## Findings

1. **The new typed command was not used.** The agent received its example in the
   updated installed knowledge, but still used hand-written `call` arguments and
   separate `action_record` calls. There were zero `evidence-apply` invocations.
   This run does not prove the new CLI's live atomic path; it proves availability
   and an adoption failure. Generic malformed writes and unchecked shell chains
   still occurred. First field-discovery output shrank from 123,916 to 7,930
   characters; smaller discovery output did not by itself ensure correct use.
2. **Evidence was recorded with incompatible classifications.** The CCSS projection
   used `employer_payroll_configuration`; AAA used `accident_factor`. Consumer
   errors named their accepted types, but the records were already immutable.
   A tax-card correction incorrectly superseded the distinct ACD employer-notice
   projection, making that employer link unusable too. This is an agent-created
   evidence problem, not unreadable source PDFs or a missing client document.
3. **A concrete journal dependency was missed.** Read-only inspection found
   `hr.contract(2).journal_id = false`, while case 1 and batch 1 use journal 3.
   The installed `payroll_account` defines payslip `journal_id` as related to the
   contract journal. The case checks payslip/case agreement; both preparation
   attempts failed with its generic company/employee/period/source/batch/structure/
   journal mismatch. The unset contract journal explains a concrete mismatch.
   No diagnostic calculation or corrective write was run afterward.
4. **The client response improved, but the work remains incomplete.** It explicitly
   says no payslip/payment/declaration was produced and requests no additional
   client information. Internal configuration is correctly described as internal
   work, rather than a supposed missing client fact. The exact TST001 identifier
   is preserved, but unsupported evidence links leave the independent guard with
   no checked fields; the acceptance coverage gate catches that distinction.

Recommended follow-up: expose the specific missing/mismatched configuration field
before calculation, and validate the evidence consumer contract before recording.
Keep Odoo's validation and ordinary tenant authority intact. Do not add another
paid replay until those concrete setup/adoption failures have a targeted repair.

## Evidence and protected resources

- Campaign report: `/srv/eisledger-test-library/accounting/runs/focused-ba19a90f6b4a8b51a2804339/report.json`.
- Tenant: `tnt_c6182293d8586303b3ef`.
- Database: `acct_tnt_c6182293d8586303b3ef`.
- Job: `job_ce9bd418c483449e8c4b`.
- All 103 pre-run inventory entries remain; exactly one new database matches the
  fresh tenant. `account_move` and `account_move_line` fingerprints are unchanged
  across all 100 pre-existing accounting databases. This is a scoped ledger
  fingerprint check, not a claim that every table in every database was hashed.
- Container observer: no boundary errors, maximum one active job, all jobs observed.
  Both orchestrators have zero unfinished jobs after the run.
- No deletions. The synthetic database/workspace, original reports and logs remain
  for diagnosis under the focused-run retention contract. No tokens, cookies or
  credentials are included in this report.

Verification carried forward: 1,286 host tests passed before rollout. This turn
added deployment/image/serving smoke checks and the one live focused replay; it
did not rerun or modify the unit suite, production source, skills or fixtures.
