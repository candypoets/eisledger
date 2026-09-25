# Actino: main execution trace versus committed Jev replay

## Evidence

Main job `job_18b2e84a61d2423ba220`:
- `/srv/eisledger/jobs/job_18b2e84a61d2423ba220/codex-events.jsonl`
- `codex-model.json`: requested `gpt-5.6-sol`, 31 supplied page images.
- `/srv/eisledger/tenants/tnt_88e25d921319d3cbbc4a/workspace/internal/process_job_18b2e84a.sh`
- The trace contains one persistent Codex turn and 17 completed command executions.
  It reads the Luxembourg accounting and Odoo skills, original engagement,
  attachments and native chart, records bills, checks native results and corrects
  a Nexus rounding discrepancy within that same session.

Current replay `job_6dff6557897b4ce09e4c`, implementation `3eeb2e1`:
- Isolated tenant `tnt_58f47f9c146628e2286c`.
- Original first email and eight unchanged target attachments, nine invoices.
- Workspace `internal/workflows/registry.sqlite` and
  `internal/jev/job-x0NmTD/` retain actual decisions and native outcomes.
- 227 Jev request artifacts: 101 tax applicability, 23 context retrieval,
  22 account hierarchy; other calls cover routing, intake, extraction and scope.
- 24 additional account/tax Luna invocations, apart from visual interpretation.
- Nine extracted, five posted. This is not accounting parity with main.

## Four remaining differences

| Document | Main executed | Current replay blocked on |
| --- | --- | --- |
| SNCF | Rail expense account 615230, gross 97.00, no VAT deduction | Luna requests business purpose despite receiving the original company-bookkeeping engagement. Its missing-source answer is collapsed into `account_candidates_require_narrowing`. |
| Amazon towels | Company supplies account 603500, 5.82, native intra-community goods tax | Jev first narrows to inventory. Luna later sees the full chart but demands business-versus-private/resale clarification. |
| Dropbox | IT expense account 613200, gross 119.88, empty tax list; corrected invoice requested separately | Tax interpreter reports conflicting supplier VAT/reverse-charge evidence. Our selection contract requires a native tax ID and cannot express main's separate bookkeeping and unresolved VAT treatment. |
| January parking | Parking expense account 616800, source net 3.93, VAT .67, gross 4.60 | Correct amount/date extraction, but text-only tax interpreter requests the parking location from a 560-character excerpt. |

Main's executed choices above are observed behavior, not independent legal
validation of every treatment. Main also mis-transcribed the SNCF reference in
its creation script and used a questionable parking receipt identifier. Those
errors do not explain or excuse the current completion gap.

## Architectural causes visible in the logs

1. **Reading and treatment are disconnected.** Multimodal extraction now works
   on all nine documents, but account/tax interpreters receive text passages,
   not original page images. A dedicated invoice prompt is not the only decision
   point: subsequent independent classifiers can reject a correctly read invoice.
2. **Context is lost between decisions.** The four blocked interpretation inputs
   contain their primary document and client email only. Main retains the full
   packet and accounting playbooks. Odoo VAT remains unset in the current inputs;
   company-identifying evidence on other invoices is not selected into these
   packets. Cross-document facts need explicit provenance, not blind propagation.
3. **Premature account narrowing adds failure paths.** Actual Luna call 13 received
   only equity/provision/liability candidates for Nexus startup participation;
   call 3 received only inventory candidates for towels. Broad-chart recovery
   repaired Nexus, but this is avoidable interpretation work.
4. **The contract cannot express partial completion.** `validateInterpretation`
   requires a supplied tax ID for selection. Main can book a supported gross
   expense with VAT deduction unresolved; our mandatory tax selection blocks the
   whole invoice. Supporting that requires an explicit recording treatment and
   retained tax-review outcome, not selecting an arbitrary zero-rate tax.
5. **Account blockers lose their meaning.** `invoiceTreatment` retains account
   decision/evidence but drops its blocker and rationale. Tax blockers retain
   them. Missing-source account answers therefore become generic internal
   account selection errors, impairing correspondence and recovery.
6. **Multiple calls do not provide equivalent reasoning.** The run performs
   tax screening per line in batches of 18 candidates, then separate account/tax
   selection and fallback calls. Main reaches a coherent document-level decision
   and can inspect/correct Odoo results without resetting that reasoning context.

## General direction supported by this comparison

Retain the durable event engine, tenant isolation, source verification and native
Odoo calculations. Replace fragmented invoice treatment with a whole-invoice
assessment receiving original images, extracted facts, original client goal,
relevant company evidence and complete native account/tax choices. It should
return a coherent per-line recording plan plus separately scoped unresolved
questions. Preserve explicit no-deduction/withheld-tax treatment only where the
source and supported bookkeeping policy justify it, without asserting tax closure.
Use Sol as the measured baseline on these exact inputs before attributing the gap
to Luna or claiming model parity. A new prompt alone does not repair the contract.
