# Delegated document treatment

Sol coordinates the tenant, establishes company context, resolves precise exceptions
and assesses readiness. Gemini reads originals; Jev classifies; code owns retained
work, native inputs and evidence assembly; Odoo calculates and verifies.

For current-job preparation, use the installed `jev-document-treatment` skill and
`eisledger-jev prepare`. It selects source IDs automatically and returns bounded,
self-contained question pages. `resolve KEY --answer ID CHOICE REASON` accepts
repeatable answers, continuing each affected source once. Preparation is read-only;
the execution and audit methods below retain their existing scope.

Pass originals before reading their pages or transcribing them:

```
eisledger-jev document --source inbox/ACTUAL.pdf --source inbox/SUPPORT.pdf
```

Batch current originals, including supporting records. Paths come from the trusted
manifest. Gemini extracts once; internal routing runs the complete applicable
workflow. Native company/chart/tax/partner context loads automatically. Known
workflows also have `invoice`, `pos`, `bank`, `reconcile` entry points. Read
`eisledger-jev help TOPIC` only for the contract needed by a real gap. Invoice question/answer contracts use `help continuation`; `options` is a command, not a help topic.

For preparation, submit the entire independent packet in one invocation:

```
eisledger-jev document --prepare-only --workers 4 --key PACKET_KEY --source inbox/FIRST.pdf --source inbox/SECOND.pdf
```

Preparation defaults to four concurrent sources (adjust `--workers` from 1 to 8).
Each source retains separate scores, blockers, cached decisions and prepared inputs.
One weak or unreadable source does not stop the others. Native configuration loads
once, native request/reply exchanges stay serialized, and the combined plan retains
every source. Keep one active invocation per tenant; do not launch competing CLI
processes. Use scoped answer/defer for exceptions. Commands that execute native
writes remain sequential; preparation does not post or verify ledger records.

Accept source-bound `verified` receipts as completed line/tax/total checks. Do not
repeat their Odoo reads, reclassify successful sources, or compare every line to
an original yourself. Scores are uncalibrated model confidence; source completeness
and native verification remain separate requirements.

For an invoice blocker, inspect only its question and source-scoped evidence:

```
eisledger-jev options KEY BLOCKER
# Narrow native alternatives by their actual meaning/code when needed:
eisledger-jev options KEY BLOCKER --query merchandise
eisledger-jev answer KEY BLOCKER --choice account:ACTUAL_CODE --because 'Evidence-backed treatment reason'
```

Choose the treatment using supplied facts, installed native knowledge/configuration
and comparable source-backed precedents. Ordinary accounting judgment belongs to
Sol; ask the client only for missing facts. An answer automatically continues the
same source. Other sources, original extraction and unaffected classifications
remain retained. Continuation replies contain only the affected source and batch counts; the saved evidence remains complete. Merge that update into your working assessment instead of rereading the batch. Changing account meaning/defaults can invalidate dependent tax
selection; a different account with unchanged tax dependencies does not replace a
strong tax decision. Sol review retains original confidence and separate attribution. A resolved decision may still show its original low score; the recorded Sol review explains why it can proceed. `options` exposes original confidence and chosen probability, with missing scores left null.
Do not reconstruct invoice JSON or switch to generic posting for a supported
classification blocker. Open an original only for a precise missing, conflicting
or suspect source fact; use retained quotations first.

Question responses deduplicate quoted evidence. Request `options KEY BLOCKER
--quote QUOTATION_ID` only when a truncated quotation leaves a specific question.
Extractor-inferred due dates are retained as inference evidence and automatically
excluded from native inputs/checks. Select supported native terms and let Odoo
calculate maturity; an inferred due date needs no personal original-page review.

For a missing delivery/payment-event date, preserve supported invoice economics
and the exact client question:

```
eisledger-jev defer KEY BLOCKER --owner client --because 'Please confirm the delivery date for REFERENCE.'
```

Only identified missing payment facts support this deferral. It does not invent a
date or certify Odoo's default due date. The pending fact remains in the result and
audit. No repeated extraction or classification can supply an absent client fact.

Once this batch's invoices/supports are completed, assemble the source audit without
transcribing facts or authoring an audit payload:

```
eisledger-jev audit KEY --output internal/JOB-source-audit.json --fiscal-folder NATIVE_FOLDER --assessment 'Supported scope completed; exact pending client facts retained.'
```

The helper archives originals and copies hash-bound extraction/classifications,
verified receipts and actual Gemini page coverage. Personal reviewed_pages remain
empty. It requires all current sources in the batch and completed delegated work;
unsupported sources need explicit ordinary audit decisions. Do not claim expert or
personal page review from delegated output. Read the compact audit result.
Use the fiscal folder already established from native period context; leave
`undated` when genuinely unknown. Invoice categories come from retained buyer/seller
roles. Other categories can be supplied as small choices, for example
`--archive 4=vat_tva/2026` when source 4 is VAT correspondence for that established
fiscal year. Keep the produced audit and archives unchanged. Add supplementary
operator notes separately; correct archive placement through these arguments in
a new audit checkpoint, without rewriting the delegated invoice facts.

For lost responses or needs_recovery, run `status KEY`, then `resume KEY` only when
exact native receipts/current readbacks establish the outcome. No new keys or blind
replay. Semantic answer/defer also refuse uncertain native outcomes. A confirmed
native rejection or unsupported helper shape needs precise generic Odoo treatment;
retain the failed evidence, and do not run speculative repair permutations.

For POS, sale, tender and settlement are separate stages; summaries/remittances are
not new sales. For bank import, establish account use/ownership and native journals.
Reconcile when relevant sources are recorded, and when new evidence/native state
changes readiness. The tool sweeps the current backlog; unmatched items need not
be missing invoices. Never infer fees, allocations, rates or balances.

Finish ordinary workbench settlement, generated-artifact inspection and result
composition. Reuse the helper's source audit and receipts; do not build a second
source audit. Sol owns final scope, precise exceptions and one consolidated draft
reply. No external filing, submission or payment authority is added.
