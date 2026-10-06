# Execute dependent Odoo operations

Use workbench `work` text commands for supported ordinary records and matches.
This reference covers custom signatures and failure recovery. The generic `call`
command remains available for every supported tenant operation.
Use `batch` for a custom dependent sequence: one authenticated client, actual returned
IDs, each result visible, and no later call after a failure. This changes execution
mechanics, not accounting authority or Odoo's transaction semantics.

## Establish the contract once

Discover the model's actual names with `fields MODEL` or `fields MODEL --match TEXT`;
inspect selected fields for types, relations and accepted selection values. An
empty search or a listed missing field is a discovery result, not permission to
try that name in a mutation. Retrieve method arguments from the installed knowledge
topic or matching deployed source. Field discovery does not discover methods.
An invalid-field error includes a bounded live-schema sample when available;
these are names to inspect, not interchangeable replacements.

`--match` is a literal substring, not regex: `fields hr.payslip --match hours
--match digest` matches either term. Command `--help` contains runnable syntax
examples and output shapes. For selected-field record reads, prefer:

```sh
eisledger-odoo records account.account --fields code name account_type --domain-json '[["code","=like","62%"]]' --limit 40
```

The response gives `records`, page `count`, `has_more` and `next_after`. Continue
with the same domain and `--after NEXT_AFTER` until complete; a page is not a total
count or a transaction snapshot. `--domain-file` accepts a JSON domain array.
Raw `call`/`search-read` remain available with unchanged Odoo arguments.
For a returned ID, use `eisledger-odoo call res.partner read --args-json
'[[17],["name"]]'`; `read` is an Odoo method, not a CLI subcommand. CLI output
options such as `--full` and `--pretty` stay outside `--kwargs-json`.

Retain the relevant names, signatures and record IDs in the existing private working
evidence for subsequent operations/passes. Do not repeatedly dump whole models or
replace a failed name with another guess. Related models can have different contracts.

## JSON plan, not shell quoting

For a complex single call, put the arguments array in a JSON file and use
`eisledger-odoo call MODEL METHOD --args-file internal/args.json` (and
`--kwargs-file` for an optional keyword-arguments object). This avoids shell quoting;
Odoo method signatures are unchanged. File input is validated before connection.

Write the plan as a JSON file in the workspace. This two-step example demonstrates
syntax; replace the example facts and search for an existing party before creation:

```json
{
  "steps": [
    {"id": "party", "model": "res.partner", "method": "create",
     "args": [{"name": "Example customer"}]},
    {"id": "verify", "model": "res.partner", "method": "read",
     "args": [[{"$ref": "party"}], ["name"]]}
  ]
}
```

```sh
eisledger-odoo batch internal/party-plan.json --receipt internal/party-execution-01.jsonl
```

Each step has a unique `id`, `model`, `method`, an `args` array and optional `kwargs`
object. Omitted args/kwargs default to empty. `{"$ref":"party"}` inserts the exact
earlier result. A `path` selects returned list indexes/dictionary keys, for example
`{"$ref":"lookup","path":[0,"id"]}`. First establish that a lookup is unambiguous;
selecting its first result does not establish uniqueness. Forward references and
expressions are not supported. For a write, the shape is still `[IDs, VALUES]`.

The command validates the plan before RPCs, writes a private receipt, emits JSONL
results as they finish and exits nonzero at the first failure. Use the receipt's
actual returned IDs—never predict IDs from earlier calls or a consumed sequence.
No method allowlist is imposed; custom method validity remains Odoo's decision.

## Apply evidence atomically

Before recording a projection for a consumer, run `eisledger-odoo evidence-contract
MODEL`. It reports installed accepted document types, authority/domain, fact-to-field
bindings and provenance requirements. An unavailable contract is unknown, not approval;
inspect that consumer's installed knowledge/source. Use only classifications supported
by the source. Standalone recording remains available, but freezes the projection
without proving it can be applied to the intended consumer.

For a draft evidence projection needed by a destination record, write the
destination values as one JSON object. Then choose an explicit operation:

```sh
eisledger-odoo evidence-apply --evidence 7 8 --model res.company --write 1 --values-file internal/company-values.json --receipt internal/company-apply-01.jsonl
eisledger-odoo evidence-apply --evidence 9 --model eisledger.lu.tax.card --create --values-file internal/card-values.json --receipt internal/card-apply-01.jsonl
```

Use actual returned IDs, not these example numbers. Include the source links and
facts required by that consumer in the values object; the command never invents
bindings or classifications. `$source` references work in the file; `$ref` belongs
to multi-step batches, not a standalone values file.

This sends one `record_and_apply` RPC: Odoo records the evidence and creates/writes
the destination in the same transaction. Consumer rejection rolls back newly
recorded drafts; previously recorded evidence stays immutable. Correct the rejected
draft and values, not the validation rules. The private one-use receipt records the
outcome; no automatic retry or fallback to separate record/write calls occurs.
A lost response can follow a commit: inspect Odoo before any retry, especially
`--create`. A new receipt filename does not make repeating a create safe.

## Copy identifiers from sources

Use `eisledger-odoo source-text` to list this job's checksum-verified PDF/image
extractions, then `eisledger-odoo source-text TEXT_ID --first 1 --count 20` to read
numbered lines and exact token references. Compare the label and image to select
the right fact. Put the returned `{"$source":"s1-embedded:L10:T4"}` token reference
in place of a string in call/batch JSON or the evidence values file. Copy the returned handle rather
than counting character offsets. The CLI copies that token
verbatim before RPC; it does not reconstruct, normalize or infer the identifier.
Use the same reference for an evidence fact and its destination company/employee
field. Nested ingest payloads and ordinary batch `$ref` dependencies are supported.
For an identifier spanning multiple tokens, the explicit
`{"$source":{"text":"…","line":1,"start":0,"end":6}}` form remains available:
offsets are zero-based, end-exclusive; lines are one-based. Preserve leading zeros,
case and punctuation. Do not select a shorter span to satisfy a field constraint.

Source selection is still your responsibility. Text/OCR agreement does not prove
issuer authenticity, field meaning or applicability. If extraction disagrees with
the image, preserve the discrepancy and inspect it; do not manufacture a source.
The wrapper independently checks current-source authority identifier facts and
linked payroll company identifiers in Odoo. Other identifiers still need your
source-to-ledger read-back. Correct a transcription mistake through the supported
evidence correction workflow and dependent records, not by asking the client for
an identifier already present. Never edit the preserved original to match a typo.

## Failure is not rollback

Choose recovery from the actual operation and receipt, not shell exit status alone:

| Outcome | Recovery |
| --- | --- |
| Local validation rejected; zero RPC proven | Correct the input once using the returned contract/recovery command. No native-state investigation is needed. |
| Known read-only lookup failed | Correct the lookup or retain its capability gap. Disposition any failed receipt; no mutation rollback or unrelated ledger re-read is needed. |
| Mutation failed or response uncertain | Inspect exact receipt/status and affected native records before retry. Earlier operations may have committed. |
| Verified mutation with readbacks | Reuse checked fields and assess remaining returned values. Inspect only missing fields or state changed by later work. |

Every ordinary RPC has its own Odoo transaction. Earlier successes may already be committed.
The receipt records a step as running **before** invoking it and persists its result
before starting the next step. A failed/lost/interrupted mutation is uncertain until read-back unless the native
receipt explicitly proves rollback. There are no automatic retries or resume.
An existing receipt, including a symlink, is refused before connecting.

After a failure, read the completed results and inspect the uncertain operation by
returned IDs or stable source identifiers. Resolve its actual state and cause.
Only then build a new plan for the remaining/corrective work with a new receipt;
changing the receipt filename does not make replaying the old plan safe. Receipt
reuse prevention is not business-level deduplication. A successful RPC (including
a returned `false`) is not proof that the intended accounting outcome occurred.

During a job, ordinary CLI commands also persist private per-call outcomes; a later
successful shell command cannot erase an earlier failure. `eisledger-odoo receipts`
lists them without RPCs. For each failure, record its cause, actual Odoo state and
disposition in a focused private audit file, then register it:

```sh
eisledger-odoo receipt-review FAILED_ID --outcome corrected --audit internal/call-review.md --verified-by READBACK_RECEIPT_ID
```

Use actual receipt IDs. `corrected` requires a successful verification-call receipt;
`unresolved` and `not-applicable` require the audit but no claimed successful correction.
Explain why a probe was irrelevant or carry the exact unresolved blocker into the
final result. Keep the referenced audit file unchanged or renew its review. These are
your attributed findings, not independent accounting certification. The wrapper feeds
unreviewed failures into step 3 and its bounded corrections; it never retries the RPC.
Direct RPC scripts outside this CLI are not covered. Check their return codes explicitly.

## Keep bulk work bounded and meaningful

Use one supported `search_read` for the needed group of records with selected fields,
then reuse that result. Prefer Odoo-supported multi-create or recordset operations
over one subprocess/authentication per record, after verifying the signature on
one intended operation. A batch is still multiple RPCs, not a bulk transaction.
Keep independent reconciliation matches separate; changing all records to the same
state or netting unrelated balances is not a batching optimization.
