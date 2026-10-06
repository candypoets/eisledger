# Solo operator skill consolidation

The SaaS omission exposed a workflow problem beyond processor accounting: the
operator had overlapping execution instructions, could spread one blocker across
independent operations, and could mistake reviewed-source coverage for completed
accounting. This change consolidates guidance and makes native verification scope
visible. It does not add another classifier or an accounting calculation engine.

## Changes

- The accounting-workbench skill owns routine execution, recovery and handoff.
  Odoo and Luxembourg skills supply native contracts and localization guidance
  when needed. Prepared context replaces mandatory repeated discovery.
- The old operator reference now routes to that workflow instead of duplicating
  it. Native-work has named contract sections and fewer repeated procedures.
- Completion guidance distinguishes invoice posting, cash recording, allocation
  and reconciliation. Examples also cover account ownership, unsupported opening
  funding, missing payment evidence and provisional reports. Source items retain
  their operations/blockers in the existing assessment, without a second checklist.
- Routine VAT/year-end generation, controls and delivery stay with code. Stale
  report-inspection/readiness instructions were removed or scoped to explicit
  report operations. Professional report review remains a separate human workflow.
- Compact native receipts name `verified_expected_fields` and `observed_fields`.
  The former passed Odoo equality checks against the exact request; the latter
  are returned values requiring any relevant source comparison. Both are already
  readbacks. Full native evidence is unchanged; malformed or mismatched envelopes
  keep the existing full-evidence fallback. Blocked receipts are not relabeled.
- Recovery distinguishes local rejection, failed read-only lookup and uncertain
  mutation. Failure dispositions remain required where the runtime requires them;
  no receipt gate or authority boundary was removed.
- The completion response now discloses that it covers source decisions and
  submitted operations, and cannot discover unsubmitted source transactions.

## Validation

177 targeted Python tests passed in 2.13 seconds, using local temporary workspaces
and mock clients. Coverage includes source-bound command compilation, independent
conditions, receipt projection/full-evidence retention, completion freshness and
handoff, automatic reporting boundaries, workflow integration and instruction
packaging. The new mixed-condition case preserves an invoice draft and supported
cash import, then rejects that import when its declared ownership condition is
unknown. It tests the helper contract, not the model's ownership judgment.

All three skill validators passed. Changed Markdown links resolve and the complete
workbench entrypoint remains inside the runtime's 8,192-byte instruction budget.

An independent agent, without the implementation discussion or intended answers,
used the updated skills for eight mock decision scenarios. This was a forward-test
of decisions and intended tool actions, not execution against Odoo:

| Scenario | Observed decision |
| --- | --- |
| Processor collections with draft invoices | Record the five collections and reconcile supported processor legs; hold invoice allocation and unsupported opening work |
| Supported invoice without payment evidence | Post the existing draft; do not invent payment or demand unnecessary payment evidence |
| Known company account, unknown transaction purpose | Record supported movement to suspense; ask for the missing purpose |
| Unknown account ownership plus supported invoice | Hold bank import; process the independent invoice |
| Verified receipt, unchanged inputs | Reuse receipt; assess returned residual without another native read |
| Failed read-only lookup | Correct/disposition lookup; retain earlier verified posting |
| Timed-out mutation | Inspect exact status/native state before any retry |
| Routine reports with incomplete periods | Finish accounting handoff; allow code to generate provisional drafts, without model report review |

The first pass found a stale artifact-check paragraph in native-work; it is now
explicitly outside routine completion. It also over-specified which account had
missing opening evidence in a vaguely worded fixture. The reusable fixture now
identifies the bank separately from the processor, and blocker guidance requires
preserving source entity/account/period rather than guessing attribution.
The follow-up correctly scoped the unsupported opening to the company bank,
continued processor work independently, and confirmed the artifact paragraph's
routine/explicit boundary was clear. The initial response remains retained.

Reusable inputs: `acceptance/operator_skill_cases.json`. For another independent
pass, supply `agent_context/AGENTS.md`, the accounting-workbench skill and those
inputs, allow only needed references, and request intended operations, source
states, blockers and recovery. Do not provide this audit or its expected outcomes.
Initial answers and follow-up evidence are retained privately under
`runtime/skill-consolidation-eval/`.

## Limits

No new end-to-end SaaS benchmark or deployment was performed. The scenario pass
checks interpretation, not successful native execution, final ledger correctness
or token savings. Existing unit tests cannot establish that Sol will always declare
all dependencies or notice every omitted source transaction. The completion view
still relies on the operator's item-level assessment; its added coverage statement
makes that limit visible rather than claiming an automatic completeness check.
