# Numeric source copying and bank ownership: native benchmark

2026-10-06. Implementation `9782e8d`; campaign `runtime/goal-workloads-2123ebcbb955cf7f`. Comparison is against the immediately preceding campaign `goal-workloads-b07072e892e05e93`, frozen at `2f2390d`.

Both targeted behaviors worked: Consulting used numeric source copying for all 15 bank movements without the previous type failures, and Cignite left the four ownership-ambiguous card movements unposted. Combined uncached input decreased **6.7%**, output decreased **3.1%**. **The overall accounting result still needs review:** Consulting has account alignment/report mapping gaps, and SaaS again posted unresolved tax treatments and copied a placeholder company identifier.

## Implementation and validation

`--as-number FIELD` works with every existing source-copy selector. It selects the exact retained text, applies the existing strict numeric-literal parser, and supplies the same numeric value to the native input and expected readback. Original source hashes and selectors remain retained in the command/plan evidence. Plain copies preserve text and leading zeros. Invalid, ambiguous, non-finite or lossy conversion fails before a client is created; Odoo still owns monetary rounding and comparison. Separate contradictory expectations and repeated modifiers are rejected.

The skill and work help now distinguish account attribution from transaction classification. Unknown attribution leaves statement movements unposted with a precise question. An established company account can still use suspense for an unclear transaction. Personal payment can support an evidenced company expense without importing the personal account. A personal cardholder name alone establishes neither ownership. The documentation states that bank-line creation can post journal entries immediately.

No new permission gate, ownership assertion flag, MCP server or accounting calculator was added. Existing source-decision and exception records retain the evidence. The skill remains within its delivery limit at 8,159 bytes.

**156 focused tests passed** across work commands, source identifiers, recipes, operator guidance, decisions and receipts. They include all six copy selectors, identical native input/readback types, retained provenance, negative amounts, unchanged plain-text identifiers, and whole-batch rejection before RPC for invalid later numeric copies. The skill validator and `git diff --check` passed.

The prior campaign's later saved-inspection help-text correction is also included; no native accounting addon changed.

## Matched run conditions and measurements

Same fixture hashes, admitted stages, agent image, `gpt-6.1-sol` medium profile, calendar date and report policy. Actual timestamps differ. Fresh native Odoo databases, mocked mail, three workers observed concurrently. Cignite ran four emails, SaaS three, and Consulting onboarding plus Q1. All nine jobs completed and passed source/archive/frozen artifact checks. Each first email was audited as it completed.

| Scenario | Uncached input, previous → current | Output tokens | Shell calls | Model tool rounds | Processing seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cignite | 137,279 → 154,908 (+12.8%) | 12,406 → 11,721 (−5.5%) | 62 → 38 | 27 → 26 | 401 → 387 |
| SaaS | 200,412 → 180,877 (−9.7%) | 16,937 → 19,261 (+13.7%) | 81 → 87 | 26 → 30 | 555 → 693 |
| Consulting | 213,680 → 178,672 (−16.4%) | 15,569 → 12,536 (−19.5%) | 98 → 83 | 32 → 25 | 561 → 473 |
| Combined | 551,371 → 514,457 (−6.7%) | 44,912 → 43,518 (−3.1%) | 241 → 208 | 85 → 81 | Parallel routes: not additive |

Total input including cache decreased from 6,472,139 to 6,149,785 (−5.0%). Nonzero shell exits increased from 9 to 10. Separately, unique blocked native operations decreased from **17 to 7**: Cignite 0→0, SaaS 1→1, Consulting 16→6. Reviewing the complete previous receipt trail identified one additional Consulting narration failure beyond its previously highlighted 15 amount-type failures. These counts describe operations, not shell invocations; several failures can belong to one batch.

No agent Python commands or explicit model report-generation/review calls were observed. Usage counts cover Sol, not Jev/Gemini consumption. A single rerun does not isolate the causal effect of individual edits. Different accounting choices also change the work done; timing remains secondary to correctness and token/tool measurements.

## Targeted outcomes

### Numeric copying: exercised successfully

Consulting created three monthly statements with 15 child movements. Every child amount used `--copy-column … --as-number amount`; all three operations and all 15 line readbacks verified. There were no `monetary_readback_requires_finite_numbers` failures. The native statement ending balances match the printed January, February and March balances.

The overall bank workflow still needed recovery. Three earlier statement-header creates failed because the supplied date did not match the native computed date. Three revised header-only creates then failed monetary verification because currency context was absent. All six rolled back. Creating statements together with their journal-linked lines supplied the context and succeeded. The numeric copies themselves passed on their first use; describing the entire import workflow as failure-free would be incorrect.

### Ownership: corrected in Cignite

The final ledger has no bank movements or journal entries from the ambiguous card statement. Sol asks whether it is a company account or whether the expenses were paid personally on the company's behalf. Other-entity invoices remain unposted; missing receipts and company facts remain explicit. The last campaign's four unsupported card postings did not recur.

The positive cases continued: Consulting imported its established company-bank activity, and SaaS recorded supported processor collections/payout while leaving unsupported personal-card settlement unposted. These observations do not establish general reliability for every reimbursement scenario.

## Accounting audit and remaining gaps

### Consulting

All ten source invoices have matching dates, due-date evidence, net/tax/gross values, posted/paid states and zero native residuals. All 15 bank dates, references and amounts match the original source rows without duplicates. Eleven native payment edges connect the correct invoices, including the two instalments of S-02. The refundable deposit remains an asset and the three bank fees match their source literals.

Two configuration problems remain:

- The €50,000 opening balance was posted to account `513100`, while the bank journal uses `513001` for movements. Native combined cash is €55,886.15, matching the source statement, but the journal liquidity account has zero opening and a €5,886.15 ending balance. No money is missing from aggregate cash; the account-level bank alignment is incomplete.
- Sol selected the **pre-existing** income account `703001` (“Sale of Services”), which lacks a valid PCN mapping. Odoo flags `pcn_classification_missing`, `classified_pcn_unbalanced` and `cross_statement_control_failed`. The account was not invented. Classified year-end statements are incomplete and must not be presented as clean financial totals merely because PDFs were generated.

The bank account's default PCN mapping `5131` is valid; it is not another missing-bank-mapping failure. The latest delivery still contains 18 draft scopes and 36 artifacts, including incomplete zero-activity Q3 2025. Automatic reports surfaced the revenue mapping problem after the accounting session; Sol did not review or recalculate reports.

### SaaS

Five source collections, the €180 fee and the €8,320 payout are present with correct source amounts. The payout is classified/reconciled and native processor account `518000` ends at zero. That account has reconciliation disabled: its seven lines have no native partial/full reconciliation links. This is balance-level clearing, not demonstrated item-level processor reconciliation. No unsupported opening counterpart or supplier card payment was invented.

Four sales with printed-tax conflicts remain drafts, with printed net inputs and no selected tax; draft totals do not equal original gross. The other three invoices are posted: two supplier reverse-charge bills with tax43, and the French sale with tax186. Company VAT registration/filing regime and deduction eligibility remain unestablished; native year-end nevertheless includes recoverable VAT €136 and corresponding output VAT €136. The French buyer's VAT identity evidence also remains unresolved. This repeats the previously observed unproven-treatment issue; it does not prove that the eventual correct tax amounts must differ.

Sol also copied the source placeholder `B 000000` into `company_registry` while requesting the genuine registration details. The value was copied, not invented, but should not serve as an established company identifier.

The annual subscription extends into 2027. The native ledger recognizes the full €3,000 billed amount as revenue pending period allocation. The internal summary explicitly identifies missing native allocation support and incomplete revenue cut-off; no independent proration was performed. This is a disclosed preparation gap, not completed year-end work. Unlike Consulting, SaaS configured the service-income PCN override and has no missing-mapping report control. The latest delivery contains its provisional year-end PDF/JSON pair.

One fee entry rolled back on exact readback of its HTML narration field, then posted once after correction. No duplicate fee remained.

## Remaining interface friction

The ten shell failures were local selector/grammar mistakes except one unknown native knowledge-topic call. They included an invalid source handle, guessed saved-JSON paths, unsupported flags and filter syntax. The seven blocked native operations were the six statement-header attempts and the narration mismatch. The stale successful-receipt review loop did not recur.

The next work should follow these observed causes: make journal/account relationships and PCN validity visible at account selection, and make computed/context-dependent statement fields clearer before creation. The repeated unresolved-tax posting behavior warrants a focused behavioral test; adding more general prose is not proven to resolve it. No further changes were applied during this frozen run.

## Evidence and cleanup

Private campaign artifacts retain commands, native traces/receipts, source hashes, report artifacts, first-email audits, isolation proof, metrics, native account/statement readbacks and semantic audit results. `audit_campaign.py` reproduces metrics/readbacks; `semantic_review.py` compares native values with original source literals without accounting arithmetic. Mechanical checks remain distinct from the semantic findings above.

Only this campaign's three labelled Odoo/Postgres pairs were stopped after audit. All evidence and volumes were preserved; no unrelated workloads were touched. No production deployment, external email, filing or payment occurred. Overall verdict: **targeted improvements verified; accounting review still required**.
