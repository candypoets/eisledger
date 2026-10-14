# Solo interface fixes: three parallel native runs

2026-10-06. Implementation: `2f2390d`. Campaign: `runtime/goal-workloads-b07072e892e05e93`. Baseline: `runtime/goal-workloads-2cd7ae9dac93167f`, frozen at `8cf62f2`.

The interface changes reduced combined uncached input by **11.2%** and output by **7.1%**. SaaS improved substantially and preserved unresolved tax treatments as drafts. Consulting finished correctly but consumed more tokens recovering from a numeric source-copy mismatch. Cignite posted card movements before establishing company ownership. **This is not an overall accounting precision pass.**

## Implemented

- Receipt lifetime locks distinguish a running command from an interrupted one. Pending snapshots are explicitly historical. Reviewing a command that has since succeeded returns `no_review_needed`; a running command returns `wait_for_completion`. Actual uncertain RPCs remain reviewable even after subsequent successful reads. Completion still blocks on other running commands.
- Verified UTF-8 CSV, TSV and plain-text attachments expose deterministic text handles and an explicit source index. Original bytes remain unchanged. This supplies access, not accounting interpretation.
- Oversized saved JSON selections return bounded previews and executable continuations instead of requiring the model to guess a narrower path. Small selections remain exact. A hash-bound private source-manifest mirror is available to the workspace inspector.
- Early `review` records source-review limits; final completion still requires its own review, status and authored reply.
- The accounting skill says to keep an unresolved invoice treatment in draft while continuing supported cash work. Source wording and successful calculation do not establish tax eligibility.
- Disposable benchmark runs retain private native traces without changing the tenant's simulation policy.

Validation: **353 distinct focused tests passed** across receipts, extraction, source IDs, inspection, bootstrap, decisions, native contracts, guidance, workflow, audit, completion and intake. The accounting skill validator passed; the skill remains within its 8 KiB delivery limit. No full Python-suite run was needed.

A stale `inspect.saved_fields` help sentence was corrected after the campaign started. That later change describes the already implemented continuation behavior; it is wording only and was not included in the frozen benchmark source.

## Comparison conditions

Same source fixture hashes, admitted stages, `gpt-6.1-sol` at medium reasoning, agent image, and native accounting addon source as the baseline. Both used the same calendar date and clock policy; their actual `as_of` timestamps differ. Cignite ran four emails, SaaS three, and Consulting only onboarding plus Q1. Each route used a fresh isolated native Odoo database; mail was mocked. The monitor observed three accounting jobs active concurrently, with sequential emails per tenant.

All nine jobs completed. Source/archive checks, frozen evidence checks and automatic report artifact checks passed. All nine native timing traces were retained. Workers had only their tenant workspace and read-only application source, with no Docker socket or evaluator/fixture mount. No external filing or payment occurred.

This is one matched rerun, not a statistical estimate of the effect of each change. Accounting choices also changed the work completed. Timing is secondary because provider speed, queueing and shared-host load vary.

| Scenario | Uncached input, before → after | Output, before → after | Shell calls | Model tool rounds | Nonzero shell exits | Processing seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Cignite | 183,545 → 137,279 (−25.2%) | 10,597 → 12,406 (+17.1%) | 39 → 62 | 26 → 27 | 5 → 2 | 364 → 401 |
| SaaS | 233,444 → 200,412 (−14.2%) | 23,943 → 16,937 (−29.3%) | 141 → 81 | 39 → 26 | 15 → 4 | 787 → 555 |
| Consulting | 203,805 → 213,680 (+4.8%) | 13,786 → 15,569 (+12.9%) | 112 → 98 | 30 → 32 | 15 → 3 | 525 → 561 |
| Combined | 620,794 → 551,371 (−11.2%) | 48,326 → 44,912 (−7.1%) | 292 → 241 | 95 → 85 | 35 → 9 | Not additive: parallel routes |

Total input including cache fell from 8,077,050 to 6,472,139 (−19.9%); cached input fell from 7,456,256 to 5,920,768. These are Sol usage counters. Neither Jev nor Gemini model consumption is included. No agent Python commands or explicit model report-generation/review commands were observed.

Nonzero shell exits are **not** a complete failure count. Consulting had 15 blocked native bank operations inside a successful shell command, and SaaS encountered native VAT identifier validation. The retained operation receipts are required to understand those failures.

## Accounting audit

### Consulting: supported Q1 work passed

65 checks passed. Ten unique invoices are posted and paid. Source invoice dates, due-date evidence, net amounts, tax and gross amounts match the independently audited original source literals. All 15 bank dates, references and amounts match the source CSV rows with no duplicates. Eleven native payment edges connect the correct invoices, including the two instalments for S-02.

Native year-end values match the supplied opening bank balance of €50,000 and statement closing balance of €55,886.15. The €1,500 refundable deposit remains an asset; all three €12.50 bank fees use the bank-charge account. The bank PCN mapping is present. Remaining year-end controls concern unconfirmed presentation eligibility and average staff, not missing bank mapping.

The latest delivery contains 18 report scopes and 36 artifacts. The zero-activity Q3 2025 draft is present, explicitly incomplete and not filing-ready. Source data was limited to the original onboarding and Q1 batches; later fixture emails were not admitted.

### SaaS: safer tax holds, incomplete invoices

26 supported-work checks passed. All seven invoices remain drafts. Unlike the baseline, the run did not post the unresolved French customer tax treatment or supplier input-tax recovery assumptions. Actual company identifiers were not invented from placeholders.

Five source-supported Stripe collections, the €180 fee and €8,320 payout are posted. The payout is reconciled; all seven processor-clearing lines have zero native residual and share a full reconciliation. Native processor clearing is zero. No unsupported opening counterpart or supplier card payment was invented.

The four sales invoices with printed tax conflicts retain their printed net inputs with tax unselected. Their native draft totals therefore **do not match source gross totals**. The internal audit summary explicitly discloses this; the client email says all invoices are drafts and requests the missing tax facts, but does not spell out that exact draft-total discrepancy. These are incomplete preparations, not seven fully treated invoices.

Supplier due-date basis remains `unknown`; Odoo's underlying default due date is not supported source evidence. Company registration/regime, opening-counterpart evidence, supplier card funding and settlement remain genuine gaps. Native deferral allocation remains an internal capability gap. No completed earned-income result is claimed. The latest automatic delivery contains a provisional year-end PDF/JSON pair; VAT scope remains unconfirmed.

### Cignite: unsupported ownership attribution

The four card dates and amounts are copied correctly, other-entity invoices remain unposted, and no unsupported VAT is claimed. Nevertheless, four card bank entries are **posted into company balances while account ownership is unresolved**. The original statement identifies an individual cardholder; the final client reply still asks whether the account belongs to the company.

Leaving these movements unreconciled or in suspense does not establish company ownership. The evidence does not prove the card is personal either: the correct conclusion is that attribution is unresolved. The baseline held these movements outside the ledger. This run's extra postings cannot be counted as useful completion or a precision improvement.

The custom card account has an explicit mapping to an existing native bank-overdraft PCN category; no missing-mapping control was observed. The unsupported part is ownership, not evidence that the PCN code was invented. The latest provisional year-end artifacts reflect the posted entries, so successful automatic report generation does not cure this upstream decision error. The benchmark ledger was preserved unchanged for audit.

## Remaining friction and next priorities

1. **Numeric source copying:** Consulting used `--copy-column amount …`, which retains the selected CSV cell as a string. Odoo accepted the create input, but monetary verification requires a finite numeric expected value. All 15 operations returned `blocked` with `outcome=rolled_back`. Sol corrected the commands using numeric inputs; all 15 then verified. This is a type-conversion interface gap, not a bad date, wrong source amount or accounting arithmetic problem. A narrow follow-up is an explicit numeric literal-copy option, with local validation before mutation; monetary comparison and rounding must stay in Odoo.
2. **Evidence-backed ownership:** The draft guidance helped unresolved invoice tax treatments but did not generalize to card-statement attribution. The next instruction refinement should make ownership/relevance an explicit prerequisite for posting bank activity. A suspense account must not be presented as resolving missing ownership. Test this against both known company cards and genuinely ambiguous statements; do not introduce a blanket ban on supported card work.
3. **Discovery still expands context:** Consulting Q1 tool output grew from 178,270 to 219,679 bytes. Large contributors were the failed bank batch (19,462 bytes), full bank-line field metadata (16,526), a direct `jq` read of prior work/projection (15,283), the native-work guide (14,345), and full purchase/sale candidate responses (12,317/12,184). Its largest request grew from 144,084 to 157,056 tokens. Fewer shell calls did not mean less context. Improve discoverability of existing exact commands and selected metadata before adding another framework.

The stale successful-receipt review loop, unavailable CSV channel, oversized saved-selection rejection and early `review` grammar failure did not recur. Remaining shell failures included guessed inspection flags, an unknown native knowledge topic, source-copy/ID syntax, a source prefix and one incomplete final-review command. The completion requirement was retained and Sol recovered.

## Evidence and cleanup

Private campaign artifacts include `audit-metrics.json`, `aggregate-usage-comparison.json`, `tool-diagnostics.json`, `isolation-proof.json`, `first-email-audit.json`, and per-route `post-model-audit.json`, `semantic-audit.json`, `semantic-native-readback.json`, source hashes, command events, native receipts and frozen report artifacts. `semantic_review.py` reproduces literal/readback comparisons without financial calculations. Human source interpretation remains separate from those mechanical checks.

Only this campaign's three labelled Odoo/Postgres pairs were stopped after the native audit. Volumes, containers and evidence were preserved; unrelated workloads were untouched. See private `cleanup.json`. No production deployment was performed.
