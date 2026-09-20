# Vendored OCA currency-rate module

`currency_rate_update/` is copied without local modifications from
[OCA/currency](https://github.com/OCA/currency), branch `17.0`, commit:

```text
87c1e5410aaf39945e772d27db2a5cf0f103d3cc
```

Retrieved 2026-09-18. Module version: `17.0.1.0.1`. License: `AGPL-3`;
the upstream repository license is retained in `OCA_CURRENCY_LICENSE`.
`OCA_CURRENCY_SOURCE_SHA256.json` records every vendored module file's hash.
Builds use this pinned source, not a network download or moving branch.

## Integration

The bootstrap image already copies `odoo_addons/`. The bootstrap entrypoint
installs this module for newly provisioned tenants and installs/upgrades it on
controlled `ensure` runs. Dependencies are `base`, `mail` and `account`; no new
Python package is required beyond the standard Odoo image dependencies.
Serving Odoo must have the same addon source available through its configured
addons path before any database is upgraded. This source change is not a rollout
or an installation into an existing running database.

## Configuration and scope

The addon provides the ECB provider, scheduled updates and a date-range backfill
wizard (`res.currency.rate.update.wizard`). Rates are native `res.currency.rate`
records, with provider links and change tracking. Configure a company-scoped
`res.currency.rate.provider` with service `ECB` and the desired currencies.
The wizard's `action_update` invokes historical retrieval for its date range.

Upstream creates a scheduled action and defaults the company automatic-update
flag to true, but supplies no provider records. Installation alone therefore
does not fetch rates. Configure providers deliberately; do not enable an ECB
provider in synthetic fixtures that stipulate fictional rates.

This module supplies retrieval, not the accounting workflow's prerequisite
checks. Rate applicability, quote direction, source provenance, missing-date
policy, provider failures and conflicts with existing rates still need handling
in the international branch. Bank conversion evidence remains distinct from
reference rates; Odoo owns conversion, rounding and reconciliation.
