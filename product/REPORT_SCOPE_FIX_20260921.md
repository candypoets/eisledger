# Evidence-backed vault report scopes

The old resolver could only select an existing Odoo draft. Empty accounts offered
Jev only missing/ambiguous answers even when company evidence supplied exact dates.

The resolver now offers creation, selects evidenced periods and comparative periods,
and selects VAT frequency/accounting regime without defaulting missing values.
Calendar VAT scheduling creates one scope event per month/quarter. Native create,
compute and rendering remain separate existing event handlers. Odoo owns amounts.
Financial-report and year-end email routing now share the annual-account request.
Evidence considered and model selections are retained in immutable scope events.

Validation: 147 JS regression tests passed; final targeted scope/phase suite 12/12.
Live first-email consulting and retail fixtures used actual extracted documents,
live Jev, isolated Odoo and live Codex correspondence, with no delivery.
Evidence directories under `/srv/eisledger-event-tests/559550df8e/runs/`:
- `seven-gated-retry-20260921-consulting/scope-fix-onboarding`
- `seven-gated-retry-20260921-retail/scope-fix-onboarding`
Both produced replies with zero client requests. Each created four quarterly 2025
VAT drafts and called native computation successfully. Annual scope included 2024
comparatives. Consulting exposed duplicate annual/financial routing (two drafts);
that was fixed before retail, whose native readback shows exactly one annual draft.
`native-report-readback.json`, `rpc.jsonl`, Jev packets and final reply artifacts
retain the evidence. No historical test records were deleted.

Remaining native blockers: annual computation requires confirmed evidenced average
staff; VAT XML requires company eCDF interface configuration. VAT PDF generation
also depends on XML validation in the current Odoo addon. No report export completed;
no identifiers or workforce values were invented to bypass those checks.

Current candidate support covers evidenced calendar years and explicit ISO date
ranges up to 367 days. Nonstandard natural-language fiscal ranges need a broader
source-date adapter; monthly/quarterly VAT must align with native calendar periods.
Annual-only VAT regimes are not implemented by this periodic declaration path.

The later preparation/export gap is addressed in [REPORT_PREPARATION_20260921.md](REPORT_PREPARATION_20260921.md); the native blockers above describe the earlier scope-only checkpoint.
