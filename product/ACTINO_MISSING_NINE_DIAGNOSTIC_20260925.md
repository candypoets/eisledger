# Actino: targeted diagnosis of the nine missing postings

## Scope and result

Tested only the **eight original attachments representing nine purchase documents**
that main posted and this branch did not. Amazon contains two invoices in one PDF.
The two already-posted OpenAI invoices, out-of-period documents, duplicates, Sean
invoices, Pulse proforma and Kimi invoice were excluded.

The deployed application code and agent image were used unchanged:
`sha256:6318c08a1d1e92b06c6ec54d3133ebc7ff0e0fe7ac8ab28f887e2fc0addb0ee1`.

- Ran the actual document classifier with actual Jev/document-Luna providers.
- Ran the actual `invoiceExtraction` handler with actual Jev/multimodal Luna.
  For diagnostic isolation only, supplied the purchase-invoice hypothesis to
  extraction even when admission rejected the attachment. No main financial
  values were supplied as extraction answers. This bypass is not a production
  admission or permission to post.
- Used real company/schema context from isolated live test Odoo tenant
  `tnt_b94c8506fe63d61c25fa`, verifying its ledger UUID. Native audit contains only
  `get_param`, `read` and `fields_get`: no accounting mutations.
- Actual admission accepted four attachments and rejected four.
- **Direct extraction accepted zero of eight attachments.** All stopped before
  treatment/recording. This is an extraction/admission diagnosis, not a new
  end-to-end posting count.
- Confirmed all 12 page images were present in the respective Luna requests:
  SNCF 2, Amazon 4, other six attachments 1 each. Paths/hashes were verified by
  the shipped image adapter. This was not a text-only invoice fallback.

## Where the nine postings are lost

| Source | Main postings | Current test | Concrete missing capability |
| --- | ---: | --- | --- |
| SNCF 2026 purchase proof | 1 | Classified as expense receipt, tenant relationship unclear; direct extraction retained EUR 97.00 but failed reference/date/line requirements | Expense-receipt admission; use engagement context for unaddressed receipts; amount-based travel lines; source-date interpretation |
| Amazon four-page PDF | 2 | Correctly identified mixed document boundaries; direct single-invoice extraction kept the first supplier/reference/total | Decompose one PDF into two invoice cases with page provenance; the scalar invoice schema cannot represent both |
| Weezevent M170286797 | 1 | Read ticket description, quantity 1, unit price 21.37 and line amount 21.37; `lines_complete=false` because of gross discount | Represent gross discount 15.00 and paid total 10.00; distinguish pre-discount totals from final tax 1.45; let Odoo calculate |
| Weezevent M161920449 | 1 | Read ticket, quantity 1, unit price 12.82 and line amount 12.82; same incomplete-line outcome | Represent gross discount 7.50 and final paid total 7.50/tax 1.09 through native calculations |
| Dropbox R1QNKS1VKHM4 | 1 | Read supplier, reference, date, net 102.46, VAT 17.42, gross 119.88 and subscription description; blocked on absent quantity/unit price | Amount-only service line support; physical quantity and per-unit price are not printed |
| Nexus INV-1d63fea2-2026-0054 | 1 | Read quantity 1, printed gross unit price 50.00, net 42.74, tax 7.26; rejected gross price and ambiguous due date | Tax-inclusive native price input; preserve due-date ambiguity separately; native source-rounding verification |
| Two Orbility receipts | 2 | One unknown, one misclassified as bank statement; direct extraction inconsistent and inaccurate | Expense-receipt route; orientation/OCR quality; robust visual reading; receipt identifiers and dates rather than invoice-only requirements |

These are ordinary document structures. Seven missing postings are explained by
PDF decomposition, receipt admission and an overly narrow line representation.
The two photographed receipts also show genuine visual-reading errors.

## Misleading “missing fields” diagnosis

`invoice_interpreter.mjs:61` retains extracted lines only when
`lines_complete=true`. The schema at lines 13–17 has no representation for a
price basis or invoice-level discount. The prompt requires every line to have an
explicit quantity, a tax-exclusive unit price and a tax-exclusive line amount.

Consequently Luna can read **“Early Bird Ticket, quantity 1, unit price 21.37”**
correctly, notice the invoice's gross discount, and mark the structure incomplete.
The validator discards the entire line array. `invoice.mjs:114` then reports
missing description/quantity/unit price. That message does not mean those fields
were unreadable. It conceals an unsupported accounting representation.

The scalar `net`/`tax`/`total` fields also lack scope: in both Weezevent outputs
Luna selected pre-discount net/tax and the final paid total. These are individually
printed values but do not describe one consistent calculation. Merely relaxing
`lines_complete` would be unsafe and would not fix native verification.

## Admission gaps before invoice Luna

- Document admission still examines OCR/embedded text. Its Luna fallback is also
  text-based and only resolves kind/category/completeness, not company relationship.
- `expense_receipt` is a classifier choice but is absent from
  `ACCOUNTING_SOURCE_KINDS` in `document_events.mjs:37`. Correct receipt
  classification alone therefore does not start accounting.
- Multiple invoices in one file go to review; there is no invoice decomposition
  stage. Amazon's two invoices cannot fit the one-document/one-invoice contract.

## Same-model visual reading control

Used the same deployed Luna and original images, with a diagnostic schema that
allows multiple documents, optional quantities, gross prices and separate printed
discounts. This is a reading probe, not a replacement accounting handler.

Raw outputs recovered the core printed references/totals from all six PDF
attachments, including both Amazon invoices, both Weezevent discounts, Dropbox's
amount-only subscription and Nexus's gross price. This demonstrates useful
reading ability that the production contract cannot express.

Three of eight probe responses failed the diagnostic's exact value-in-quote
check (SNCF description paraphrase, one Weezevent citation, receipt capitalization).
Their raw outputs remain preserved and are not represented as fully validated
accounting evidence. Printed PDF amounts/references were checked against the
retained source text; the two receipt images were inspected separately.

## Photographs: actual accuracy limitations

The first photograph is sideways with EXIF orientation 1; the second has EXIF
orientation 6. OCR for both is largely garbage. File hashes confirm the correct
images reached the model.

Additional bounded tests isolated original versus upright images and retained
versus omitted OCR. Results were inconsistent:

- Original first receipt: Luna invented supplier `YTV Industries SA` and could not
  recover the amounts. That name is not visible on the source.
- Upright second receipt without OCR: Luna read printed net 3.93, VAT 0.67 and
  gross 4.60, but misread its identifier; the date parser rejected `17/03/26`.
- Keeping corrupt OCR with that upright receipt produced incorrect amounts.
- Upright first receipt without OCR still produced incorrect amounts. Rotation
  alone is not established as a sufficient fix.
- A same-input **Sol** control used the same production prompt/schema and images.
  It read the second receipt's amounts correctly but misread the first gross as
  4.80; both still lacked complete line inputs. Swapping the model alone did not
  make this handler succeed.

Page citations/hashes prove which image was supplied, not that the model's
transcription is true. These tests provide no basis to claim Luna matches Sol on
all receipt photographs, or that all nine failures can be fixed by prompt wording.
Two PNG orientation probes exceeded the existing 8 MiB image limit and were
excluded; the affected first receipt was retried using a derived JPEG with an
audited rotation. Originals were retained.

## Why main's broader prompt did better

Main's native ledger uses accounting representations our current handler cannot
produce: separate bills for the Amazon PDF, quantity-one expense/service lines,
post-discount ticket values, and a gross Dropbox expense without VAT deduction.
The original Nexus bill was reversed and replaced with a separate rounding line.

Main performed interpretation, representation, native recording and correction.
Our “targeted classification” currently insists on a particular precomputed
source layout and stops when it differs. Equal input images do not make those
execution capabilities equivalent. Main's posting count is a comparison baseline,
not evidence that every historical accounting choice should be copied blindly.

## Changes indicated by the evidence

1. Preserve complete source structure: separate documents/page ranges, printed
   amount basis, amount-only lines, discounts, and pre-/post-discount totals.
   Preserve useful partial facts with explicit representation blockers.
2. Add invoice decomposition and an expense-receipt accounting route. Provide the
   original engagement context for relationship assessment.
3. Map those structures into native Odoo gross-price, discount and amount-line
   operations. Odoo must own calculations and source rounding checks.
4. Normalize image orientation and reject/omit corrupted OCR as model context;
   verify hard visual cases and retain explicit uncertainty. Orientation alone
   did not solve the first photograph in this test.
5. Separate verbatim source dates/references from their supported normalized
   ledger representation; missing optional metadata must not be disguised as
   an inability to read an otherwise usable invoice.

## Reproduction and evidence

`/srv/eisledger-test-library/accounting/actino-first-20260925/missing-nine/`
contains exact inputs, `run.mjs` (current handler), `control.mjs` (visual reading),
orientation probes, same-input Sol probes, main native invoice lines, original
model outputs, page copies/hashes, read-only Odoo audit and `comparison.json`.

An initial harness invocation omitted the outbound Docker network. Its failed
requests are retained in `network-attempt` and excluded from findings. The actual
comparison ran with the normal Odoo and model-provider networks and completed.
