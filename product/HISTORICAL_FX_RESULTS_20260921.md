# Historical FX validation — 21 September 2026

Implementation commit: `aa592fbfa83c87b68ffb04fb1decb82657d3ef82`.
Base: `310eafd18001ee53a4d621ccd4ca2383b8da9a8f`.
Branch/worktree: `worktree/historical-fx` at `/root/.herdr/worktrees/eisledger/worktree-historical-fx`.

[Implementation, usage and limitations](HISTORICAL_FX_SUPPORT.md).

## Isolation and identities

Final dedicated environment: `/srv/eisledger-fx-tests/fx-310eafd-v3`.

- Odoo URL: `http://127.0.0.1:18141`.
- Network: `eisledger-event-tests-38d033fd27`.
- Fresh tenant: `tnt_e773395398f88115bcb3`; database: `acct_tnt_e773395398f88115bcb3`.
- Serving/bootstrap image: `sha256:68f3c992430a226186764b27f0cad07cfe243a65e1825d5346e384dfcc9efc14`.
- Addon fingerprint: `1b87d8a1eed99271020b67b9ba0973dd325affbd02c52487bc8d568a8b494316`.
- Installed modules verified by `doctor`: `currency_rate_update` 17.0.1.0.1, `eisledger_currency_rates` 17.0.1.0.0, `eisledger_bank_reconcile` 17.0.1.2.0, plus the normal accounting/localization stack.

No existing client database was used as a template. The reserved testing worktree, its Odoo/Postgres/warm pool/databases and port 18089 were untouched. No deployment, merge or real email occurred. Two earlier own environments (`fx-310eafd-v1`, port 18139; `fx-310eafd-v2`, port 18140) were stopped after validation, preserving their evidence and data. Only the final FX environment remains running for review.

## Fast regression tests

Executed from the new worktree:

```sh
node --experimental-sqlite --test --test-concurrency=2 packages/tenant-workflows/*.test.mjs packages/workflow-runtime/test/*.test.mjs
uv run pytest tests/test_historical_fx.py tests/test_odoo_test_env.py
uv run python -m compileall -q odoo_addons/eisledger_currency_rates odoo_addons/eisledger_bank_reconcile scripts/historical_fx.py scripts/run_fx_native_edges.py experiments/jev/workflows/fx_native_edges.py
git diff --check
```

**145 JavaScript tests passed; 25 Python tests passed.** Python compilation and whitespace checks passed. The focused FX JavaScript suite contains eight tests. Fast tests use local temporary registries and mocks, with no native Odoo connection. An initial full run had two expected dependency-list assertions fail because `currency_rates.updated` was newly present; those expectations were updated and the complete suite rerun successfully.

Retained logs:

- `runs/native-fx-final/javascript-tests.log`
- `runs/native-fx-final/python-tests.log`

Paths in this report are relative to `/srv/eisledger-fx-tests/fx-310eafd-v3` unless absolute.

## Native event acceptance

Exact command:

```sh
EISLEDGER_PYTHON=/root/.herdr/worktrees/eisledger/worktree-historical-fx/.venv/bin/python \
node --experimental-sqlite experiments/jev/workflows/fx_native_acceptance.mjs \
  /srv/eisledger-fx-tests/fx-310eafd-v3/runs/native-fx-final/tenant.json \
  /srv/eisledger-fx-tests/fx-310eafd-v3/runs/native-fx-final/acceptance \
  experiments/jev/fixtures/fx/ecb-20260921/manifest.json
```

Result: **passed**. The actual production event catalog, runner and handlers executed. Source selections were scripted; prose was mocked and never delivered. Native operations/calculations were real. Positive acquisitions used the committed official frozen ECB download for reproducibility.

| Check | Observed result |
|---|---|
| Fresh USD coverage | Missing before acquisition; no FX invoice created |
| Lost response after committed rate acquisition | Consumer remained parked; later email recovered the same native receipt and emitted one update |
| USD invoice | Posted by Odoo after coverage became available |
| Foreign bank source | USD bank account/journal resolved from source identity |
| Lost bank-line create response | One native line existed, still unreconciled; explicit event retry recovered exact inputs and import identity |
| Foreign statement balances | Odoo verified source opening 0, closing 117 and native closing 117, in the bank journal currency |
| Matching ownership | Invoice handler reconciled the imported bank line; invoice became paid with residual 0 |
| Duplicate bank email | No extra mutation intents or duplicate native movement |
| Lost posting response | Native posted state recovered without a second invoice or repost |
| Sunday 2025-01-05 | Coverage references actual Friday 2025-01-03 publication; no Sunday quote invented |
| RUB on an already published day | Native acquisition returned unavailable, not stale historical coverage |
| Repeated acquisition key | Same receipt; altered requirements under that key rejected |
| Tenant scope | Out-of-scope company request rejected |
| Provenance drift | Removing the rate's provider link invalidated both coverage and receipt read-back; explicit source-backed repair restored the same native rate record |

Evidence: `runs/native-fx-final/acceptance/summary.json`, per-email `result.json`, `rpc.jsonl`, `native-rates.json`, `native-statements.json`, and persisted registry/database. Code hashes are in `runs/native-fx-final/code-manifest.json`.

The test intentionally leaves the second invoice unpaid and separate source-period dating unresolved. A passing acceptance sequence is not a claim that every business case is complete. Injected failed bank/posting attempts remain in the audit trail and were explicitly resolved. These are lost-response tests, not full process/container power-loss tests.

## Native network and source fault injection

Executed **before** full preload:

```sh
uv run python scripts/run_fx_native_edges.py \
  --tenant /srv/eisledger-fx-tests/fx-310eafd-v3/runs/native-fx-final/tenant.json
```

**All four native checks passed**:

1. Network failure returned retryable without a successful receipt.
2. A truncated old source could not cover a later publication day.
3. An interior missing publication was not treated as a non-publication holiday.
4. A provider exception swallowed by OCA `_update` was detected by the new wrapper's native row read-back; no verified receipt survived.

The truncated test source reused literal values from the actual retained ECB source. All fault-injection state was rolled back in the Odoo shell transaction. Evidence: `runs/native-fx-final/native-edge-tests.log`.

## Frozen preload and actual native HTTP acquisition

Executed twice:

```sh
uv run python scripts/historical_fx.py preload \
  --tenant /srv/eisledger-fx-tests/fx-310eafd-v3/runs/native-fx-final/tenant.json \
  --frozen experiments/jev/fixtures/fx/ecb-20260921/manifest.json
```

Both runs verified **1,365 currency/date pairs**: USD, GBP and CHF for 2025-01-01 through 2026-03-31, including the required 2024-12-31 publication. Both returned native acquisition ID **5**. The repeat reused the same receipt. Native source and rate read-back remained verified.

Original XML SHA-256: `ffb02cb93c620acbd42ddca507a9e7c6f8f0e5fdd64a9166dab8ff1fce426c35`.

Report: `runs/native-fx-final/fx-preload-ffb02cb93c620acbd42ddca507a9e7c6f8f0e5fdd64a9166dab8ff1fce426c35.json`.

An additional real native network acquisition was made through the tenant-bound `OdooClient` while holding the tenant's `run.lock`, with **no frozen argument**:

```python
requested = [{'currency': 'USD', 'date_from': '2026-04-01'}]
client.execute_kw('eisledger.currency.rates', 'acquire',
                  [1, requested, 'live-native-ecb-download'])
client.execute_kw('eisledger.currency.rates', 'inspect_coverage', [1, requested])
```

It returned covered, acquisition ID **6**, native rate ID **958**, and the same official source hash. Evidence: `runs/native-fx-final/native-live-download.json`. Thus both the reproducible frozen lane and the actual native authority-download lane were exercised successfully.

## Review boundaries

Supported native validation is a EUR-base tenant, a USD invoice and a same-currency USD bank payment. The committed preload additionally verifies GBP and CHF rates; it does not certify their full accounting workflows. Live-model scenario interpretation, mixed-currency statements, bank-specific FX deal allocations, foreign POS settlement, general revaluation and locked-period overrides remain outside this validation. Existing unproven/conflicting rates require review. No source rate, converted amount or accounting total was calculated outside Odoo.
