# Full trace audit of the account-context benchmark

The previous summary focused too narrowly on SaaS's five final commands. The
larger issues are inconsistent helper contracts, broad and repeated context,
fragmented capability discovery, and accounting decisions validated after posting.
The final accounting corrections remain valuable; the run does not show an
aggregate efficiency improvement.

This audit covers all 209 shell commands across nine current jobs and compares
208 baseline commands. Every command was matched to its native timestamped
execution record. Per-response token sums were checked against the canonical
usage totals for all six current/baseline scenario runs. No databases were
restarted and no accounting records or implementation code were changed.

Current: `runtime/goal-workloads-446c7e1160076429`, implementation `2eae9b7`.
Baseline: `runtime/goal-workloads-2123ebcbb955cf7f`, implementation `9782e8d`.
Private reproduction/evidence: `deep_trace_audit.py`, `deep-trace-current.json`,
`deep-trace-baseline.json`, and `deep-audit-validation.json` in the current campaign.
The preceding [accounting audit](SOL_ACCOUNT_CONTEXT_BENCHMARK.md) remains relevant.

## Where the increase occurred

| Measurement | Cignite before → after | SaaS before → after | Consulting before → after |
|---|---:|---:|---:|
| Shell calls | 38 → 33 | 87 → 98 | 83 → 78 |
| Model tool rounds | 26 → 23 | 30 → 37 | 25 → 26 |
| Uncached input tokens | 154,908 → 141,666 | 180,877 → 237,817 | 178,672 → 202,293 |
| Output tokens | 11,721 → 10,243 | 19,261 → 26,682 | 12,536 → 14,163 |
| Shell output bytes | 70,514 → 61,061 | 194,745 → 262,164 | 216,821 → 221,646 |
| Native RPCs | 30 → 30 | 81 → 109 | 168 → 160 |
| Model-task wall seconds | 365.373 → 344.871 | 668.413 → 929.698 | 395.491 → 430.623 |
| Tool round-trip seconds | 11.613 → 9.110 | 48.436 → 56.344 | 39.256 → 36.551 |

SaaS explains most of the regression. Its final email's largest request grew from
128,966 to 154,491 input tokens. Consulting Q1 grew from 137,742 to 144,097.
The initial requests were almost unchanged: SaaS final email 55,826 → 55,725;
Consulting Q1 74,504 → 74,523. The additional context accumulated during execution,
rather than coming from a substantially larger initial prompt.

SaaS tool round trips added 7.908 seconds, while model-task duration added 261.285
seconds. Consulting tools became 2.705 seconds faster while its model task grew
35.132 seconds. There were no context compactions. Time outside observed tool
intervals includes generation, queueing, serialization and input processing; these
traces do not isolate pure model reasoning time. Summed scenario durations are
not parallel campaign wall time.

Accounting-job time outside the measured model task also stayed similar:
Consulting approximately 76.4 seconds versus 77.0; SaaS approximately 24.6 versus
24.5. This residual includes startup and post-model work, not just reports.
Automatic reporting is not the observed cause of this regression.

## Confirmed interface defects

### 1. The instruction requires a provenance field the helper does not expose

`agent_context/AGENTS.md:157` requires identity-field provenance under
`field_sources`. The decision helper exposes documents, notes, exceptions and
operator-selection evidence, but no corresponding public completion field.

SaaS final-email command 85 returned `valid: true`. Existing decisions already
contained a detailed `company-field-provenance` note. Commands 86–90 then tried
three nonexistent `field_sources` pointers, read more help, and recomposed the
handoff with an additional note named `field_sources`. This was an attempt to
satisfy inconsistent instructions, not simply gratuitous checking.

Native timestamps measure 51.515 seconds from the first valid handoff to the
second composition; 59.377 seconds to the final response's usage record. The four
extra tool-producing model responses consumed 610,817 input tokens, of which
4,609 were uncached, and 1,461 output tokens. Those figures exclude the final
reply. They are observed consumption, not an exact counterfactual saving estimate.

**Fix:** give provenance one supported representation and exact pointer shared by
AGENTS, helper schema, returned handoff and validation. Then make a successful
handoff a clear terminal condition unless inputs actually change. A stop instruction
alone would leave the conflicting provenance requirement unresolved.

### 2. A generated prior-question pointer targets the old file format

`workbench_history.py:125` always advertises
`/result/summary/missing_information` in the selected operator file. Newer
`decide` files contain `bundle`, `commands`, `previous`, and `decisions`; their
questions live in the decision structure, not that advertised path.

Cignite email 3 command 3 followed the advertised path and failed. The prepared
SaaS context also marked prior questions unknown despite retaining the newer
decisions. This encourages reopening old audit files and emails to reconstruct
information the application already has.

**Fix:** normalize both retained formats into one question view, resolve exception
references, and emit only pointers that exist in the pinned file. Test every
advertised continuation against its actual saved bytes.

### 3. Repeating an account selector silently loses selections

Consulting Q1 command 28 used:

```
--account-ids 372 --account-ids 377 --account-ids 157 --account-ids 379
```

The CLI uses a normal argparse store action with `nargs='+'`. The saved native
request contains only `account_ids: [379]`. Command 32 subsequently requested all
four correctly. Other work commands reject repeated singleton flags, while
candidate sections explicitly support repetition: these inconsistent conventions
are an avoidable trap.

**Fix:** accumulate repeated ID groups with explicit deduplication, or reject them
before RPC with the exact corrected command. Never silently discard native IDs.

Both transactional runs also attempted text-list membership filters. The concise
parser accepts ID lists but rejects ordinary string lists. SaaS recovered its
country lookup with three separate reads; Consulting dropped the account-type
filter and read a broader move-line result.

**Fix:** support an explicit typed string-list filter without requiring handwritten
JSON, and document repeat behavior consistently.

## Expensive context and discovery

### 4. Candidate lookup is too broad for the question asked

SaaS made six candidate calls returning 49,328 bytes; Consulting made eight
returning 75,636. Baseline figures were three/31,908 and four/41,469 respectively.
Five broad calls in the new run returned 72,454 bytes.

When a new partner has no posting history and no account selector is supplied,
`_candidate_context` returns the first chart accounts. The saved Consulting
purchase lookup returned account IDs 1–10, not relevant expense candidates.
These broad responses also contain detailed tax/reporting context that can be
irrelevant to a partner lookup or opening-capital question.

`--candidate-section` filters the printed result in the CLI after the native
response is fetched. It does not scope the native work. Even account-only and
partner-only selections can cause unrelated tax/reporting lookups. The new
bank context and PCN resolution metadata added about 9,599 and 8,261 serialized
bytes across the displayed candidate results. These facts are useful, but their
repeated delivery adds to the conversation carried through later requests.

**Fix:** propagate requested sections to Odoo, default to context relevant to the
explicit selector, and return an honest no-history result rather than arbitrary
chart prefixes. Supply journal/account roles once through a narrow, discoverable
context call. Keep exact native queries and full operator access available.

### 5. Discovery is fragmented and some documentation reads are oversized

SaaS made 27 help/schema/knowledge invocations returning 103,672 bytes, compared
with 32/72,861 previously. Fewer calls did not mean less material to process.
A single read of `evidence-conditions.md` plus `native-work.md` returned 20,390
bytes. An unrestricted journal schema returned 8,295 bytes.

Observed examples:

- `knowledge vat-regime` was called twice in the same email before relevant changes.
- Deferred-revenue capability discovery used five separate schema/model/module
  probes: account-move fields, asset/revenue/defer model searches and an asset
  module search. Preserving this genuine unsupported-calculation exception was
  necessary; repeated discovery of the capability gap is avoidable.
- Consulting's unavailable `--bank-context` flag led to help and a 14,544-byte
  purchase candidate response while establishing an opening balance.
- A bounded saved view returned valid continuations, but Sol tried `--depth` and
  then dumped 17,813 bytes through `jq`. The required facts were spread across
  nested prior-work and native-state structures.
- The updated main skill displaced the explicit literal-occurrence lookup example
  to fit condition guidance within its byte limit. The remaining references show
  delimiter copies but make the safer returned-handle path less prominent. This
  is a usability regression hypothesis, not a proven sole cause of the copy error.

**Fix:** concise task-specific schema projections and a truthful deployed-capability
view; exact executable continuations for bank context, prior questions and literal
copy handles; smaller reference sections for the actual operation. Do not add more
mandatory prose or another accounting decision engine.

## Preventable accounting rework

### 6. Validate treatment dependencies before posting and reconciling

SaaS posted the French sale, recorded/matched its payment, and only later tried to
store the supplied customer VAT number. Native validation rejected it. The agent
then inspected record/reversal operations, added the missing condition, returned
the same invoice to draft and preserved the identifier as source evidence.

There were 101.694 seconds between the rejected VAT write and the verified draft
reset. This interval includes legitimate recovery and intervening work; it is not
101.694 seconds of proven removable waste. The final correction was necessary.
The preventable part was performing the relevant validation after posting and
matching. Six other invoices correctly used declared dependencies and stayed draft.

**Fix:** establish the source-supported partner/treatment inputs before dependent
posting. Use native VAT validation during partner setup when retaining that input;
keep affected work draft when evidence remains unresolved. Do not infer eligibility
merely from passing a format check. This improves ordering without replacing Sol's
judgment with a classifier or requiring a second review of every document.

### 7. Establish the processor account role before posting the cash batch

SaaS initially enabled reconciliation on account `485000` (liability suspense) and
used it for processor collections/fees. Later it inspected the relevant account
context, selected `484000` (asset suspense), enabled reconciliation there and
rewrote seven move lines. It then completed native processor reconciliation.

The relevant account types were available before posting. The inspection-to-
reclassification interval was 33.682 seconds. Again, this is an observed sequence,
not an independently measured saving. The final asset classification and formal
reconciliation are better than the previous run's balance-only clearance.

**Fix:** make the native account role and reconciliation setting visible together
at selection time; Sol should settle this choice before the cash batch. PCN
compatibility alone does not establish the correct accounting role.

### 8. Exact source copying still has a recovery detour

A guessed source prefix in company-name setup failed locally before any RPC.
Sol read source-text help, inspected the line with token handles, fetched the same
line again through another command, and retried the setup. The failure-to-success
window was 42.722 seconds.

**Fix:** prominently expose the existing exact-literal occurrence lookup and return
its copy handle. A copy error should supply a narrow source-inspection continuation.
Do not guess a delimiter from visual layout, and do not require a second source
reader to retrieve the same text.

## Repeated verification and productive work

Several readbacks repeat fields already verified in retained work receipts.
Examples are Consulting Q1 command 39 immediately re-reading the ten invoices'
amounts/state/dates after command 36, and SaaS command 56 re-reading the seven
invoice summaries after command 53. Some reads also fetch additional native names;
those extra fields can be selected without repeating all compared values.

**Fix:** let Sol consume exact successful receipt fields and retrieve only genuinely
missing data. Keep fresh checks after reconciliation, draft resets or other
mutations: those can change state and invalidate earlier observations. The final
French draft-state check and native reconciliation-edge checks were useful.

Work that should be preserved:

- Ten Consulting invoices were batched in one work invocation; statement rows were
  batched as well. Many independent reads already used parallel tool calls.
- Numeric copies preserved source values without Python request builders.
- Native HTML normalization worked, and the six failed Consulting statement
  operations from the preceding run disappeared.
- Source review, explicit unresolved tax facts, official VAT research and necessary
  recovery are not automatically waste. The trace shows two web actions, not a
  runaway sequence of repeated web searches.
- Sol made no explicit report generation/review calls. Native automatic drafts and
  post-mutation reconciliation verification remain the correct boundary.

## Recommended order

1. Repair the provenance/history contracts and selector semantics. These are
   demonstrated tool defects, not problems to solve through more prompting.
2. Scope candidate work and output to the requested facts; expose concise bank,
   prior-question and deployed-capability views.
3. Put relevant validation and account-role selection before mutations, while
   reusing verified receipts afterward.
4. Restore direct literal-copy discovery and make successful completion terminal
   once the documented provenance contract is actually satisfied.

Rerun the same fixtures after those changes. Measure bytes delivered, model rounds,
per-response input/output, native failures and accounting outcomes separately.
Do not label all additional tokens wasted: the current SaaS run corrected errors
that the previous cheaper run left in the ledger. Do not attribute token counts to
individual Odoo queries from byte counts, or add these elapsed windows into a
counterfactual speedup claim.
