# GrandRoute efficiency plan — 2026-10-03

The text mutation interface was adopted, but it did not meet the speed objective.
The next iteration must remove repeated accounting assembly and context from the
whole workflow. Sol remains the single accountant; Odoo owns all calculations.

## Measured starting point

Campaign `runtime/goal-workloads-1bfc96e16f8d146d`, frozen candidate `f7ca4d0`,
three original emails, same source/configuration/starting-state checks and medium
effort on both routes:

| Observation | Candidate |
| --- | ---: |
| Processing elapsed | 2,693.154s / 44m 53s |
| Thread-max input tokens | 14,734,883 |
| Cached / uncached input | 14,272,128 / 462,755 |
| Output tokens | 69,402 |
| Completed model tool calls in native traces | 100 |
| Shell command items | 327 |
| Text `work` invocations | 28 |
| Python request writers detected | 0 |
| Recorded tool round-trip interval union | 201.336s |
| Recorded compaction | 0 |
| Largest observed request | 240,241 input tokens |

Native task windows total 2,639.896s, with 2,438.560s outside recorded tool and
compaction intervals. This remainder includes generation, queueing, serialization
and input handling; it is **not measured reasoning time**. Reducing Odoo latency
alone cannot explain or eliminate most elapsed time.

The operator still authored an 18.4KB source-audit command and 15.6KB result
command in email2, then 23.7KB source decisions and a 16.3KB review/reply/result
assembly block in email3. It made 54 native-record command items, 35 public-help
items and 46 source-selection items across those two emails. These categories
overlap and their bytes are not model-token attribution. Total returned command
output across the case was 814,934 bytes. Six `work` attempts failed locally on
syntax/source/readback shape, and one reused an already retained output directory.
No local rejection dispatched a ledger mutation or launched another classifier.

Execution returned, but completion equivalence is not established: native state
has 12 posted invoices, 20 bank rows, 16 marked reconciled, 12 bank-to-invoice
graphs, 17 native partial links and four open bank rows. Five report drafts have
no immutable filing versions/artifacts. The affected Q1 draft is absent from final
scope registration; other native preparation/configuration gaps remain. Source
and semantic audit flags require adjudication, including the legitimate contract
without an invoice reference. Do not invent a reference to satisfy a count gate.

Reference final email timed out; reference input usage is incomplete. Its total
111m 38s is **not** a valid denominator for a savings claim. Earlier completed
runs also cannot establish this interface's isolated effect.

## Priority 1 — one retained decision record, no audit/result JSON authoring

Extend the existing helper, not its authority. Let Sol record compact explicit
document decisions, actual page review, source selections, scope assessments,
checks and owner-tagged exceptions through text commands. Keep arbitrary
accounting explanation and disagreements as operator-authored prose. The helper
owns inventories, selected receipt links, archive paths/hashes and JSON envelopes.

Reuse `audit_template`, `template_plan`, `source_audit`, `result_scaffold` and
`result_compose`. Maintain one job-specific durable decision record; later changes
are explicit deltas against its pinned hash. Write each treatment, comparison,
question and blocker once. Link that record from audit, scope and correspondence
rather than copying it into all three. A client reply is authored as ordinary
text; the helper assembles the full validated result from the selected native
settlement and explicit decisions. No giant history snapshot or extra model pass.

The completion helper must enumerate **every** affected native draft. Require an
explicit disposition for each source/scope; leave unperformed checks unknown.
Retain native blocker provenance and exceptions by owner. Never convert an
internal configuration/capability gap into a client question, silently omit an
unregistered draft, declare unread pages reviewed, or generate passing checks.
Use existing native-reference and artifact-selection expansion; Sol does not
retype native IDs, totals, hashes, version metadata or source excerpts.

This is first because the largest authored blocks survived the mutation-CLI fix.
Validate it offline against the retained GrandRoute judgments/evidence first,
without replaying mutations or treating the old judgments as an accounting oracle.

## Priority 2 — source selections that need no character arithmetic

Expose existing source-token handles directly through `work --copy FIELD HANDLE`.
For multi-token literals, exact inspection issues hash-bound handles for actual
selected occurrences. The helper locates/validates offsets; Sol selects the
occurrence. Preserve all ambiguous alternatives, source page/channel/hash and
exact literal bytes. Never trim, normalize, synthesize an identifier, or silently
choose among duplicate occurrences. Existing line/span selection remains available
for precise advanced work, but the ordinary path no longer asks Sol to count
spaces. Never substitute a whole bank row for a selected identifier.

Make local validation errors identify the command/key, supported selector syntax
and unused correction path. Distinguish a proven zero-RPC rejection from native
rollback and uncertain outcome; the latter still require native status/readback.
No automatic repair permutations, blind retries or second classifier.

## Priority 3 — bounded task inspection and compact native deltas

Expose ranked partner/account/tax candidates, exact native fields and current
receipt outputs with ordinary CLI flags. Sol should not assemble query JSON or
start with an entire chart of accounts, tax catalog or contract collection.
Reuse JEV's native candidate context, source provenance and relationship guards.

Keep full evidence privately. Default mutation/status responses carry the actual
native IDs, changed outputs, source/receipt references and blockers, not repeated
envelopes, narratives and unchanged inputs. Exact saved-field/source inspection
remains available; truncation/unknown coverage is always visible.

Reuse previously retained readbacks when they answer the question. A historical
observation is not fresh readiness proof: configuration changes and uncertain
native outcomes invalidate the relevant assumptions. Native settlement still
compares fresh ledger/configuration fingerprints and owns period selection,
calculation, report generation and fixed-point reuse. No opaque cache or assumed
absence can skip supported work.

Batch already-decided independent inputs. Add explicit related-record selections
through the existing recipe compiler where that removes a genuine ID-discovery
round trip; never infer parties or treatments. Do this after priorities1–2, not
as a call-count optimization in isolation.

## Validation and experiment sequence

1. Implement priority1 through current adapters/helpers. Prove full audit/result
   equivalence, source/hash/staleness guards, explicit review/check ownership,
   all-scope registration and durable uncertain outcomes in temporary tests.
2. Implement priority2 and bounded inspection/delta defaults. Test multiline
   invoices/credits, journal children, bank/payroll/report inputs, duplicate
   source literals, changed sources/configuration and unsupported native shapes.
   Run focused regressions and explicit disposable Odoo integration; no client DB
   or production deployment. Keep supported readbacks/artifacts and native gaps.
3. Freeze one candidate and replay **GrandRoute only** against a completed
   reference at the same effort. Check identical original source bytes, fresh
   starting Odoo state, configuration, effective clock/native versions, required
   artifacts and supported outcomes. Both routes must satisfy the outcome/evidence
   gates before comparing speed. Do not use the timed-out reference or trade
   completion for an attractive time. If a reference remains incomplete, retain
   exact evidence and report the comparison as ineligible.
4. Audit each stage before further changes: schema repairs, selector failures,
   broad reads, command/result bytes, phase timings and thread maxima. Expand
   timing instrumentation to separate generation/transport/context costs when
   available; never relabel unattributed time. Stop repeating small tweaks once
   their measured effect is below noise; retain failed approaches in the journal.

Target approximately **15 minutes** for this observed 44m53 workload, with
threefold reduction demonstrated against an eligible completed matched reference.
Aim for substantially lower input/output tokens (rough diagnostics: ~5M input,
<30K output, request peaks below100K) through eliminated duplication. These are
engineering targets, **not clipping budgets or waivers**: needed evidence,
reasoning, supported work and artifacts take precedence. Record cached/uncached
input and output using maxima per distinct thread, elapsed time, parent tool and
shell items, native completion/reconciliation graphs, artifacts and exception
owners. Fewer calls or zero Python writers alone cannot establish savings.

Next executable action: implement the retained decision/text completion interface
with the existing audit/result compilers, then verify it offline before another
model benchmark. Do not spend another full case run on prompt wording alone.
