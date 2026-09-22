# Report preparation and review export

The vault now separates evidence-backed report inputs, native review snapshots,
review PDFs and optional filing packages. The runner remains the only scheduler.

```mermaid
flowchart LR
  scope[vault.scope_requested] --> create[vault.report_requested]
  create --> inputs[vault.report_inputs_requested]
  inputs --> review[vault.report_computed]
  review --> export[vault.report_export]
  export --> published[vault.artifact_published]
  review --> config[vault.filing_inputs_requested]
  config --> package[vault.filing_package_requested]
  package --> export
```

Annual input selection uses exact source spans for average staff, explicit
abbreviated-presentation eligibility, and retained document hashes. Missing staff
is never inferred as zero from absent payroll. Odoo still checks PCN mapping,
comparatives, closing entries, earnings origins, EUR scope and statement controls.
Unsupported mappings and missing evidence remain explicit blockers.

Company filing metadata is selected from retained tenant evidence and read back
after writes. Conflicting existing identities are not overwritten. Missing or
uncertain transport configuration is internal bookkeeping, independent of review
PDF availability. Unknown write outcomes are recovered only by exact owned-record
readback; other mutation recovery guards remain intact.

Native `action_prepare_review` uses the same Odoo calculation/snapshot functions
as filing preparation, but does not build XML or require eCDF transport settings.
Immutable review versions carry `review_only`, no XML, and `filing_ready=false`.
The exporter never manufactures an empty XML artifact. Filing generation retains
its original identifier, schema and evidence checks and creates a separate immutable
version. No handler submits returns or sends mail.

Report scheduling keys now include source evidence hashes as well as ledger state,
so newly supplied report facts can refresh artifacts without a ledger mutation.
A source change during preparation prevents stale publication.

## Validation

Dedicated native environment: `/srv/eisledger-event-tests/report-preparation-20260921`
on loopback port 18090. The former test environment was left intact.

- `review-consulting/onboarding`: actual first-email consulting fixture, live Jev,
  native isolated Odoo, live Codex reply; four VAT review PDFs exported. First pass
  exposed overly broad identifier candidates and cross-field ambiguity handling;
  both were corrected and independently reprobed with the actual extracted text.
- `review-consulting-final/onboarding`: fresh account rerun after those corrections;
  four exported VAT review PDFs, a live persisted reply, one precise average-staff
  client request, and four pending filing-configuration events. No report execution
  errors remained; two original documents still had classification-review findings.
- `review-native-acceptance/report-preparation-acceptance.json`: 12 native checks,
  using explicit synthetic input facts in a separate empty test ledger. VAT PDF
  and three annual PDFs work without eCDF transport configuration; PDF hashes,
  immutable snapshots, staff prerequisite and XML configuration guard verified.
  Adding explicit synthetic filing settings creates a distinct filing version and
  retains the earlier review. No production data, submissions or mail delivery.

Regression evidence: 154 JS tests passed, 208 relevant Python tests passed,
and the final targeted phase/input/recovery suite passed 15/15.

Native acceptance command is in
`experiments/jev/workflows/report_preparation_probe.py`; fixture runs retain Jev
requests, RPC diagnostics, event state, exported PDFs and final reply artifacts.

## Remaining limits

The first-email fixture does not supply annual average staff or establish small-
entity eligibility. It cannot truthfully produce completed annual accounts yet.
Identifier selection remains confidence-gated; a printed value is not certified
registration. Generic unsupported account mappings and closing-entry resolution
still need their domain adapters. Review output describes the current ledger and
is not proof that all expected trading documents have arrived. Neither review
nor local filing-package generation establishes authority acceptance.
