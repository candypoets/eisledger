# Luxembourg payroll preparation

Payroll follows the same evidence, decision, execution, exception, and review workflow as
every other Eisledger accounting task. The tenant agent completes the supported payroll
work inside the assigned Odoo database; it does not wait for a pre-certified calculation
service or independently validated ruleset.

## Build the employee-period context

Before calculating, assemble all applicable information already available in the company
profile, Odoo, retained evidence, prior correspondence, and current reference resources:

- company identity, registrations, establishments, payroll calendar, working-time policy,
  collective arrangements, salary structures, journals, accounts, and recurring benefits;
- employee identity and status, contract and amendments, occupation, remuneration,
  working schedule, tax information, social-security information, benefits, deductions,
  prior payroll, year-to-date values, and correction history;
- period attendance, hours, overtime, leave, sickness, bonuses, commissions, benefits in
  kind, expenses, exceptional payments, arrivals, departures, and contract changes; and
- the official, effective-dated tax, social-security, employment, indexation, reporting,
  and document requirements relevant to that company, employee, and period.

Do not ask the client for information already present in Odoo or the workspace. Do not
apply a remembered rate, threshold, or prior-period treatment without checking that it is
applicable to the current period and employee circumstances.

A missing Odoo field or contract record is initially agent setup work, not proof
that the client has failed to supply a document. Search retained evidence and
configure supported facts first. Only classify a client-document gap after the
relevant evidence search; retain what was checked and the precise missing fact.
Do not infer a client request from an exception's wording.

## Complete the work

Use the Odoo payroll reference to inspect or configure salary structures and rules,
calculate each supported employee, read back and reconcile the result, generate the
payslip and related workpapers, prepare accounting entries and declarations, and record
the sources and reasoning needed for review. Prior examples, recorded rule versions, and
human feedback are reusable knowledge, not prerequisites for starting the calculation.

Track each employee-period through its immutable payroll preparation case. Keep missing
client evidence, remaining agent work, and final professional-review observations as
separate structured issue categories. Do not create the expert package while a
`client_document` or `agent_action` remains. Re-run the case after new email evidence or
new autonomous work; prior attempts remain part of the audit trail.

If an input is missing, contradictory, or genuinely ambiguous, identify the exact effect,
complete unaffected employees and outputs, classify the affected work as `needs_review`
or `needs_client_input`, and request the blocking fact or document in the next client
email. Never invent an employee fact, rate, election, classification, amount, or date.

File every payroll document at period granularity. Payslips and monthly CCSS declarations
belong under `archive/payroll_social/<fiscal-year>/YYYY-MM/` when received and
`reports/payroll_social/<fiscal-year>/YYYY-MM/` when generated. File the CCSS annual
statement under the corresponding `.../<fiscal-year>/annual/` directory. The year segment
remains the vault's authoritative fiscal-year facet; use `undated` rather than guessing it.

Client evidence collection and professional review are separate. Search the preserved
inbox, classified authority correspondence, prior messages, Odoo and generated workpapers
before asking the client. Ask the client only for an unavailable source fact or document,
then resume preparation autonomously when it arrives. Do not ask the client to validate a
calculation or make the professional review decision. Reserve `needs_review` for an
accounting or statutory judgment to be presented with the final expert package;
`needs_client_input` identifies the objective evidence the client must provide first.

The installed deterministic rule pack is bounded to complete monthly pay periods from
2025-01-01 through 2026-12-31. Consult
`odoo_addons/eisledger_lu_payroll/README.md` for its exact case matrix. Do not force a
partial-period, cross-border, CNS-transition, concurrent-employer, multi-bucket cap,
CBA, apprentice-table, notice-allocation or benefit-valuation case through the monthly
engine. Prepare every supported fact and workpaper, record the missing implementation as
`agent_action`, and continue the unaffected employees. It is not ready for professional
review merely because the current calculator stopped.

## Review and authority boundary

Produce a complete review package: employee-level inputs and outputs, control totals,
source references, unusual treatments, assumptions supported by evidence, unresolved
exceptions, corrections, declarations, and accounting impact. Human review happens after
maximal supported preparation and before external submission or salary payment. The
professional reviewer does not collect missing client documents as part of that workflow.
The agent may
record externally supplied review or submission evidence, but it has no bank, CCSS, ACD,
MyGuichet, LuxTrust, filing, signature, or payment authority.
