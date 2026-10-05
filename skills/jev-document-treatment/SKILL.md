---
name: jev-document-treatment
description: Delegate incoming invoice, POS and supporting originals to the Jev CLI before reading their contents; review compact retained questions and continue cached work in batches.
---

# Jev document treatment

For a current document packet, start with:

```
eisledger-jev prepare
```

The helper selects originals from the trusted current-job manifest, verifies their
byte hashes, extracts with Gemini, routes internally and prepares with four source
workers. Sol need not read the manifest, OCR, images or filenames to classify them.
Source IDs are tenant-scoped original SHA-256 hashes; select a subset with repeatable
`--source-id ID` only when the requested scope requires it. Preparation does not post.

Read per-source states and original confidence. Questions include the scoped line,
shared invoice context, source quotations and installed choices. Use accounting
judgment on these facts; do not independently calculate accounting amounts.
Shared context/quotation handles refer to objects in the same response.
A `partial` packet with `execution_state=completed` has finished preparation with
review exceptions. It does not need status polling or recovery. If no supported
questions remain, preserve the exact gaps and finish the preparation summary.

Resolve supported questions together, with a reason for each choice:

```
eisledger-jev resolve WORK_ID --answer QUESTION_ID CHOICE_ID 'Source-backed reason' --answer OTHER_QUESTION OTHER_CHOICE 'Its reason'
```

The helper validates the batch first and continues each affected source once using
cached extraction/classifications. Changed dependencies may yield new questions.
Original confidence remains unchanged; Sol review has separate attribution.
Use `--defer QUESTION_ID 'Client question'` only for a question marked deferrable.

Replies contain bounded question pages. `question_page.next_offset` identifies
unseen questions: use `questions WORK_ID --offset N` when needed. After resolving,
the reply starts at the remaining questions. For a missing native alternative use
`questions WORK_ID --question ID --query 'actual code or meaning'`; for a specifically
truncated quotation use `--question ID --quote QUOTATION_ID`. Avoid repeated broad
inspection, invoice JSON, provider logs or original-page checks on every source.

On an interrupted or failed attempt, keep its work ID and use `eisledger-jev recover
WORK_ID`. It inspects exact native outcomes before resuming retained work. Do not
make a new work key or replay uncertain mutations. Preserve unsupported POS/native
shapes and missing facts as precise exceptions; finish unaffected work.

Open an original only for a specific missing, contradictory or suspect source fact
that retained quotations cannot answer. This delegation replaces routine personal
page review for this workflow; report delegated coverage honestly. Existing native
execution, settlement, artifact review and source-audit contracts still apply when
the requested scope includes ledger completion.
