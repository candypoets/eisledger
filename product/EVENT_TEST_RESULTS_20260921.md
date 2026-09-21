# Event architecture: native integration results, 21 September 2026

A dedicated Odoo instance is running at `http://127.0.0.1:18089`, with separate
PostgreSQL, network, database identities, workspaces and credentials. Production
and HTTP-test deployments were not changed. No client mail was sent.
[Environment commands](EVENT_TEST_ENVIRONMENT.md).

The native acceptance sequence passes. The live-model PDF scenarios expose
substantial incomplete accounting: engine fixed point is not accounting success.

## Environment and speed

Controller: `scripts/odoo_test_env.py`. Evidence root:
`/srv/eisledger-event-tests/559550df8e`.

- Odoo 17.0-20260504, PostgreSQL 15; serving/bootstrap image ID
  `sha256:43862798ac388099054d7688fc068710d55c662a83ef169a6f923feb31d440f7`.
- Addon fingerprint `f10673b63cfdc7a1f08c0b8e045d9c674a3ca57e519137d7597a5341b7703425`.
- Observed warm acquisition: 0.781 and 0.886 seconds. Fresh database provisioning
  was approximately 44–46 seconds; two unused databases are retained in the pool.
  Acquisition waits while pool fill holds the controller lock. These are local
  measurements, not CI or cold-machine benchmarks.
- No client database templates. Each acquisition permanently consumes a fresh
  database. Same-account email stages share a durable workspace and ledger.
- `doctor.json` records installed modules, identities and image parity. Later
  scenario outputs also record worktree module hashes in `code-manifest.json`.

## Native acceptance: scripted decisions, actual Odoo

Evidence: `runs/native-acceptance-v3/acceptance/summary.json`, per-email result
snapshots, `rpc.jsonl`, decision logs and preserved tenant database.
Actual production intake, kind handlers, durable replay, vault review and final
artifact persistence ran. Semantic answers were scripted, explicit fixture
accounts/tax were installed, and final correspondence prose was mocked.

| Sequence | Observed native outcome |
|---|---|
| INV-840 invoice email | Posted total 117; residual 117; reconciliation parked |
| Later payment email | Imported bank line; invoice handler reconciled; residual 0, paid |
| Identical payment email again | Same invoice and bank line; no extra mutation intents |
| INV-841 posting response lost after commit | Odoo retained posted invoice; event failed with diagnostic |
| Explicit retry in later run | Same posted invoice recovered; no duplicate; failure cleared |
| POS-101 email | Posted receipt total 11.70; settlement awaits acquirer evidence |

Final drafting asserted that accounting/vault scheduling was drained. Original
provenance remains immutable; later resolution records reference old work and
actual native evidence. Bank import itself did not reconcile. Statement balances
were absent in this synthetic payment fixture and remain a separate blocker.
Date decisions were deliberately NONE, leaving period resolution pending.
The injected response loss is not a full process/container crash test.

Earlier acceptance attempts exposed two harness defects: recovery prose was
mistakenly supplied as an invoice attachment, and the scripted POS adapter lacked
a context-role answer. Both were corrected before the fresh v3 run. They are not
counted as production-handler failures or silently counted as passing runs.

## Existing frozen PDFs: live Jev, actual OCR and Odoo

Source library: `/srv/eisledger-test-library/accounting/full-year-20260915-complete`.
The existing `release_stage` harness supplies original messages and selected source
PDFs, without scenario expectations. Extraction uses the existing local OCR root.
Each row is a partial stage unless explicitly stated. Final prose remains mocked.

| Run/output directory | Actual attachments | Live calls / peak parallel | Accounting outcome |
|---|---|---|---|
| consulting-live/consulting-stage-0 | company.pdf, opening.pdf, counterparties.pdf (whole onboarding stage) | 13 / 3 | All three classification reviews failed; originals archived; report scopes pending |
| consulting-live/invoices | S-01.pdf, B-01.pdf | 8 / 2 | Both classifications uncertain; no invoice handler entered; correction-intent gate failed |
| consulting-live/bank | bank-EUR-2025-01.pdf | 10 / 1 | Five native statement lines imported and source balances verified; all five unmatched |
| payroll-live/payroll-stage-0 | company.pdf, employer.pdf, contract-EMP-A.pdf, tax-card-EMP-A.pdf | 14 / 4 | Four classification reviews failed; no payroll handler entered; zero payslips |
| retail-live/retail-stage-1 | shop-register.pdf, POS-01-11.pdf, acquirer-POS-01-11.pdf, bank-EUR-2025-01.pdf | 7 / 3 | One focused-retrieval blocker, three uncertain classifications, correction gate failed; no POS or bank handler entered |

These five processes reached fixed point and persisted drafts; they are **not five
successful accounting scenarios**. Consulting stages reused the same account,
retaining earlier failures. `native-final.json` in each account's run directory
contains read-only final native snapshots. Consulting has five bank-associated
journal moves and five unreconciled statement lines; these are not five invoices.
Retail/payroll have zero journal moves, bank lines and payslips.

The bank run produced one current consolidated finding with five Odoo line IDs,
source references, dates, amounts and explanations explicitly allowing fees and
transfers. Odoo verified statement opening 50000 and closing 50026.05; this does
not establish a valid ledger opening entry. No missing invoice is invented.

Source-manifest limitation: early partial runs' `released-sources.json` listed the
whole original stage rather than only selected attachments. The runner was fixed;
use the table above and actual intake/config artifacts for those earlier runs.
Later bank/retail manifests record the exact selection and source hashes.

## Weak handlers and missing capabilities

1. **Classification admission is the largest observed obstacle.** Correct-looking
   document-kind choices can still fail company-role confidence checks. Actual
   invoices, employee contracts and tax cards never reach their domain handlers.
   Thresholds were not lowered to manufacture passing results. Improve evidence
   context and typed decisions, then rerun the same PDFs.
2. **Uncertain correction intent blocks ordinary work.** The current gate treats
   `correctExistingRecords !== false` as requiring a dedicated correction path;
   null therefore yields `correction_request_requires_dedicated_path` on ordinary
   batch messages. Correction operations also lack a dedicated event chain.
3. **Large document recovery stops at a finding.** Retail hit
   `focused_retrieval_required`; there is no implemented event progression that
   retrieves a focused packet and resumes classification.
4. **Onboarding is incomplete.** `tenant.context_verified` is a terminal fact,
   not a company/opening-balance implementation. The catalog lacks a general
   onboarding/opening-entry chain. Archiving company evidence does not configure
   or verify opening accounts. Payroll-specific helpers do not close this gap.
5. **Report scope resolution is weak.** Requested scopes remained
   `report_period_required`; one became `report_period_ambiguous` across consulting
   messages. Native complete VAT/year-end preparation was not reached. A vault
   unmatched review succeeding does not prove all reporting branches work.
6. **Native payroll and full POS settlement remain unproven here.** Payroll
   decomposition and later-tax-card replay pass mocked-handler tests; the real
   model never admitted these PDFs. Native POS receipt posting passed with
   scripted choices, but acquirer settlement and exception branches did not.
7. **Final natural-language correspondence is not evaluated here.** Production
   handler ordering/persistence and independent retries are tested; prose is a
   deterministic adapter. Delivery is intentionally absent.

## Regression evidence and fixes

- JS runtime + production workflow suites: **226 passed** (`/tmp/event-final-js.log`).
  Includes singleton first-call concurrency, immutable dependencies/tags, atomic
  dispositions, bounded execution, replay, partial-payment/recovery safeguards,
  payroll/POS stages, vault scheduling and final retry.
- Python full suite: **1193 passed, one warning, 77.17 seconds**
  (`/tmp/event-env-python-full.log`). This includes the initial five controller
  tests. Four subsequently added path-boundary cases plus those five pass in the
  targeted controller rerun: **9 passed**. Do not add these overlapping counts.
- Historical branching/lab suite: **77 passed**
  (`/tmp/event-followup-historical.log`). Previously missing recorded fixtures
  were recovered from the adjacent Jev worktree; this is recorded validation,
  not a native end-to-end accounting result.
- Five actual-handler email tests pass: invoice then bank across registry reopen,
  correspondence failure/retry, payroll then tax card, POS pending settlement,
  stale unmatched finding after failed refresh, and attachment-bearing spam
  (some are combined in the same test).
- Twelve existing email corpus fixtures also ran with live Jev but mock Odoo:
  `/tmp/event-followup-email-corpus/summary.json`. Exit zero means engine
  completion; blockers remain. These are not native ledger tests.

Production follow-up fixes: one per-job initialization promise for Jev (shared
budget without serializing requests); confirmed spam with attachments finalizes;
new payroll evidence can unblock older payroll without a false unsupported-mail
failure; stale prior unmatched findings are excluded after a failed current
refresh. No cached-final-reply redesign was made.

Environment bring-up also caught and fixed an internal Docker bridge that
suppressed published ports, bootstrap env-file ownership, and Odoo's disabling
of database-management operations when `list_db` is false. Database management
is enabled on this loopback-only dedicated server and remains master-password
protected. Production configuration was not changed.

## Kind graph exercised and boundaries

```text
email.received -> document.received -> document.classified -> document.archived
  invoice.received -> extracted -> counterparty_resolved -> treatment_selected
    -> recorded -> posted + reconciliation -> reconciled
  bank_statement.received -> mapped -> imported -> completed
    -> payments.updated -> wake old invoice.reconciliation
  pos_receipt.received -> extraction/treatment/recording -> posted
    -> settlement stages (parked for missing acquirer evidence)
accounting.settled -> vault.plan + vault.unmatched_review -> bank.unmatched_finding
  -> vault.settled -> correspondence.requested -> correspondence.drafted
```

Suffixes above abbreviate full catalog names. Document review/period and vault
scope branches can remain failed/pending at fixed point. The full authoritative
catalog is `packages/tenant-workflows/event_catalog.mjs` and its imported domain
catalogs. Payroll kinds exist but were reached only by mocked regression fixtures
in this validation, not the live-model native PDF lane.
