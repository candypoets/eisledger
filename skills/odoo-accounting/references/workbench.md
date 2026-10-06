# Compact accounting workbench

Use the [accounting-workbench skill](../../accounting-workbench/SKILL.md) for
routine text commands and handoff. This reference documents advanced `apply` and
explicit settlement contracts when the routine helper does not cover the request.
It is not an additional completion sequence.

One continuous Sol operator chooses evidence-backed facts and accounting treatment.
The existing tenant Odoo boundary owns calculations and durable native receipts.
These operations add no external authority or separately privileged service.

Use `eisledger-odoo inspect` for bounded source manifests/excerpts, native company,
open invoices/bank movements, reference-match hints, draft state and blockers.
Hints are candidates, never matching/treatment decisions. The source manifest
reports visual coverage, not proof of review: inspect original prepared images.
`inspect --source s1-embedded --first 1 --limit 12` returns exact source text and
copy handles. `--field /company/name --field /settlement/drafts` selects JSON
Pointers; missing fields are errors. To inspect exact native fields, use a query
file: `{"model":"account.move","fields":["ref","state","amount_total"],
"domain":[["ref","=","INV-0001"]],"limit":20,"after":0}`. Keep its domain and
follow `next_after` while `has_more` is true. A default projection is bounded and
may omit relevant older records: choose exact fields, identifiers and pagination.
To rank actual historical account/tax combinations, supply `partner_ids` and
optionally `partner_name` in the query file; verify their source context before
reuse. Native open movement hints do not authorize reconciliation.

`eisledger-odoo apply internal/operations.json` accepts only an `operations` array:

```json
{"operations":[{"key":"invoice:S1:record-v1",
 "sources":[{"reference":"inbox/invoice.pdf","sha256":"ACTUAL_64_HEX_SOURCE_HASH"}],
 "steps":[{"id":"invoice","model":"account.move","method":"create",
   "args":[{"move_type":"in_invoice","ref":{"$source":"s1-embedded:L3:T2"},
            "partner_id":17,"invoice_date":"2025-12-10",
            "invoice_line_ids":[[0,0,{"name":"Source description","quantity":1,
              "price_unit":100,"account_id":43,"tax_ids":[[6,0,[27]]]}]]}],"kwargs":{}}],
 "verify":[{"model":"account.move","ids":[{"$ref":"invoice"}],
   "fields":["ref","state","amount_total","partner_id"],
   "expected":{"ref":{"$source":"s1-embedded:L3:T2"},"state":"draft",
               "amount_total":117,"partner_id":17}}]}]}
```

Replace all sample values/IDs/hashes with source/native facts. `expected` contains
source-stated values or selected native facts, never independently calculated
results. Each source operation is atomic; separate operations can complete while
another rolls back. Include native readbacks for every changed business record,
source totals/identifiers and dependent reconciliation/configuration effects.
Use `$ref` for earlier results (`path` selects returned fields). All source hashes
are checked before the first RPC. The key binds the entire operation and sources;
a changed operation cannot reuse a key. Native receipts retain readbacks and
sources. A blocked receipt is retained and never blindly repeated.

After a lost response, use `eisledger-odoo status --key EXACT_KEY` to read its native
receipt, then inspect current native records. Do not replay accounting or change
keys to bypass uncertainty. No receipt is not proof of failure while the original
request may still be executing. Resolve the private command receipt using the
RPC execution reference and a successful native readback/audit. Only a confirmed
rolled-back/not-called attempt permits a corrected operation under a new key.

For explicitly requested report operations, `eisledger-odoo settle` selects affected VAT scopes from posted
activity and native filing frequency/regime, and financial years from Odoo fiscal
boundaries (including existing exceptional periods). It ensures editable drafts,
recomputes only changed native inputs and delivers immutable native XML, PDF,
snapshot and validation files. Annual statements are included when supported.
A repeated settled ledger reuses drafts/versions/files; it does not make another
immutable version merely because another email arrived. Source/configuration
changes invalidate reuse. Review readiness and external authority are separate:
a generated draft is never an externally filed or professionally reviewed return.

Routine completion uses `decide`; runtime code performs settlement, checks and
delivery after Sol exits. Do not invoke settlement, inspect report content or
rework report scopes as an extra routine pass. For an explicit report operation,
reuse native diagnostics and helper artifact checks. Preserve supported inputs
and exact internal capability/configuration gaps; do not ask the client to fix
technical mappings or replace missing calculations with independent formulas.
Check installed contracts for current draft support rather than assuming a future
period end prevents provisional preparation. Drafts prove neither completeness
nor filing readiness.
