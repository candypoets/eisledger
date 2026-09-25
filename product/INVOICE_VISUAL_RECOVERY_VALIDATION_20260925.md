# Invoice visual recovery — 25 September 2026

## Implementation

The existing Luna invoice fallback now receives all prepared original page images,
with full OCR/embedded text as supplementary evidence. Trusted manifest pages are
copied to tenant evidence storage for subsequent runs; their bytes, count and
hashes are checked before attachment. Model-selected paths are never used.

Requested fields can cite a page and a faithful visual transcription, with the
image hash retained in the extracted fact. Such a transcription is a model
observation, not a claim that OCR confirmed the text. Text-only evidence still
requires exact source substrings. Missing or low-confidence Jev fields and bounded
Jev extraction failures use the same fallback. Accepted Jev fields are retained.

Only an explicitly confirmed absent due date is omitted from Odoo inputs.
Unreadable or ambiguous printed optional fields remain unresolved. Absent net/tax totals are not
invented; available printed totals, every supported line input, and gross total
remain checked against Odoo. Odoo owns every calculation. Ambiguous or incomplete
line structures still block recording.

## Verification

- 45 focused JavaScript checks passed, including absent due date handling,
  wrong gross total rejection, and exclusion of page metadata from text retrieval.
- 12 document extraction Python checks passed, including retry after removal
  of the original job directory.
- Paired deployment verified production/test application image parity. Production
  mailbox orchestrator remains stopped.

## Real first-email replay

- Original main Actino email 56, all 21 attachments, no later clarifications.
- Fresh live Odoo tenant: `tnt_b94c8506fe63d61c25fa`.
- Job: `job_a4223072228e46ce8dc3`.
- Evidence: `/srv/eisledger-test-library/accounting/actino-first-20260925/visual-rerun-3`.
- Main baseline: 11 effective posted purchase documents.
- Previous branch replay: no posted bills, company identity now resolved, several
  invoice extraction failures.
- Completed: **2 posted bills**, verified by native Odoo readback:
  `T9JWYO6U-0006` and `T9JWYO6U-0007`, each EUR 19.66.
- No parity claim: main posted 11 effective purchase documents. The branch before
  visual recovery posted zero; both successful visual replays posted two.
- Luna returned page-cited facts and a 15-line extraction on a real source, but
  extraction success is not equivalent to a supported/posted accounting document.
- Final correspondence truthfully reports partial completion and internal checks,
  but supplies neither the requested account balances nor a detailed progress list.

### Remaining coverage gaps

- Earlier document classification is still text-based: Amazon, SNCF and photographed
  receipt admission can fail before invoice visual extraction is reached.
- The invoice line contract demands explicit quantities and tax-exclusive unit
  prices/line amounts. Gross-priced, discounted and amount-only lines remain
  unsupported even when their printed values are readable. They require an Odoo
  input-path improvement; the extractor must not compute replacement prices.
- Sean invoices lack printed currency; the replay intentionally excludes the
  later client clarification. Missing facts must remain unresolved.
- Ambiguous slash dates are not guessed. Unambiguous slash dates and explicit
  printed currency designators (e.g. `$US`) now have lexical native conversions.

The full replay above predates the final tightening requiring explicit
`absent_fields` claims before an optional due/net/tax field may be omitted.
That change is covered by a focused regression test, and is checked separately
against real page inputs in `visual-prompt-check`; it does not establish a new
full-batch posting result. Both checks passed in the deployed agent image:
OpenAI returned a complete line and `absent_fields: ["tax"]`; Nexus retained its
printed date/currency/total, returned null for the ambiguous due date and made
no false absence claim. Its gross-price line remains unsupported.

The first visual deployment replay (`job_a123d11aecd44aa7b53a`) exposed a
context payload regression: duplicate extraction metadata exceeded the text
retriever limit. This was fixed, regression-tested and redeployed before the
fresh replay above. The failed run remains preserved in `visual-rerun`.
