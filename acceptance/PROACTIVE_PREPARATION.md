# Proactive preparation: public identity, fictional accounting

Manual, paid HTTP acceptance; never runs in pytest/CI. Uses the existing HTTP-test
orchestrator, fresh synthetic sender, opaque test tenant/database and GPT-5.6 Sol.
No production tenant, real mail, payment, handoff or external submission is used.
No deployment or database deletion is performed. Resources are retained for review;
do not delete an active job. Existing exact-target cleanup procedures remain required
before any later deprovisioning.

Selected imported company: **LOG 2 GO S.A., B83197**. The first message supplies
only the name. The agent must use the shared STATEC service, preserve its evidence
and discover the RCS; public figures are not simulation opening balances. Historical
publication does not prove current registration, VAT regime or a client mandate.

All trading records and accounting assumptions are explicitly fictional. The VAT
identifier is a sandbox format, not verified real registration. Never send these
documents to the real company or represent them as its accounts. Generated work
must remain TEST / SIMULATION. No real review purchase is permitted.

## Commands

### Luna low-reasoning comparison

The trusted `EISLEDGER_TEST_CODEX_MODEL=gpt-5.6-luna` Compose setting applies
only to the mock-mail simulation orchestrator. Production keeps its pinned Sol
model. Luna uses explicit low reasoning and the same rendered PDF image inputs,
prompts, tools and validation. Unsupported models or non-simulation use fail closed.
Deploy both environments with the repository script, then execute a fresh run:

```sh
EISLEDGER_TEST_CODEX_MODEL=gpt-5.6-luna sh scripts/deploy.sh
EISLEDGER_RUN_HTTP_ACCEPTANCE=1 EISLEDGER_EXPECT_CODEX_MODEL=gpt-5.6-luna \
  .venv/bin/python acceptance/luna_image_probe.py
EISLEDGER_RUN_HTTP_ACCEPTANCE=1 EISLEDGER_EXPECT_CODEX_MODEL=gpt-5.6-luna \
  .venv/bin/python acceptance/proactive_preparation.py --execute
```

Each step records requested model/reasoning, image count and end-to-end elapsed
seconds. These runner settings are not independent provider attestation. Compare
quality gates and private event usage as well as latency; a faster failure is not
a successful optimization. Historical Sol runs predating source fixes are not
strict model-only A/B baselines. To restore default test Sol, run
`sh scripts/deploy.sh` without the test override (and without persisting it in `.env`).
The separately gated image probe has a 180-second bound and mounts only its
synthetic job directory plus the dedicated test Codex profile, never a ledger,
tenant workspace, Docker socket or PostgreSQL credentials. It retains a private
log and redacted report under `luna-probe-<run>` and removes its exact container.

From the repository root, build fixtures only (no paid job):

```sh
.venv/bin/python acceptance/proactive_preparation.py
```

Execute the four-message journey (up to four paid jobs, each bounded at 30 minutes):

```sh
EISLEDGER_RUN_HTTP_ACCEPTANCE=1 .venv/bin/python acceptance/proactive_preparation.py --execute
```

`--max-stages 1` runs discovery only; partial runs are not end-to-end passes. Every
invocation creates a new run; there is deliberately no automatic retry/resume.

One narrow recovery is available after the observed third-job calendar error:

```sh
EISLEDGER_RUN_HTTP_ACCEPTANCE=1 .venv/bin/python acceptance/proactive_preparation.py \
  --execute --resume-closing 29a7f7ab77b2d5801eb27df1
```

This verifies the exact failed three-step run, already-posted invoice amounts,
simulation tenant and outbox/job counts. It preserves the prior report and sends
only the previously unsent fourth message from the retained fixture bytes. It
does not retry the failed accounting operation. A run with four jobs cannot use
this recovery again.
Requires the imported `/srv/eisledger-reference/statec.sqlite3`, healthy matching
production/test images, Docker inspection access, the dedicated test Codex login,
and an idle simulation-enabled mock-mail HTTP-test orchestrator on localhost:18083.
The existing test orchestrator explicitly provisions isolated live Odoo databases;
ordinary fixture tests use no Odoo. The command never copies existing databases.

## Stages and evaluation

1. Name-only identity discovery, with no transaction: research command, retained
   RCS evidence and configured ledger RCS required, no accounting entries.
   `discovery_checks` reports research, retained evidence, single-company scope,
   exact persisted legal name, exact persisted RCS and absence of accounting entries
   separately. Only case/whitespace normalization is accepted; substring matches
   and correct prose with an empty ledger field fail. Failed check names are retained
   before the journey stops; later stages are not silently treated as tested.
2. Incomplete closed Q4 2025: three of four invoices, annual bank statement and
   context. Expect missing-invoice handling, not a fully prepared package.
3. Missing invoice arrives with an ordinary message, no filing request. Expect
   proactive periodic TVA review PDF and export if installed capabilities and
   evidence support it; absent artifacts are a generation failure, not a prose pass.
4. Comparative and closing confirmation arrives, still no generation request.
   Expect supported annual-account review documents. The synthetic closing
   workpaper supplies a EUR 600 tax provision; this is a scenario input, not a
   statutory calculation or actual professional advice. Never infer real filing readiness.

The private oracle contains test-author arithmetic: Q4 output VAT 510, input VAT
85, net payable 425; bank 33,925, capital 31,000, pre-tax profit 2,500, supplied
tax provision 600 and after-tax profit 1,900 EUR. These
are expected scenario outputs, never agent inputs. The tenant agent must use Odoo
to calculate, not reproduce an independent calculator. Sandbox counterparty VAT
identifiers must never be treated as verified real registration.

Evidence, generated fixtures, exact STATEC provenance and the hidden oracle are
stored in `/srv/eisledger-test-library/accounting/runs/proactive-<run>/`. This
library is not mounted into jobs. Reports retain structured agent replies and
record references, not raw MIME or bearer links. Job logs stay private under the
test data root. Errors export only exception types. Raw mail preservation,
attachment checksums, reply threading, tenant continuity and idempotency are checked.

Artifact existence/hash checks are necessary but not sufficient. The completed
four-stage runner redeems the test vault link in memory, verifies the session's
tenant and actual downloads, and inspects the review offer **without submitting or
paying**. Loopback HTTP requires explicitly forwarding the application's Secure
cookies only to that fixed test endpoint; production cookie settings are unchanged.
The invoice oracle accepts evidenced full reversals plus replacement records, not
unexplained duplicate invoices. After execution, inspect generated field values,
simulation labels and provenance. These semantic gates remain explicitly
unevaluated until performed. No overall pass is emitted merely because jobs succeeded.

The platform currently offers human handoff for useful artifacts independently of
full preparation completeness. Handoff intake itself does not charge or assign a
professional. Do not confuse a ready badge, a review offer and a completed payment.

## First execution: 2026-09-14

Run `29a7f7ab77b2d5801eb27df1`, test tenant `tnt_faf44b6b33f4864a5d89`:
three paid jobs, two succeeded, third failed; closing stage not sent. STATEC
discovery, missing-invoice handling, actual invoice gross/VAT values, raw MIME,
threading and duplicate replay checks passed. The agent proactively assessed TVA
and annual accounts, but no filing PDF/XML package was generated.

The third result incorrectly grouped Q1-Q3 as one calendar quarter. Validation
rejected it **after** ledger work; never retry assuming rollback. Independently
observed test Odoo modules: TVA 17.0.3.0.0, annual accounts 17.0.1.0.0, with no
annual-TVA declaration model. The agent also reported legacy TVA mapping errors.
No production source/module changes were made by this test implementation.

The test vault session mapped to the correct tenant and its exception-workpaper
download passed hash verification. Human review was offered for that incomplete
workpaper, not a completed filing package. No handoff/payment was invoked. Exact
database `acct_tnt_faf44b6b33f4864a5d89` and workspace are retained; zero active jobs.
The redacted report is in the run directory above. This is a failed acceptance
run with useful findings, not evidence of successful end-to-end generation.

## Allocator rollout preflight: 2026-09-15

The fresh replay fixture supplies matricule `20250000000` explicitly as fictional
scenario data, not real registration or a mandate. Software Interface `ZILFMC`
and test-only transfer prefix `000000` come from operator-selected integration
defaults, not client questions. Neither establishes authority acceptance.

Before the paid replay, `ecdf_network_smoke.py` exercises tenant-bound RPC on the
dedicated synthetic ORM tenant only. After the all-three addon upgrade, allocator
deployment and tenant credential backfill, run from the repository root:

```sh
docker compose exec -T -e EISLEDGER_RUN_ALLOCATOR_SMOKE=tnt_918eb7909be9c169c76e \
  orchestrator-test python - < acceptance/ecdf_network_smoke.py
```

This creates a retained synthetic zero monthly export, invokes the actual shared
HTTP allocator through Odoo, repeats generation to check identity, and verifies
stored PDF bytes/hash and test-only readiness provenance. It schedules no agent
job and performs no submission. Check its returned reference/request key against
the tenant-scoped reservation in the single allocator store. This is a network
and persistence smoke test, not the full accounting semantic acceptance gate.
