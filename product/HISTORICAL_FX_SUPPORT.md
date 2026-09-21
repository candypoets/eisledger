# Historical FX support

Branch `worktree/historical-fx`, forked from `310eafd18001ee53a4d621ccd4ca2383b8da9a8f`. The reserved `worktree-events` checkout and its port 18089 resources were not changed. No deployment, merge, external filing/payment or real email delivery is part of this work.

The implementation adds source-backed historical rates, on-demand event acquisition and single-currency foreign bank-account import. It does not implement arbitrary FX transactions or foreign POS settlement.

## Execution and evidence

`eisledger_currency_rates` is installed through the dependency of `eisledger_bank_reconcile` (17.0.1.2.0). It exposes three tenant-scoped native RPC methods on `eisledger.currency.rates`:

- `inspect_coverage(company_id, requested)`: verify each requested date against the expected ECB publication, source hash, provider, active currency and actual effective native rate.
- `acquire(company_id, requested, request_key, frozen=None)`: obtain the full official historical XML, retain an immutable binary snapshot, configure/reuse the company ECB provider, invoke OCA `_update` / `_process_rate`, verify read-back and record an immutable receipt in the same Odoo transaction. New managed providers are inactive for cron; acquisitions run through the JS scheduler. Existing provider configuration is preserved, with acquired currencies added.
- `acquisition_status(company_id, requested, request_key)`: recover a committed write by its unique company/request key, rechecking current native coverage. A changed request under the same key is rejected. Drift is not silently repaired by replaying a completed receipt.

The provider extension supplies frozen **source literals** to the installed OCA processing path. Odoo owns rate processing, exchange calculations, rounding, journal balances, tax and accounting totals. JS does no FX arithmetic. Conflicting existing historical rates are not overwritten. A missing `res.currency.rate` or an arbitrary older record is not coverage, even if native fallback conversion would return a value.

The source is [ECB historical XML](https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.xml). ECB rates are published on working days excluding TARGET closing days ([ECB publication description](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html), [TARGET calendar](https://www.ecb.europa.eu/press/pr/date/2000/html/pr001214_4.en.html)). The adapter selects the preceding publication date for weekends and TARGET holidays and requires that exact date/currency in the frozen source. It never manufactures weekend rates. A quote absent from an already published day, including suspended currencies, does not inherit an indefinitely old quote. A required publication later than the download's latest day is retryable. The calendar is a publication-selection policy, not an accounting calculation.

The frozen source is an ECB reference-rate source, not evidence of the bank's executed FX deal price. Transactions requiring a bank-specific conversion or separate fee/allocation remain outside the implemented bank adapter.

```mermaid
flowchart LR
  I["invoice / credit note / POS sale<br/>before recording and posting"] --> C["Native inspect_coverage"]
  B["bank_statement.mapped<br/>before import"] --> C
  C -->|"covered"| W["Odoo accounting operation"]
  C -->|"missing: durable enqueue + park"| R["currency_rates.requested<br/>currencyRatesRequested"]
  R --> A["Native acquire or receipt recovery<br/>frozen source + OCA import + coverage proof"]
  A -->|"verified: atomic enqueue + finalize"| U["currency_rates.updated<br/>terminal broad notification"]
  U -.->|"wake existing consumer"| C
  A -->|"network or publication pending"| P["Park request; no signal or spin"]
  E["Later email.received or<br/>currency_rates.retry_requested"] -.-> P
  P -.->|"retry same immutable request"| R
```

Consumers declare `currency_rates.updated` at event creation, through shared evidence, bank and POS dependency lists. No parked envelope or dependency list is rewritten. Missing consumers share a deterministic company/requirements request ID. The acquisition handler serializes native acquisition per company, uses no nested scheduler, and emits its verified successor atomically with finalization. Re-parking does not publish a signal. Three unsuccessful acquisition attempts across later wakes exhaust the automatic retry budget and become an internal failure; explicit reviewed replay remains available. Retry requests are terminal notification events; they do not themselves acquire rates. Neither network gaps nor unsupported rates become missing-client-invoice requests.

A lost rate RPC response is recovered from the native receipt. The next `currency_rates.updated` has current-run provenance, the older request ID and the actual native acquisition/source reference. Native keyed bank-line `create` recovery verifies company, import key and every supplied native input before continuing. Existing posting recovery is preserved.

## Foreign bank scope

A statement must establish exactly one account currency and the account holder/identity. Mapping resolves or creates the bank account and journal in that currency. Import verifies current journal/company/currency and rate coverage, retains the literal signed amount in journal currency, and lets Odoo create the corresponding company-currency move. Source opening/closing balances are also retained in journal currency and verified by Odoo.

Bank import uses `importOnly` and defers OCA rules. It emits `payments.updated` but never reconciles. Invoice/credit-note matching remains in `invoiceReconciliation`; POS keeps its own settlement handlers. Vault unmatched findings now carry the native currency and any separate foreign-amount fields, so a foreign amount is not reported without currency context.

Invoice/credit-note/POS sale recording checks currency/date coverage before mutation. The source invoice date is supplied as the initial ledger date. Posting checks the current native date again. A native posting guard verifies coverage after Odoo's own date adjustments and rolls back the transaction if coverage is absent, rather than accepting a fallback rate.

## Reproducible preload

Committed fixture: [frozen manifest](../experiments/jev/fixtures/fx/ecb-20260921/manifest.json), with compressed original download bytes alongside it.

- SHA-256 of the original XML: `ffb02cb93c620acbd42ddca507a9e7c6f8f0e5fdd64a9166dab8ff1fce426c35`.
- Retrieved 2026-09-21 14:03:16 UTC; 8,181,772 uncompressed bytes.
- USD, GBP and CHF, requested 2025-01-01 through 2026-03-31 inclusive.
- Earliest required publication: 2024-12-31, preceding the first requested day.
- Source retained whole; only the required native currency/range is imported. No scenario evaluator expectations are supplied to accounting handlers.

Run from this worktree. Select a new dedicated root and unused port for another concurrent checkout; never reuse the reserved port 18089 or another tenant's database as a template.

```sh
uv sync --extra dev
npm --prefix packages/tenant-workflows ci --ignore-scripts --no-audit --no-fund
uv run python scripts/odoo_test_env.py --root /srv/eisledger-fx-tests/your-new-root up --port 18142 --pool 1
uv run python scripts/odoo_test_env.py --root /srv/eisledger-fx-tests/your-new-root acquire fx-preload --company 'Example SARL'
uv run python scripts/historical_fx.py preload \
  --tenant /srv/eisledger-fx-tests/your-new-root/runs/fx-preload/tenant.json \
  --frozen experiments/jev/fixtures/fx/ecb-20260921/manifest.json
```

The preload command verifies controller ownership, acquired tenant/database/credential binding and URL. It is a test control-plane tool; it is not a production provisioning switch. Preload holds the same exclusive run lock as the scenario controller; run it before a scenario job. A later preload does not itself notify an existing event registry; use the normal acquisition retry/event path to wake outstanding work. Source snapshots and native receipts survive independently of the test command's output report.

For a new authority snapshot, use a **new** output directory:

```sh
uv run python scripts/historical_fx.py freeze --out /path/to/new-fx-snapshot \
  --currencies USD GBP CHF --from 2025-01-01 --to 2026-03-31
```

The source URL is fixed by code; no client-supplied URL is fetched. Frozen input is for explicitly supplied control-plane fixtures. Production `currencyRatesRequested` does not pass frozen input and obtains rates through the native authority adapter.

## Verification and limits

Fast suites:

```sh
uv run pytest tests/test_historical_fx.py tests/test_odoo_test_env.py
node --experimental-sqlite --test --test-concurrency=2 packages/tenant-workflows/*.test.mjs packages/workflow-runtime/test/*.test.mjs
```

The focused FX tests cover concurrent request deduplication, immutable subscriptions, broad retry/wake behavior without spin, native-receipt recovery after response loss, bounded network retry, unsupported source coverage, drift, foreign amount preservation, wrong-currency journals and no reconciliation by bank import. Python tests cover source/hash validation, nonpositive/nonfinite/duplicate rates, XML entities and weekend/holiday publication dates. All fast tests use temporary local registries and mocks; they do not connect to Odoo.

Native acceptance uses `experiments/jev/workflows/fx_native_acceptance.mjs` with an explicitly acquired dedicated tenant manifest, new output directory and frozen manifest. It runs real production kind handlers and Odoo, with scripted semantic choices and mocked final prose. It injects lost responses after committed rate acquisition, bank import and posting. It checks foreign statement balances, consumer-owned reconciliation, duplicate delivery, unsupported RUB coverage and Sunday/Friday applicability. No mail is sent. These are response-loss recovery tests, not full host/container crash tests.

Remaining limitations:

- EUR company base and ECB-supported publications only. The foreign-bank implementation supports a single journal currency. Mixed-currency statements, cross-currency bank deal allocations, executed-bank-rate evidence and foreign POS settlement/exception calculations remain explicit gaps.
- Native acceptance covers a USD sale and same-currency USD bank payment. It does not prove every foreign tax treatment, refund, fee, FX deal or end-to-end live-model scenario.
- Existing unproven/manual rates are not automatically accepted as source-backed coverage. Conflicting native values require review. Rate drift on an already finalized request fails explicitly; it does not rewrite immutable event history or silently revalue posted moves.
- A posting date changed by a locked period without coverage is rolled back for review. There is no automatic period-lock override or revaluation workflow.
- Existing events created before this branch retain their original dependencies. A consumer lacking the new subscription fails explicitly; no mutable subscription migration is performed.
- Existing uncertain bank-account/journal/source-statement setup writes still use the prior conservative recovery policy. The new exact-input recovery specifically covers source-keyed bank movement creation; it is not a blanket retry of unknown mutations.
- New native module installation/upgrade is required for integration. No deployment was performed here.

Native source/network edge checks run through the host-only
`scripts/run_fx_native_edges.py --tenant /absolute/path/to/tenant.json` after
acceptance and before full preload. They inject a network outage, a truncated
source using original rate literals, an interior publication hole and an OCA
provider exception. The Odoo shell transaction rolls back all injected state.
See [the recorded native results](HISTORICAL_FX_RESULTS_20260921.md) for tested
image/source identities, commands, counts and retained evidence paths.
