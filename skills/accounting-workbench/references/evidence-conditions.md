# Evidence conditions and native setup

Keep a printed claim distinct from an established fact. A placeholder registry or
VAT identifier belongs in source evidence and the client question, not in Odoo's
established company identifier. Do not replace a legal entity or invent an ID.
For a treatment that needs confirmation, record the precise effective scope:

```
condition deduction --state unknown --scope 'Company; input VAT deduction for August 2026 supplier services' --reason 'Deduction entitlement not established by available company records'
condition registry --state printed --scope 'Company registry identity' --reason 'Source prints a placeholder; genuine registry identity requested' --evidence inbox/SOURCE_PATH
exception deduction --owner client --message 'Please provide the records establishing the applicable VAT regime and deduction entitlement for this period.'
```

These are `decide --record` commands; replace the example scope/path/reason with
actual evidence. `supported`, `printed` and `conflicting` require retained file
paths; `unknown` may lack evidence. Paths are hashed, and revalidated on reuse.
Sol establishes meaning and effective scope; a hash only proves retained bytes.
Keep VAT registration, deduction entitlement, counterparty status, and filing
frequency as separate conditions. Unknown filing frequency alone does not block
an otherwise supported invoice. Do not infer deduction entitlement from a VAT
number or a native tax's name/rate. Printed tax conflicts remain explicit.

Use `work --decisions PATH --decisions-sha256 SHA` with the checkpoint returned
by `decide --record`. Add `--depends-on CONDITION` to an affected invoice,
record or match command, repeating only for its actual dependencies. The helper
refuses non-supported dependencies before any RPC; invoice `--draft` is allowed.
Batch independent work separately from known blocked postings. A draft must not
be represented as matching the source gross if tax treatment is unresolved.
Do not attach irrelevant conditions to unrelated cash work or other invoices.
Use the [operation boundaries](../../odoo-accounting/references/completing-work.md#scope-a-blocker-to-an-operation)
when a source supports some actions but not others. Record each actual missing
fact separately, rather than one broad condition covering all work for a period.

Reuse pinned `--previous` source checkpoints for changes and completion. Resolve
a condition only from new supported evidence, preserving the old checkpoint and
precise effective scope. Work retains the chosen checkpoint and conditions next
to its native request. This is an explicit dependency check, not an eligibility
classifier; undeclared dependencies still require Sol's judgment. Ordinary native
APIs remain available with the same evidence responsibilities.

Before an opening-balance entry, use
`inspect --bank-context --accounting-date YYYY-MM-DD --save NEW_FILE`: journal IDs, their actual
liquidity accounts, and native posted balances at the selected cutoff. Use the
source-linked journal's account for both its opening and movements. Other posted
cash balances may belong to other accounts; never automatically transfer them.
A missing balance row is not proof of zero, and truncated journals need inspection.

Account candidates expose `pcn_resolution` from the report's native PCN resolver.
Use `inspect --candidates sale|purchase --account-ids ID ... --accounting-date
YYYY-MM-DD --candidate-section accounts --save NEW_FILE` for the source date.
Blank override fields can still resolve through a valid account code or native
journal default. `missing` means choose an evidence-supported native account or
configure a supported mapping before posting; never invent a PCN code. `unknown`
can mean the effective-year profile is unavailable. PCN resolution is structural
report compatibility, not proof that the source belongs on that account.

Establish relevant partner/treatment inputs before dependent posting and matching.
Store source-supported VAT through native partner setup at that point; native
validation failure leaves the condition unresolved and the affected invoice draft.
Passing format validation alone does not prove tax eligibility. Preserve the
printed identifier in evidence if Odoo rejects it; do not invent a replacement.

Choose the account role before the cash batch: inspect `account_type`, `reconcile`
and PCN resolution together. A valid PCN mapping does not choose asset versus
liability suspense. Use the source-supported role and native reconciliation setting.
Reuse exact successful work-receipt readbacks for unchanged verified fields;
fetch only missing fields. Mutations such as reconciliation or draft resets require
fresh observations of affected state, not rereading every original invoice.
