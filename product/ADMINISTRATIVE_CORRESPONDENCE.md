# Incoming administrative correspondence

The classifier recognizes a broad `correspondence` document kind. Specific
transaction documents and tax cards retain their specific kinds. The classifier
checks document nature/completeness; the interpretation handler owns the tenant
relationship check. An undated letter does not need a fiscal-period blocker just
to be understood.

```text
document.received -> document.classified -> document.archived
  -> administrative_correspondence.received
     -> administrative_correspondence.interpreted (terminal)
     -> administrative_correspondence.action_required (zero or more)
```

The interpretation event contains source/extraction hashes, source path and
verbatim passages with byte offsets; sender (AED, ACD, CCSS, other authority,
private or unresolved); purpose; a labelled interpretation; reference/deadline
passages; explicit client requests; uncertainties and follow-up event IDs.
Jev chooses classifications for source passages, not invented quotations.
Relative deadlines are retained literally; no legal deadline calculation occurs.

Interpretation and action-event publication finalize atomically through the
bucket API. An interpretation does not establish action completion. Explicit
client requests park separately and appear in `clientRequests`. Accounting
requests currently fail visibly with `letter_accounting_action_requires_mapping`;
unclear actions remain internal review. They are not manufactured missing-client
requests. No letter triggers filing, payment, external delivery or ledger writes.

The final correspondence handler reads `administrativeCorrespondence` alongside
ordinary events and outstanding client requests. Its drafting instructions require
it to explain the letter without claiming requested work was completed. Older
immutable events remain in the account history. Automatic matching of later client
responses to these obligations is not implemented; broad new evidence alone does
not resolve them. Repeated letters are not yet semantically merged into obligations.

Current interpretation limit: 80 nonempty text lines and 24,000 UTF-8 bytes.
Oversized letters fail with an explicit internal context-limit finding. This
interpreter does not yet share the classifier's long-document chunking support.
Only extracted text is interpreted; legal correctness, authenticity and visual
PDF verification are not established by these tests.

## Validation

```sh
node --experimental-sqlite --test packages/tenant-workflows/administrative_correspondence.test.mjs
```

Six tests exercise actual production intake, archive, interpretation, durable
buckets and final reply persistence in temporary workspaces, using scripted Jev
answers and draft prose. They cover AED/ACD/CCSS, exact quotation offsets and
stated deadlines, pending client action, unsupported accounting action, provider
failure/retry and unrelated evidence. No Odoo is needed.

September 21: broader JS regression passed 147/147; Python tenant-workflow tests
passed 6/6. Three synthetic French authority letters also traversed actual
classification and interpretation with live Jev and real temporary registries.
The first live run exposed underspecified passage questions and recipient matching;
no interpretation was published. After clarifying those questions, all three
interpretation retries correctly identified the authority, request and deadline,
published terminal findings and parked the explicit client action. Evidence:
`/tmp/letter-live-1bGMdm/retry-VYSuYs/results.json`. No live final prose, Odoo or
real authority/client documents were involved in this smoke test.
