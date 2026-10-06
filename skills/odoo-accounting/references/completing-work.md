# Completing accounting work

Use this method for the work actually in scope. A name-only inquiry does not
require an invoice checklist; an invoice does not require reading every payroll
reference. Exact fields, operations and supported outputs come from installed
Odoo knowledge, not from assumptions or a parallel calculation engine.

## Decide what completion means

Before changing records, identify the intended outcome and what you will read or
open to verify it. Keep a short private working checklist for multi-part jobs;
reuse the existing audit rather than creating another ledger or client report.

| Work | Evidence of completion |
| --- | --- |
| Company setup | Supported fields saved on the assigned company and read back against attributed evidence; unresolved fields named separately. See AGENTS.md for identity-field ownership. |
| Invoice or bill | Source linked to one intended record; partner, dates, currency, lines and Odoo-computed amounts checked against the document; intended draft/posted state read back. |
| Bank matching | Source rows accounted for as matched, duplicate or unresolved; related records and residuals read back. Recording a payment does not prove bank reconciliation. |
| Payroll | Each affected employee's supported work completed; current case diagnostics and actual generated package inspected; missing employee inputs do not hide completed work for others. |
| TVA or annual accounts | Exact period and preparation purpose established; supported ledger work complete; applicable generator controls checked; generated files inspected and linked to their immutable versions. |

A supplier-charge query is separate from missing accounting inputs. When invoice
identity, dates, currency, line amounts and supported treatment are evidenced and
Odoo verifies the printed totals, complete posting and an evidenced payment match;
retain any suspected overcharge as a precise review exception. Do not alter the
printed amounts or suspend supported recognition solely because a fee description
looks duplicated. If the actual amount or treatment needed for posting is unknown,
retain that specific blocker and complete unaffected work.

An unresolved item can be properly handled without the underlying task being
complete. Record both facts; do not turn partial progress into a readiness claim.

## Close the execution loop

1. Read the source and existing state. Check prior processing using stable business
   identifiers, not just filenames. Resolve the assigned entity before mutation.
2. Establish supported inputs and classification. Discover only the fields and
   operations needed for this action. Record material provenance and uncertainty.
3. Make the supported change through Odoo; retain the actual returned record IDs.
4. Read those records back. Compare the intended fields, state and Odoo-computed
   amounts with the source and requested outcome. A successful RPC only proves
   the call returned, not that the accounting task is complete.
5. Preserve source-to-record-to-output linkage and update the private checklist.
   Report an unfinished part explicitly rather than silently skipping it.

After an error or uncertain response, inspect current state before retrying:
earlier operations may already have committed. Do not restart an entire batch
or recreate records because the final reply failed. Reuse verified completed
work; if the cause remains unresolved, stop that operation and record the gap.

Use the fail-fast batch and partial-failure method in [RPC execution](rpc-execution.md)
for dependent calls. A final successful shell exit cannot establish that all earlier
operations succeeded; the recorded per-operation results and ledger read-back do.

## Account for every input

For each source document or independently meaningful item, retain its disposition
in the existing audit: processed with record references; duplicate with the
existing reference; excluded with a reason; or unresolved with a precise question.
Preserve originals in every case. One file can contain several invoices or both
relevant and unrelated evidence; do not treat a filename as the accounting unit.
Check extraction/page completeness before claiming the whole document was reviewed.

For batches, reconcile the source inventory with these dispositions. For a single
document, a concise audit entry is sufficient. Do not generate busywork reports
or expose private audit metadata as client documents.

Keep reusable facts in the existing private audit with their source path/page,
effective period, Odoo destination and application status. A fact read from a
document is not yet a verified ledger input. Use this index to find the originals
in later jobs; do not promote prior agent summaries or blocker claims into evidence.
Search onboarding and earlier correspondence as well as the latest attachments
before calling a fact missing. Historical facts apply to their period, not
automatically to the current company configuration. Retire superseded claims with
links to the correcting evidence; preserve the original trail.

## Assign the right owner to a blocker

- **Client fact:** absent or contradictory source information needed for a specific
  action. Search retained evidence first, then ask the smallest useful question.
- **Agent work:** evidence is available but configuration, entry, verification or
  export is unfinished. Complete it; do not ask the client to do it.
- **Capability gap:** the installed system lacks a required operation or fails on
  supported inputs. Inspect diagnostics and deployed guidance, retain useful inputs,
  and report the internal gap. Never replace a missing calculation with your own.
- **Professional judgment:** supported preparation is complete but requires human
  assessment before external action. Package the work for the separate review
  workflow; this is not a missing client document or permission to submit.

For an error, retain the attempted model/method and diagnostic without credentials.
Check the input shape, live field/selection names and documented method signature
before declaring a capability gap. Correct supported input/configuration mistakes
on the existing record; do not repeat the same failed call unchanged. Distinguish
a missing method from an access denial. Neither is established by an invalid field.

For unmapped balances, use source classification and installed mapping guidance to
configure supported mappings, then read back Odoo's controls. Do not ask a client
to choose technical field IDs, invent a leaf allocation or bypass a failed control.
Report the precise unsupported mapping if the available evidence cannot resolve it.
Explain which preparation/period an exception affects; an open payment residual
is not by itself evidence that every tax or annual report is blocked.

For annual accounts, use the installed `inspect_preparation` diagnostic to gather
configuration and mapping gaps together before attempting generation. For payroll,
read `prepare_maximally`'s per-case outcomes and `inspect` diagnostics: a successful
RPC can still contain failed calculations. Apply supplied employer/employee facts
with their evidence; if investigation establishes a genuinely missing client fact,
use `record_missing_fact` on the affected case. Do not repeatedly recompute unchanged
failures or leave them labelled as generic agent work while requesting client input.

## Revisit dependent work

### Opening balances and comparative periods

On takeover or opening setup, distinguish the current-year opening position from
the prior-year comparative evidence. One document can establish both. A posted
opening entry on the first day of the current year does not populate a ledger
report ending the previous day. Preserve each evidenced period and source link;
read back the annual generator's actual comparative inputs/output before marking
comparative setup complete. An absent Odoo record is not absent client evidence.

Use the installed annual-accounts source-mode guidance to represent supplied
comparatives. Do not add a second opening journal entry or move dates merely to
fill a report: that can double-count balances or change period treatment. Verify
both comparative figures and the current opening position after any supported
import/correction. Do not label management evidence as audited unless it is.
If the supported workflow cannot represent available evidence, record an internal
capability/configuration gap, not a request for the client to supply it again.
Continue unaffected preparation while resolving that gap; never invent zero
comparatives or claim the complete package is ready.

When new evidence arrives, identify the earlier blockers it resolves and the
records or preparations affected. Verify what is already done, finish newly
supported work and reassess the exact affected periods. A missing invoice arriving
can unblock a quarter; closing confirmations can unblock annual accounts.
Neither arrival proves completeness by itself. Check remaining exceptions,
prior versions and filing evidence before generating or replacing a preparation.
Do not rerun unrelated periods or promise an unscheduled future job.

## Complete accounting and hand off

For routine accounting, finish through the accounting-workbench skill's
`decide --prepare --output NEW_DIR` path. Verify changed accounting records against
source evidence. Keep every unresolved accounting fact and client question explicit.
Code then calculates VAT and annual-account drafts, runs native controls and exports
unchanged reports after Sol exits. Do not generate, inspect or verify report PDFs,
assemble per-report mappings, assess report scopes or retry generation during routine
completion. Internal report failures remain code-owned and preserve available copies.

A generated draft does not prove complete trading records, filing eligibility or
external submission. Source completeness remains an accounting judgment; explicit
external filing still requires human review. That human review is separate from Sol.
Advanced export commands are for explicitly requested operations, not routine handoff.

Confirm each artifact in the result exists at its canonical tenant-relative path
and corresponds to the cited Odoo version. The orchestrator owns publication,
vault links and delivery; do not invent a link or claim a download was tested
without observing it. Local generation is not proof of publication or submission.

Finally compare the client reply with the verified outcomes and unresolved input
requests. Send one consolidated update. Keep technical evidence in the audit and
reviewer material in the separate review workflow. Never describe an artifact,
posting, reconciliation or external act as complete solely because it was planned.
