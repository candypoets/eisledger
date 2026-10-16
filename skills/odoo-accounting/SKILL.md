---
name: odoo-accounting
description: Discover and use the assigned Odoo instance's accounting knowledge, records, calculations, and generators. Use before inspecting or changing tenant accounting, payroll, or filing records.
---

# Odoo accounting

Odoo owns the ledger, tax/rate application and all accounting calculations. The
agent supplies evidenced facts and classifications, invokes Odoo operations and
reads their outputs. No independent arithmetic, calculation scripts, spreadsheets
or ad hoc formulas may replace Odoo, including for unsupported cases.

Use localization guidance to understand the input fields, configured categories,
fiscal context and operations needed for the task. Routine entry does not require
reading formulas or rate tables. AGENTS.md defines your administrator-equivalent
access and external authority boundary.

## Discover the installed system

Reuse trusted prepared tenant context, discovered contracts and successful
readbacks. Query `context` for missing, changed or contradictory context. Use
`knowledge` to discover an unfamiliar topic, then `knowledge TOPIC` and its
needed sections. These tools are not a mandatory startup sequence.

Choose the relevant topic from the catalog. A topic overview contains document
hashes/section numbers, database/code versions and registry availability. Read the
needed text with `knowledge TOPIC --document RESOURCE --section NUMBER`; omit
`--section` for that whole document. Reuse guidance already read in this job;
reserve `--full` for a question that requires the complete topic.
`upgrade_pending`, missing fields or absent
methods identify capability discrepancies to investigate, not missing client facts.
The catalog is a discovery aid, not a command allowlist or a prerequisite for
supported work. Knowledge versions are context, never a calculation gate.

Inspect other models and fields with the ordinary tenant-bound command:

```text
eisledger-odoo call MODEL METHOD --args-json 'JSON_ARRAY' --kwargs-json 'JSON_OBJECT'
```

Prefer `eisledger-odoo fields MODEL FIELD ...` for the specific contract, or
`fields MODEL --match TEXT` to discover names (literal substring; repeat for OR).
The unfiltered directory lists all
fields; do not dump full model metadata when a targeted query answers the question.
Inspect required fields, relations, selections and help. Do not transfer selection values
between similar models. Keep the small discovered contract with the existing
working evidence and reuse it; refresh after a version change or contract error.
Use `records MODEL --fields FIELD ...` for bounded record pages; follow `next_after`
with `--after` while `has_more` is true. Select actual IDs without JSON using
`--where id in 17,18`, or source references with `--where ref = VALUE`; values take
the native field type. Repeat filters as AND; `workbench-help query --field /request`
documents explicit TYPE:VALUE literals for dotted paths, complex domains and explicit inactive-record context. For large native
fields use `--save FILE --field POINTER`, then read other saved hash-bound pointers
locally. Generic `call MODEL read --args-json '[[ID],["field"]]'` remains available.
Method signatures
come from installed knowledge/source, not field metadata; do not probe guessed
method-name variants. Inspect installed modules through
`ir.module.module` when a topic or capability is absent. Read the Luxembourg skill
for source-version fallback and official research when documentation has a gap.
Read only the relevant topic; linked source documents are also shipped under
`/opt/eisledger/odoo_addons/` for inspection. Check deployed versions before relying
on a worker's source copy. Never read or expose the mounted credential file.

## Work from records and evidence

The accounting workbench skill owns execution, recovery and handoff. This skill
supplies native discovery and accounting operations. Read
[Completing accounting work](references/completing-work.md) for an unfamiliar
outcome check or dependency boundary. Successful helper receipts already contain
readbacks: reuse checked fields and compare remaining relevant outputs to source.
Fetch missing or changed state rather than repeat verification queries.

Search stable business identifiers and prior postings before creation. Inspect the
source documents behind comparable entries before reusing their treatment. Choose
products/categories, accounts and fiscal-context inputs from transaction evidence.
Use configured product/account taxes and fiscal-position mappings for tax selection;
do not assume a generic category alone determines the rate. If an explicit tax
record is needed, use the applicable configured mapping, never an invented percentage.
Invoke Odoo's calculation, preparation and correction operations; use Odoo reports
for reconciliation totals and the shared completion checks to verify the outcome.

For payroll, use the discovered case setup and inspection APIs. CLI `call ... inspect`
returns a summary with effective hours, amounts, exceptions and artifacts; add
the CLI flag `--full` only when those calculation/source payloads are needed (not
an RPC keyword). JSON is compact by default; `--pretty` changes whitespace only.
Immutable Odoo evidence is unchanged.
Distinguish
configuration work, genuinely missing evidence and professional judgment using the
current case diagnostics. Complete every supported employee. Diagnose a calculator
limitation, preserve supported inputs and record the exact missing Odoo operation.
Do not calculate outside Odoo or hand-write a replacement formula to bypass the gap.

Preserve posted history through appropriate reversals and corrections. Changes to
lock dates follow the explicit-request rule in AGENTS.md. For bulk work, inspect
counts and representative records first, then verify the resulting counts and totals.

## Execution references

- [Compact workbench](references/workbench.md): bounded inspect, source-bound apply,
  native settlement and compact status with idempotent readback/recovery.

- [Record operations](references/record-operations.md): queries, posting, corrections
  and completing drafts before immutable transitions.
- [RPC execution](references/rpc-execution.md): inspect `evidence-contract` before
  sealing evidence; use `evidence-apply` for atomic evidence
  application, `--args-file` for complex calls, and `batch` for dependent RPCs. Owns
  exact identifier transcription, returned-ID references and failed-call receipt review.
- [Payments and reconciliation](references/payments-and-reconciliation.md): ledger payment
  recording and bank matching with `bank-context` and `reconcile-check`; this
  supplies no bank payment authority.
- [Artifact export](references/artifact-export.md): copy rendered immutable XML/PDF
  bytes to the workspace, verify and register them for publication.
- [Evidence archive](../luxembourg-accounting/references/evidence-archive.md): canonical
  evidence/report paths and source metadata.

Localization, TVA, annual accounts and payroll procedures are maintained with their
Odoo modules and retrieved through `knowledge`, rather than duplicated in this skill.
