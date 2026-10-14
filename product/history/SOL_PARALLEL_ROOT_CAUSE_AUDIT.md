# Causal audit of the three parallel solo runs

Audited 2026-10-06, campaign `goal-workloads-2cd7ae9dac93167f`, application
`8cf62f2`. This is an audit and prevention proposal; no accounting tools, skills,
native addons or tenant records were changed during this audit. Campaign-owned
services remain stopped. The existing
[benchmark report](SOL_PARALLEL_SCOPED_BENCHMARK.md) retains source/native checks,
measurement boundaries and historical comparisons.

The principal avoidable costs are interface navigation, phase-specific syntax,
and stale receipt state. The substantive accounting concern is SaaS's promotion
of unresolved tax conditions into posted treatment. Neither requires returning
to JEV or adding model report verification.

## Scope and accounting findings

The audit covers all nine admitted emails and 35 attachments, retained completed
shell commands and their actual outputs, per-job source catalogs, native receipt
events, source decisions and native accounting snapshots. Consulting's native
model traces additionally establish prompt contents and tool timings. No private
model reasoning is quoted. No accounting amounts are independently calculated;
the findings compare documentary literals and actual Odoo values/relationships.

| Case | Source/native conclusion | Sol uncached input | Sol output | Shell items / nonzero exits |
| --- | --- | ---: | ---: | ---: |
| Cignite, four emails | Correct holds for entity, ownership and missing facts; zero invoices posted | 183,545 | 10,597 | 39 / 5 |
| Consulting, onboarding and Q1 only | Ten posted invoices, source-accurate amounts/deadlines and actual native payment graphs; fifteen bank rows reconciled without PDF/CSV duplicates | 203,805 | 13,786 | 112 / 15 |
| SaaS, three emails | Supported source/cash work and duplicate handling pass; three posted invoices contain two unresolved tax-treatment questions | 233,444 | 23,943 | 141 / 15 |

Cignite's non-posting is justified, rather than an operator failure. Consulting
passes its admitted Q1 scope, not its unadmitted later batches or complete annual
accounts. Its zero-posting Q3 draft is present and explicitly unassessed, with no
claim that missing documents establish no activity.

SaaS has two treatment questions:

- The French sale is posted with an intra-community services tax although Sol
  explicitly retains customer taxable-business status as unresolved. The printed
  VAT identifier failed native validation and was not saved on the partner.
  This is a native validation failure, **not a negative VIES result**, and does
  not establish that the customer is a consumer. A valid identifier is not the
  only possible evidence of status: Article 18 provides an alternative evidence
  route for pending registration. The audit issue is the acknowledged unresolved
  condition alongside posted treatment, not a universal rule to reject every
  customer without a validated VAT number. See the official
  [EU implementing regulation, Article 18](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02011R0282-20250414).
- Two Irish supplier bills are posted with a tax that records both reverse-charge
  liability and recoverable input VAT. Odoo reports recoverable VAT 136 and
  corresponding output VAT 136. Company regime and deduction entitlement remain
  unresolved. Supported business expenses and the possible reverse-charge
  obligation do not independently prove full deduction entitlement. Luxembourg's
  [input VAT guidance](https://guichet.public.lu/en/entreprises/fiscalite/impots-benefices/tva/declarations/deduire-tva-amont.html)
  explains that deduction depends on the relevant taxable activity and entitlement.
  This is an unconfirmed assumption, not proof that the eventual amounts differ.

The model's final questions expressly acknowledge both uncertainties. Marking
downstream reports provisional does not supply the missing upstream facts.
Source-bound drafts can preserve affected invoice inputs while the operator
completes supported processor receipts, fees and payout work. Draft calculation
does not need independently certified rules or external approval.

Other SaaS gaps were correctly retained: unsupported opening-balance counterpart,
unknown card payment ownership/dates, monthly-versus-annual service conflict,
unknown VAT filing configuration and unconfirmed year end. The default 31 December
calendar is disclosed as unconfirmed. Native revenue allocation is unavailable;
fully deferred recorded income is expressly incomplete, not certified annual
profit. These gaps need source answers or native capabilities, rather than another
attempt to calculate in Sol. Supplier bills remain unpaid natively; the audit does
not treat that as proof of actual unpaid supplier debt.

## Every failed shell item classified

Private `root-cause-audit.json` records stage, command ordinal, output byte count,
error category, source channel availability and final receipt proof. It contains
no raw correspondence, private access links or model reasoning.

There are 292 completed shell items and 35 nonzero exits. Multiple shell items
can occur in one model tool round; these are not 292 separate model turns.

| Observed failure | Nonzero exits | Causal finding |
| --- | ---: | --- |
| Saved-file navigation | 9 | Four oversized selections; three wrong field pointers; one multi-pointer row request; one workspace-only inspector given the wrapper's `/run/job` manifest |
| Stale successful receipts reviewed as failures | 7 | Eight review invocations, one hidden by `\|\| true`; two previously in-flight reads had already succeeded |
| Completion grammar used at early checkpoint | 6 | `review` exists for completion but is forbidden in `decide --record` |
| Missing CSV text channels | 3 | Consulting guesses three `sN-embedded` IDs that were never registered |
| Unknown native knowledge topic | 2 | Guessed topics dispatch read-only RPCs and create review work |
| Typed membership filter syntax | 2 | Text-list selection attempted through the integer-ID shorthand |
| Unknown public help topic | 2 | Guessed topics rejected locally |
| Field flag guess | 1 | `fields --names` instead of the actual grammar |
| Archive syntax | 1 | Unsupported category/year/month shape |
| Missing bank-match partner | 1 | Explicit `--partner 0` rejected locally before dispatch |
| Receipt snapshot syntax | 1 | `receipts --save` used without `--pending` |

The first four patterns account for 25 of 35 nonzero exits. This quantifies
recurring failure patterns, not guaranteed removable calls or token savings.

## Why the receipt loop happened

SaaS's `pending-01.json` was captured concurrently with two reads:

| Receipt | Snapshot | Final actual events |
| --- | --- | --- |
| `96009fa03f5342caa780257cf7259667` | One RPC started, none completed; marked failed/uncertain | Bank-line metadata/read both succeed, terminal command succeeds |
| `f2660c83cff94dabb13a2452b391bf57` | No RPC yet; marked failed/uncertain | Move-line metadata/read both succeed, terminal command succeeds |

`odoo_receipts.summaries` treats a non-success terminal observation as uncertain
even when the command is actively running. The saved view is historical, but
appears to be a current repair obligation. `review` then correctly rejects a
currently successful receipt. The CLI discards that specific reason and returns
the generic “Invalid receipt review or unreadable audit.” Sol responds by changing
relative/absolute audit paths, JSON/Markdown formats and disposition choices,
then falsely reports an internal helper defect to the client.

The audit files were valid. Both reads succeeded. Fresh final state has no
unresolved native call needing these reviews. This was not an accounting failure
or evidence that the receipt guard should be removed.

**Reliable prevention:** make successful receipt reviews idempotently return
`no_review_needed` with current state; distinguish active commands from completed
failures; label snapshots with their observation state; consult fresh receipt
state at completion. Running-state detection must bind to execution ownership:
an interrupted/dead worker's nonterminal call remains uncertain. Do not hide all
nonterminal receipts, infer success from a timeout, or retry accounting mutations.
This is a state/contract fix, with deterministic regression tests.

## Why source and history navigation repeated

`prepare_document_inputs` handles PDF/images; CSVs get
`unsupported_visual_type`. `snapshot_sources` only catalogs processed/partial
PDF/image text. Consequently, the bank CSVs and Stripe CSV have no text-channel
IDs at all. Consulting's guessed IDs cannot work, and the error suggests the first
twelve unrelated IDs. The model eventually reads the original CSVs and treats
duplicates correctly, but spends calls establishing why expected channels are
absent.

**Reliable prevention:** publish a per-source channel index, including explicit
absence/reason, and register bounded verified plain-text/CSV channels. Preserve
exact source hashes, encoding/quoting limits and raw originals. This is literal
document access, not extraction of accounting meaning or an automatic classifier.
Malformed/binary/oversized files stay explicit exceptions. Source selectors should
resolve from this index rather than require invented IDs.

The bootstrap points to `/prior_work`, `/projection` and source arrays when their
contents exceed the entry budget, but an ordinary saved selection has a smaller
8 KiB budget. Following the advertised pointer can therefore immediately fail.
The inspector gives child pointers, but prints a Python traceback and often needs
another selection to discover the next oversized layer. Saved checkpoint files
also have different shapes from final results, encouraging guessed pointers.

**Reliable prevention:** advertise tested, bounded continuation commands for
each omitted section; return row summaries with exact paths/hashes; return compact
typed errors and valid next commands. Give historical audit entries their actual
evidence path and structured outstanding questions directly. Retain limits and
hash guards; increasing output size would merely move the cost into model context.
The read-only wrapper manifest can be exposed through a pinned workspace mirror,
avoiding broadening arbitrary saved-file access.

Correction to the first audit: the consulting retained job's 16 prior preparation
envelopes occupy 36,646 serialized bytes, but the actual prompt does **not** inline
them. Its preparation-history section is 685 serialized bytes. Full history is
behind pointers. The initial prompt's source section is about 22 KiB, plus initial
document images; the first observed model request is 74,105 tokens. There is no
evidence of model-generated report verification or full prior-report injection.

## Why command discovery took so many calls

Both workflows publish a command named `review`, but early checkpoints accept
only document/exception/note/action/missing/risk. The model's rejected review text
describes source coverage, not report readiness. The parser's advice to assess
native scopes later is therefore poorly matched to the actual error. This occurs
in all three cases, including repeated independent Cignite email turns.

**Reliable prevention:** deliver a checkpoint-specific contract and example, with
an explicit source-coverage note command; either mechanically preserve this kind
of source-only review as an early note or clearly reject it with the valid source
syntax. Never silently turn source review into report/readiness claims. Derive help
and validation from the same grammar so the early/final distinction cannot drift.

SaaS executes 80 shell items before its first setup mutation. Native receipt
timestamps place the first workbench apply 231.839 seconds after the first CLI
receipt. This includes useful document/tax classification, setup and source audit,
not 231.839 seconds of pure waste. Repeated discovery probes check deferral fields,
asset models/modules, account types, partner matches and tax-report ancestry.
Some are justified: correct reverse-charge repartitions and report mappings need
more evidence than a tax name or rate. The absent revenue allocator is a genuine
capability gap, but its absence is rediscovered several ways.

**Reliable prevention:** a compact native installed-capability/topic index with
precise operation contracts, explicit unsupported results and bounded detail
pointers. Publish applicable command shapes and bank-match prerequisites alongside
actual readbacks. Batch exact selected metadata/partner/source lookups where
independent; retain Sol's classification and full native mapping detail on demand.
Do not build another accounting decision tree or use absence of a helper as proof
that generic native Odoo cannot do the work.

Consulting's Q1 trace attributes 44.040 of 293.624 seconds to observable model tool
round trips, with no compaction. The rest includes generation/queues/serialization,
not measured reasoning time. SaaS retains CLI events and native receipts but no
native model trace, so the exact time/token cost of its review detour is unknown.
Do not promise a measured percentage speedup from these fixes. Fewer discovery
rounds and less output are plausible benefits to test.

## Prevention order and evidence required

1. **Fix receipt freshness and error reasons.** Test simultaneous successful reads,
   a stale pending snapshot reviewed after success, a genuinely failed call and
   an interrupted uncertain mutation. Successful stale reviews require no audit
   fabrication; uncertainty stays visible and never causes automatic replay.
2. **Fix document access and bounded continuation contracts.** Test a mixed
   PDF/image/CSV batch, absent channels, quoted CSV cells, invalid encoding,
   truncation, and histories larger than both projection budgets. Every advertised
   recovery command must work on the saved bytes; never omit outstanding facts.
3. **Unify phase-specific grammar/help and installed capability discovery.** Test
   documented early and completion examples, typed filters, unknown topics and
   bank-match prerequisites. Local mistakes return actionable zero-RPC proof
   where actually established. No source note implies completed report review.
4. **Keep unresolved treatment conditions next to the operation.** Source-ID and
   record-linked exceptions should expose the precise affected treatment to Sol
   before it chooses `--post` or `--draft`. The existing draft path is sufficient;
   no new permission service or externally certified ruleset is needed. Confirmed
   evidence can support posting; uncertain tax conditions remain explicit while
   unaffected cash work continues. An invoice that prints “reverse charge” is a
   source assertion, not automatic proof of every underlying condition.

The first three improvements are mechanically testable. The fourth is an
accounting judgment improvement: stronger visibility and instructions should
help, but a prompt cannot guarantee precision. Regression runs must distinguish
an invalid identifier with supported alternative business-status evidence from
genuinely unresolved status, and confirmed full deduction from unknown entitlement.
They must also reject universal non-posting as a spurious accuracy improvement.

After focused contract tests, repeat these same admitted fixtures and compare
uncached/cached input separately, output, model tool rounds, failed/recovery
attempts, source/native correctness, duplicate handling and supported work
completion. Retain native model traces for every case to attribute phase costs.
Keep model/effort, application image, source bytes, admission and native setup
fixed. Report timing as secondary to completed work and tokens because provider
speed and shared resources vary. Reports remain deterministic post-model Odoo
work, delivered as generated; no extra Sol verification pass is proposed.
