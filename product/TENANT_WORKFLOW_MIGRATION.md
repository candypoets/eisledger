# Tenant event architecture — 2026-09-21

The current production path is:

```text
outer coordinator: verified intake, tenant claim, workspace and delivery
  Python tenant runner: prepare preserved evidence and trusted tenant context
    JS engine.runTenantJob (one tenant job lock)
      accounting loop: intake, originals, invoices/POS/payroll/bank and dependency replays
      atomic fixed point -> accounting.settled (once per run)
      vault loop: current unmatched findings and relevant native report/artifact preparation
        ledger work required -> accounting loop -> resume vault
      vault fixed point -> vault.settled
      outside both loops: correspondence.requested -> durable reply artifact
  outer coordinator: validate/pick up reply artifact and apply delivery policy
```

`packages/tenant-workflows/event_catalog.mjs` and its imported catalogs select
handlers by kind. The [current kind graph](../packages/tenant-workflows/README.md#kind-catalog)
includes independent payroll native-input, payslip, preparation and review-package
boundaries; POS route, record and reconciliation boundaries; and bank import
verification. There is no production nested payroll/POS workflow scheduler.

Events are immutable `{id, timestamp, kind, content, dependencies, tags}`. Broad
kind dependencies are fixed at creation. The read-only subscription view derives
only from those dependencies; parking cannot replace them. Creation-run tags remain
unchanged when old work resumes. Resolution outcomes carry current-run tags and
references to the old event and actual evidence, not merely the triggering wake.

Handlers enqueue successors and finalize/park/fail through the durable bucket API.
Successors and finalization commit atomically; outputs belong in successor content.
No returned-result registration or summary handler mediates completion. Claims,
reasons, attempts and diagnostic logs are bookkeeping. The tenant's pending, failed
and finalized buckets persist across emails. Bounded asynchronous execution waits
for in-flight handlers/operations; signal watermarks and atomic idle transitions
prevent lost notifications. Dispatch or handoff budgets leave execution incomplete.

Bank import records/verifies statement data, publishes a batch `payments.updated`
and never reconciles. Invoice/POS handlers query candidate payment data and own
matching. The vault emits one consolidated current unmatched-bank finding with
source/native references; historical findings remain but resolved entries do not
keep generating requests. Unmatched does not imply a missing invoice.

The vault prepares relevant requested/due/stale native artifacts, reusing stable
identities and ledger fingerprints. Ledger changes pass back through accounting
before affected publication. Native configuration/capability gaps fail visibly;
Odoo remains the calculation engine. The final correspondence handler directly
reads buckets, immutable tags, attempts and artifacts, persists a reply and finalizes.
It sends no mail. Its failures retry independently of finalized accounting, with
spam/no-reply policy preserved by the outer coordinator.

Legacy case/node records are projected once. Completed work becomes immutable
finalized admission/outcome events with original outputs in content, including
`document.classified.content.classification`. Missing intermediate inputs are not
invented. Existing mutation intents and native read-back/recovery guards remain.

This implementation is verified with temporary registries, mock adapters and
production-handler regression tests. It does not claim new live Odoo coverage,
deployment, external filing, payment or delivery. Historical probes below establish
only their explicitly recorded scope, not live validation of this new graph.

## Verification of this implementation

Offline verification on 2026-09-21:

- Runtime, production tenant-handler and shared workflow suites: 219 tests passed
  (`node --experimental-sqlite --test packages/workflow-runtime/test/*.test.mjs packages/tenant-workflows/*.test.mjs experiments/jev/workflows/*.test.mjs`).
- Python application suite: 1,188 tests passed (`uv run pytest -o addopts='' -q`).
  An extraction-warning compatibility projection regression discovered in the
  initial run was corrected before this final full pass.
- Agent-context validation and `git diff --check` passed.
- Additional historical branching/lab suites: 69 passed; two failed because the
  checkout lacks `experiments/jev/runs/mapping-frozen-v5/fixtures.json` and
  `experiments/jev/runs/branching-jev-live-v1/5-request.json`. No live runs were
  used to manufacture those recordings.

The production-handler regressions cover source-bound immutable dependencies,
atomic completion and crash recovery, bounded concurrency and intake at the idle
boundary, cross-email partial-payment resolution, decomposed payroll/POS stages,
bank import without reconciliation, current unmatched findings, stale report
refresh, finite vault/accounting handoff and independent correspondence retry.
The catalog currently contains 85 kinds; the linked kind graph above groups
conditional branches for readability.

Remaining validation limits: native RPCs and Codex delivery are mocked in these
checks. No new live Odoo/localization or external-delivery validation is claimed.
Unrecoverable or ambiguous native mutation outcomes remain explicit review
failures rather than being blindly retried. Report preparation requires an
explicit supported scope/native draft and installed native report capabilities;
unsupported configuration remains visible in account bookkeeping. No deployment,
merge, external filing or payment was performed.

---

# Historical migration record — 2026-09-19

The Python runner now invokes the persistent workflow engine before one Codex
correspondence invocation. This branch's former runner was a single broad Codex
accounting invocation; the earlier three-pass implementation described in the lab
research was not present here. No broad accounting invocation remains on the
`jev` or compatibility `codex` engine path.

## Actual call chain

```text
EisledgerService.process_job                 verified intake + one tenant job claim
  AgentRuntime.run                          local or isolated Docker worker
    agent_runner.run_job                    verifies tenant Odoo context
      tenant_workflow.run_workflow_job
        run_state_machine
          prepare_document_inputs           Poppler + Tesseract, preserved originals
          packages/tenant-workflows/run.mjs
            engine.runTenantJob
              mail-intake                   Jev semantic routing
              document-intake               classification / archive / readiness
              accounting_cases              shared invoice, POS, bank and payroll executors
              generated_artifacts           exact cached native payroll artifacts
              correspondenceSnapshot        all current tenant cases and blockers
        run_correspondence                  one read-only Codex CLI invocation
        retain correspondence draft         persistent audit, no delivery claim
      write existing result contract        engine-owned status and summary
  existing Vault refresh and outbound delivery
```

The registry is `/workspace/internal/workflows/registry.sqlite`. Document
classification belongs to the state machine in
`packages/tenant-workflows/document_intake.mjs`. Experimental imports re-export
the shipped implementation so the two paths cannot drift. Evidence extraction
and hashes, decisions, attempts, node states and case links remain queryable.

Live identity uses the verified Odoo company ID and Odoo `database.uuid`; mock
tenants use an explicitly mock ledger identity. The correspondent gets a snapshot
of current states, not stale successful outputs, and the original mail as
untrusted conversational context. Internal gaps never become client questions.
Only current blocked/review nodes with `owner: client` and a `request` supply
client requests. Older cases are included, not just this email's cases.

The complete persisted snapshot and correspondence instructions are supplied
directly to Codex; the snapshot path is provenance, not a request to open files.
Correspondence needs no shell, OCR, network or accounting tools.
The separate correspondence schema contains outcome, subject, body and addressed_requests.
The wrapper rejects omitted/invented request IDs, accounting fields in that output,
an explicit cannot_draft outcome, and a registry revision change during correspondence.
The engine owns the existing
version-2 accounting result contract. The orchestrator includes prior outbound
delivery states in later jobs; a recorded draft alone does not mean sent.

Spam without substantive accounting intent or attachments is retained without
outbound mail. Mixed messages and attachments enter accounting intake. Uncertain
mail routing and model failures remain internal review work and still produce a
correspondence snapshot. No provider failure silently invokes the old accountant.

## Coverage boundary

The 2026-09-20 coordinator connects the tested executors through
`packages/tenant-workflows/accounting_cases.mjs`. Implementations live in the
shared `accounting/` package; retained lab imports re-export that code. Supported
invoices are created, source-verified and posted according to the request. POS
sales, exceptional native operations and separate settlement paths are connected.
Bank statements run after sales/invoices, with a shared 32-row admission limit,
persistent movement identities and native reconciliation before Jev fallback.
Payroll uses current installed field/application contracts and fresh dependent
Odoo reads, then native preparation and exact cached artifact export. The existing
Python result builder now carries actual records, payroll cases/review packages
and exported artifacts into the existing verification, vault and delivery hooks.

This connects supported executors; it does not add every possible accounting
treatment. Multi-line invoice expansion, unsupported bank/FX shapes and dedicated
TVA/year-end preparation still expose internal review states. Explicit filing
requests cannot be completed merely because accompanying invoices were posted.
Payroll source semantics retain the narrow supported input contract; this is not
a universal payroll-document parser. Complete OCR is eligible without pretending
that visual verification occurred. Uncertain dates remain `undated` and visible
as unresolved; reviewed refiling is still needed.

Completed accounting nodes are reused. A blocked POS settlement can rebuild its
context without recreating the sale. Mutation intents/results are durable and
partial or uncertain executions with earlier mutations require reconciliation.
TODO: migrate these coarse execution guards to native per-operation recovery so
partially completed work can resume automatically after interruption or new
evidence. This coordinator does not claim automatic crash recovery or correction
of posted entries. The account/statement scopes and duplicate checks in the shared
executors remain authoritative.

The old accountant instructions are retained as execution guidance in
`agent_context/accounting-execution.md`. The active AGENTS.md and correspondence
skill describe only the final correspondence role. Odoo still owns all accounting
calculations and the workflow execution layer retains tenant-equivalent authority.
External filing/payment authority remains excluded.

## Configuration and rollout

- `EISLEDGER_AGENT_ENGINE=jev` selects this architecture. `codex` is a compatibility
  alias, not an alternative accountant. The deterministic test/intake stub remains.
- The worker image includes Node 22.12, `@typesafe-ai/sdk@0.6.0`, workflow-runtime
  and tenant-workflows. It does not ship experiment runs or local OCR packages.
- Set `EISLEDGER_HOST_TYPESAFE_KEY_FILE` to a host key file readable by UID 10001,
  mode 0400 or 0600. The worker gets a read-only file mount; the orchestrator job
  payload and audit never contain its content. The model adapter uses
  `EISLEDGER_TYPESAFE_KEY_FILE` inside the worker.
- Keep the existing dedicated Codex login/profile for correspondence. Do not mount
  Docker or PostgreSQL credentials into the worker.
- Deploy production and HTTP-test together with `sh scripts/deploy.sh`; this
  implementation work does not itself deploy either environment.

## Real validation

The coordinator payroll probes are retained under
`experiments/jev/runs/coordinator-payroll-v*`. The v9 run entered through the real
email manifest and Jev intake, created and verified the payroll records, finalized
the payslip in Odoo and exported the native PDF, DECSAL and RTS review artifacts.
It used 27 Jev calls and $0.033317424 reserved estimated spend (not billed cost).
All five incoming source archive-period decisions remained unresolved, so this
is accounting-executor success, not a fully closed email case. Earlier probes
retain extraction-environment, context-size, classification and provider failures;
none are silently counted as successful payroll executions. Disposable databases
were deleted; no deployment, external filing, payment or email delivery ran.

The v12 probe additionally passed the existing Python result schema and **live
Odoo payroll verifier**, then restarted the coordinator: **zero additional Jev
requests and zero Odoo writes**. The initial execution plus verification took
50.48 seconds, excluding provisioning and source extraction, with 27 Jev requests
and $0.033317424 reserved estimate. Correspondence was mocked, not a paid Sol run.
The v10 probe had exposed a real serialization mismatch: immutable payroll
packages use canonical ISO timestamps while unnormalized RPC snapshots used the
Odoo datetime encoding. `canonical_snapshot` now gives the payslip RPC snapshot
the exact immutable representation; the verifier still compares every field.
The v10 failed verification is retained and is not counted as a successful handoff.

Offline coordinator tests cover invoice posting and original attachment, a later
bank email using native reconciliation, restart without duplicate postings,
uncertain write quarantine, and body-only requests not inheriting historical
success. Native export tests check bytes, hashes, record ownership and immutable
file replay. These do not certify new live coverage for every POS or international
subcase; those executors retain their previously tested scope.

The following earlier evidence concerns the intake/correspondence migration,
before the accounting executors were connected:

`scripts/probe_tenant_workflow.py --live` exercised the actual Python `run_job`
entry point with real Poppler/Tesseract, real native Jev, and real Codex Sol.
Four synthetic PDF/image sources produced five persistent cases, five Jev calls
(routing plus four sources), and one Codex reply. The reply acknowledged document
receipt and review without claiming accounting entries or requesting invented
inputs. No Odoo write or email delivery ran. Retained evidence:
`experiments/jev/runs/tenant-architecture-live-01`.

The same probe passed through `DockerAgentRuntime` using the built
`eisledger-agent:jev-review` image, with five real Jev calls, four archived sources
and one real Codex reply, without correspondence tool calls. Retained evidence:
`experiments/jev/runs/tenant-architecture-docker-live-02`. No email was sent and
no Odoo write ran. The initial container probe (`docker-live-01`) exposed a
read-only shell access failure; it is not a successful correspondence result.
Supplying the full persisted state directly fixed that dependency, and an explicit
`cannot_draft` result now prevents delivery of a reported drafting failure.

The source-state/blocker and request-ID regression tests are offline tests; they
are additional to, not replacements for, the real model/OCR probe.
