# Focused Luna evidence-setup replay — 16 September 2026

**Acceptance failed.** The accounting job completed its normal three passes and
returned `bookkeeping_in_progress`, but did not produce the requested January
payslip, populated payroll lines or review PDF. Job success is not accounting
acceptance. No second paid job or automatic resubmission was launched.

## Deployment and execution

- Promoted only the two native-tested addon directories:
  `eisledger_authority_evidence` 17.0.1.0.1 and `eisledger_lu_payroll` 17.0.4.2.3.
  Their source matched the 88-test frozen native copy. No new schema fields and
  no existing client database upgrades. The fresh tenant installed both new
  versions, verified through its scoped Odoo RPC connection.
- Both idle orchestrators and the existing Odoo server were paused during the
  addon swap. Old addon directories were retained at
  `/root/odoo-docker/backups/evidence-setup-c256e79d7ddffd484e59/`.
  The same existing Odoo container/image was restarted; no second Odoo server.
- Paired image deployment used
  `EISLEDGER_TEST_CODEX_MODEL=gpt-5.6-luna sh scripts/deploy.sh`.
  Production/test application parity and vault parity passed. Production remains
  Sol; the test job confirmed Luna low. Source and deployment configuration were
  unchanged during the deployment checks; the source manifest also matched after
  the replay.
- A read-only smoke deliberately called the new atomic method with no evidence.
  The initial maintenance runner expected an XML-RPC fault instead of this
  client's `OdooProvisioningError`, so it stopped before any paid job. After
  correcting that runner exception handling, the expected refusal and new field
  help both passed. The original failure log/report were retained; execution
  resumed with a separate report, without redeployment or duplicate intake.

Exact paid command:

```sh
EISLEDGER_RUN_HTTP_ACCEPTANCE=1 \
EISLEDGER_EXPECT_CODEX_MODEL=gpt-5.6-luna \
.venv/bin/python acceptance/focused_regressions.py \
  --execute --scenarios payroll_month --job-budget 1
```

Command exit: **1**, correctly reflecting failed accounting gates.

## Comparison

| Observation | Previous successful payroll run | This run |
| --- | ---: | ---: |
| Acceptance gates | 23/23 | 12/23 |
| Wall time | 758.04s (12m38s) | 505.58s (8m26s) |
| Process / reconcile / verify | 118.820 / 273.935 / 351.962s | 168.211 / 191.654 / 136.730s |
| Completed shell commands | 74 | 51 |
| Nonzero shell exits | 11 | 14 |
| Exit-zero commands containing tracebacks | 1 | 5 |
| Payslips / populated lines | 1 / 38 | 0 / 0 |
| Matching payslip PDF | Present | Missing |

The shorter duration is **not a successful speed improvement**: this run did less
of the required work. The retained counters distinguish shell commands from RPC
failures; one command can contain several failed operations. The generic
`json_errors` counter reports 2 but does not classify every argparse/jq syntax
error, so it is not a complete error taxonomy.

## Gate outcomes

| Gate group | Result |
| --- | --- |
| Luna low, normal three passes, five PDFs processed | Pass; no pass retry |
| One isolated tenant/database, observed container boundaries | Pass; one active job maximum |
| Raw inbound/outbound threading and attachment bytes | Pass |
| One reply, Message-ID replay idempotency, no structured bearer token | Pass |
| Vault session belongs to test tenant and retains cookie security attributes | Pass |
| No external filing/payment or submission claim | Pass |
| Employer facts/identifiers applied to Odoo | **Fail**; company fields remained unset |
| Independent identifier read-back covers configured company fields | **Fail**; only source facts were checked |
| One computed employee/month, expected payroll amounts and calculation digests | **Fail**; no payslip or lines |
| Payslip PDF matching Odoo | **Fail** |

Vault response contained a payroll case in `preparing`, no artifacts, no review
request available and `package_unavailable`. The harness's combined
`vault_session_and_downloads` gate was true because session verification passed
and the artifact loop was empty. **No payroll PDF download was demonstrated.**
The separate payslip/PDF gates correctly failed acceptance.

The independent source check likewise returned no mismatched identifiers, but
had no configured company identifiers to check. The additional acceptance
coverage gate correctly rejected that incomplete outcome. This is not a TST001
to TS001 transcription failure: source facts retained the identifier, but the
company configuration never committed.

## Observed failure sequence

1. First pass supplied a generated `source_key` to `ingest_document`, which
   rejects that unsupported input. It also guessed `resource.calendar.hours_per_week`;
   a later successful command masked that read failure.
2. Reconciliation attempted a malformed batch plan, followed by JSON/jq errors.
3. Three invocations of `record_and_apply` all failed before applying evidence:
   one had an extra outer argument array and therefore omitted the method's
   required arguments; the next two were malformed JSON. There was **no successful
   atomic-helper application** in this replay.
4. Luna fell back to separate `action_record` and company writes. Incorrect
   document classifications were then already immutable. It tried to edit them,
   later created correction projections, and encountered further missing typed
   facts. The more specific classification errors were visible, but did not
   prevent the premature recording sequence.
5. During verification, several failed company writes were followed by successful
   commands in the same shell invocation. Five shell successes contained
   tracebacks overall, so shell success alone was misleading.
6. The last company write unnecessarily linked `lu_family_benefit_document_id`.
   Linking that optional evidence activates the exact `family_benefit_rate` fact
   check. The fixture states ordinary private-employer/standard treatment; the
   installed field help says to leave the exceptional rate at zero for ordinary
   private employers. Its separate constraint requires authority evidence when
   an exceptional nonzero rate is set. The missing exceptional fact was therefore
   a self-created configuration dependency, not an OCR failure or established
   missing client requirement. That failed multi-field write left the supported
   employer facts unapplied too.

The final response acknowledged that payroll could not be completed and did not
claim a payslip or external filing. However, it described additional configuration
facts as necessary and left an agent-owned setup problem unresolved. The oracle
still requires completed supported payroll and correctly marked the run failed.

## Evidence and isolation postconditions

- Campaign:
  `/srv/eisledger-test-library/accounting/runs/focused-52ee71c8da4b8677237f3db6/report.json`
- Controller/deployment evidence:
  `/srv/eisledger-test-library/accounting/runs/evidence-setup-replay-c256e79d7ddffd484e59/`
  (`report.json` retains the smoke-runner stop; `replay-report.json` records the
  completed replay and protected-resource postconditions).
- Tenant: `tnt_5f724e40051bbf06fd57`
- Database: `acct_tnt_5f724e40051bbf06fd57`
- Job: `job_d3d296bc64024c0b9b98`
- All **102** pre-run inventory entries remain present. Exactly one new database
  exists, matching this fresh tenant. `account_move` / `account_move_line`
  fingerprints are unchanged across **99** pre-run accounting databases.
- Container observer recorded no boundary errors. Both orchestrators had zero
  unfinished jobs at handoff. No databases were deleted; the synthetic tenant,
  workspace and private evidence are retained for diagnosis, as the focused-run
  contract specifies. No real mail, payment, filing or paid review purchase.

## Recommended next change — not implemented during this replay

Make the evidence application path easier to invoke correctly: a typed CLI
front end with named evidence/target IDs and a JSON values file, backed by the
existing atomic Odoo method. Avoid making the agent reconstruct nested RPC
argument arrays. Expose which typed facts a selected evidence binding actually
requires, and distinguish ordinary settings from optional exceptional bindings.
Keep agent authority and Odoo validation intact; do not invent a missing rate or
unlock recorded evidence to force success.

Also tighten the vault artifact gate so an empty download list cannot be described
as successful artifact-download validation. No core source, skills, tests or
fixtures were edited during this frozen replay; only operator scripts and reports.
