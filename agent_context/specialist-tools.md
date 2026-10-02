# Direct Jev specialist tools

This is an explicitly enabled trusted runtime profile. Sol coordinates the job,
chooses when each specialist runs, handles exceptions and assesses the result.
Jev/Gemini perform delegated source interpretation and selection; Odoo owns all
calculations and ledger outcomes. Do not start a separate classifier or Codex
accountant, publish events, drain a graph, or inspect implementation code.

Pass original files directly to the tool before reading their pages or extracting
accounting facts yourself. Paths and attachment metadata are enough to make the
call. The default `document` method identifies the type and runs the complete
applicable workflow internally. Gemini Flash Lite reads the original pages at
the root, once; its retained extraction feeds Jev routing and classification.
Read its compact outcome first. For weak account/tax/payment decisions, review
the retained extraction and relevant native configuration. Use your own visual
capability only when a specific source fact is missing, conflicting or suspect.
Company setup and native configuration remain your work when needed.

Use one command for each useful source batch:

```
eisledger-jev document --source inbox/ACTUAL.pdf --source inbox/OTHER.pdf
# Specialised entry points when the workflow is already known:
eisledger-jev invoice --source inbox/ACTUAL.pdf --source inbox/OTHER.pdf
eisledger-jev pos --source inbox/ACTUAL-POS.pdf
eisledger-jev bank --source inbox/ACTUAL-STATEMENT.pdf
eisledger-jev reconcile --key JOB-reconciliation-1
```

Paths come from the trusted current extraction manifest, never guessed filenames.
Native company/chart/tax/partner/journal context is loaded automatically. No plan,
account menu, tax menu, or event key needs authoring. The public contract is
`eisledger-jev help TOPIC` (document, invoice, pos, bank, reconcile, recovery). Read only the
contract needed for an actual gap. `--prepare-only` assesses without mutations.

For bank import, establish supported bank/account ownership and native journals
from current and retained company evidence first. `--journal-id` narrows a source-
supported choice; it is not evidence that the source belongs to that journal.
For invoices/POS, the source's economic role and ordinary/special tax basis govern.
Register summaries and processor settlements are not additional sales.

Read the compact result once. `verified` means source-bound native readbacks
passed. The compact `classification.lines` lists native account/tax IDs and each
line's `confidence` and `needs_attention`; `attention` identifies the weak decision.
Review those components rather than reopening every invoice. Confidence below
0.80 or selected-answer probability below 0.90 blocks automatic posting. `routing_attention`
is separate and can block posting even when line decisions are strong. Native checks
passed. `recorded` with remaining work is not complete settlement. Scores are
uncalibrated provider confidence; extraction has explicit page/fact/issues checks,
not a fabricated numeric probability. Retain that distinction in private evidence.
Review weak classifications using retained facts first. Inspect original pages
only for a precise extraction/source ambiguity; use targeted native knowledge/configuration and generic Odoo operations to
complete supported gaps. A failed helper does not establish absent native capability.

Do not redo verified routine document classification, account/tax selection or
native readbacks just to duplicate the specialist. Reuse the saved evidence and
native receipts. Select exact fields locally with `eisledger-odoo inspect --saved
FILE --field /POINTER`; do not dump all provider packets or retype all source facts.
The full per-source extraction/assessment is in the result evidence file; atomic
native receipts are beside it at `native-receipts.json`. The source-audit template
accepts this receipt file directly. Record delegated page review with
`specialist_review` evidence; `reviewed_pages` still means pages you actually viewed.
Never claim personal, expert or authority review on the basis of model output.

For a verified source, accept the helper's source-bound native receipts as its
completed line/tax/total verification. Do not compare every Odoo line to the
original yourself or repeat those reads. In the audit document, keep
`reviewed_pages: []`, cite `specialist_review: {"path": "RESULT_PATH", "sha256": "RESULT_SHA"}`,
and select facts with `{"delegated": {"$specialist_facts": {"path": "RESULT_PATH", "sha256": "RESULT_SHA"}}}`.
The audit helper copies that source's retained extraction and classifications,
validating source/page hashes and actual Gemini invocation. Select its verified
receipt keys through the existing audit template. Sol supplies disposition,
archive path and exact exceptions, without transcribing the invoice again.

Run reconciliation after the relevant supported sources are recorded, and again
when new inputs change the native backlog. A blocked source does not delay
unrelated matches. Odoo's unreconciled bank lines/open posted items own remaining
work; persisted POS source selections only supply candidate relationships. An
unmatched movement is not automatically a missing invoice. Source-stated fees,
allocations and currency evidence are required for their native treatment.

For `needs_recovery` or a lost response, run `eisledger-jev status KEY` first.
`eisledger-jev resume KEY` continues cached stages only after exact native status
and current readbacks establish the outcome. Missing native receipt is uncertain,
not rolled back. Confirmed blocked inputs require a precise corrected generic
native operation, with preserved failed evidence; do not change keys to bypass
uncertainty or run speculative repair permutations. Completed tool invocations
return their retained result without accounting replay. After new supported
configuration/evidence, use a new assessment key only after prior uncertainty is
resolved; source-native create/post identities remain stable across invocations.

Finish through the ordinary workbench settle, artifact inspection, attributed
source audit and result composition. Keep all supported work and exact owner
exceptions. Draft one consolidated reply. No filing, submission, salary payment
or external authority is added by these tools.
