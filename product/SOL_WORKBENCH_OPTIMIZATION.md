# Solo Sol workbench optimization journal

## Objective and boundary

Persistent goal created 2026-10-01 without a token budget: implement and validate
a compact accounting workbench with one continuous gpt-6.1-sol operator; retain
Odoo ownership of all accounting calculations and artifacts, evidence, tenant
isolation, supported completion and durable recovery. Work only on worktree/goal.
No production deployment or real client database changes are authorized.

## Initial audit

- HEAD and main both equal `2b44ab1f3847f25e00c4d2b6c5ecd1a6a5d57ccc`.
  Worktree initially clean; no reconciliation, reset or stashing needed.
- Read root AGENTS.md and product/TEST_ORCHESTRATOR.md. Production/test image
  parity remains binding. Prefer disposable integration infrastructure so a new
  candidate image never requires a production deployment.
- Read JEV's working-tree product/JEV_LIMITATIONS_NEWSLETTER.md, automatic report
  scope implementation/tests, vault settlement, source provenance, operator
  interface, usage summarizer and comparator. JEV has unrelated dirty work;
  it is a read-only reference and must remain untouched.
- Historical 7,520,961 hybrid versus 5,704,974 Sol input is confounded by starting
  state and model. Later JEV matched campaign records 1,523.36 versus 2,832.15
  processing seconds and 6,539,486 versus 10,552,370 aggregate input, with hybrid
  incomplete (15 versus 18 reconciliations; missing Q2 artifacts). Neither is a
  valid gain. Native semantic verification remains outstanding in that journal.
- Current runtime already resumes one private tenant session, preserves uncertain
  RPC receipts and source-copy handles, validates final results and exports native
  artifacts. It always schedules process/reconcile/verify plus up to two repairs.
  Current default model is gpt-5.6-sol; benchmark must explicitly pin gpt-6.1-sol
  and identical effort for both routes.

## Implementation plan (written before architectural changes)

1. Preserve the current three-pass route as a test-only matched baseline. Add a
   single accounting pass and at most one targeted validation continuation through
   the same runtime/tenant boundary. Keep fail-closed session, timeout, provider
   rejection and receipt behavior; no blind accounting retries.
2. Add inspect/apply/settle/status to the existing Odoo tool boundary. Inspect
   bounded manifests, exact source/field selections, relevant native records and
   ranked history candidates without deciding treatment. Keep complete evidence
   outside the working projection.
3. Apply declarative, source-bound batches with stable idempotency keys and
   durable pre-dispatch receipts. Validate batches before mutation; native
   readback and evidence links complete each receipt. Uncertain dispatch/readback
   blocks that key pending explicit recovery; preserve unaffected operations.
4. Settle derives scopes from posted activity, native VAT configuration and
   native fiscal boundaries, preserving exceptional established periods. Ensure
   one editable draft per scope, recompute only on changed ledger/configuration
   inputs, export native artifacts, retain readiness and precise owner blockers.
   No event graph, decision scheduler, delegated micro-decisions or second
   privileged accounting service.
5. Add focused tests for source selection, tenant checks, idempotency/recovery,
   native report scope boundaries, fingerprint changes and settlement fixed
   points; end-to-end disposable tests exercise invoice/bank/report completion.

## Matched benchmark plan

- Freeze baseline at 2b44ab1 and record candidate commit, model, reasoning effort,
  CLI/image/runtime versions and cache conditions. Use identical synthetic sources
  and company configuration, fresh disposable ledgers provisioned independently
  from the same empty initialization (never a client DB template).
- Case: supported ordinary sales/purchases across two VAT quarters and financial
  years, corresponding bank entries, an explicit ambiguous source, and required
  periodic VAT/annual accounts PDFs/XML/snapshots/validation evidence. Include
  precise expected records, reconciliation links and owner exceptions, without
  independently calculating accounting outputs.
- Retain pre/post native readbacks, configuration and input hashes, source-bound
  mutation receipts, artifact hashes/content/period checks, final exception owners
  and supported-work coverage. Completion is an acceptance gate before performance
  comparison, not merely job success or document-count equality.
- Measure end-to-end wall time and phase time; Sol input/cached/uncached/output
  using maxima per thread across cumulative receipts, then totals across distinct
  threads. Missing completed usage is unknown. Count tool/shell/RPC calls and
  bytes, completed records/reconciliations, drafts and delivered artifacts.
- Iterate from measured repeated reads, context growth, Odoo navigation, broad
  prompts and redundant passes. Record every failed/incomplete approach, exact
  evidence and executable recovery action. Do not claim gains from mock timings,
  fewer calls, narrower artifact coverage or unsupported work.

## Milestones and current checkpoint

Initial plan complete. Next: establish disposable execution capabilities, then
implement the runtime/workbench contracts and focused recovery regressions. Goal
remains active; no completed performance experiment yet.

### Runtime milestone — 2026-10-01

Implemented one continuous accounting pass and at most one targeted validation
continuation; retained private session isolation, rejection-only provider retries,
uncertain-call feedback and the original workflow deadline. Trusted mock-mail
simulation can select the three-pass baseline. Model default now gpt-6.1-sol;
matching medium/low acceptance profiles are explicitly supported. No deployment.
Focused runtime/model regression: 78 passed. This is policy verification, not a
measured accounting performance gain. A first shell attempt used unavailable
`python`; no edit occurred, corrected to python3, dependencies installed locally.

Native workbench design refinement: reuse ordinary Odoo ORM methods under the
same tenant agent identity. Store operation keys, source hashes, native readbacks
and draft fingerprints inside the existing eCDF base addon. Native transactional
receipts allow readback after a lost RPC response; no separately privileged
service or operation allowlist. CLI remains the credential/source/export boundary.
