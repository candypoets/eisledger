# Tenant workflow engine

Shipped implementation of mail routing, persistent document intake, archive
publication, supported Odoo accounting execution and correspondence snapshots. Python invokes `run.mjs` with a trusted
job configuration. The SDK adapter is pinned to `@typesafe-ai/sdk@0.6.0` and
`jev-1.13.0`; provider credentials are read outside tenant evidence.

See [the migration report](../../product/TENANT_WORKFLOW_MIGRATION.md) for the
actual call chain, configuration, live evidence and remaining treatment/recovery gaps.

```sh
npm ci --prefix packages/tenant-workflows --ignore-scripts --no-audit --no-fund
node --experimental-sqlite --test packages/tenant-workflows/*.test.mjs
```

`document_manifest.mjs` retains the standalone manifest API. Files under
`experiments/jev/workflows/document_{intake,archive,manifest}.mjs` are compatibility
imports; the runtime has no dependency on experiment fixtures or outputs.

`accounting/` owns the same invoice, POS, bank and payroll implementations used by
the lab. `accounting_cases.mjs` binds them to tenant cases, source evidence and
audited RPC. `accounting_rpc.mjs` requires the tenant-bound connection configuration;
`run.mjs` also verifies the Odoo database incarnation before execution. Jev retries
repeat only decision requests, never Odoo mutations, and retain every reservation.
Trusted job configuration can override `jevLimits.maxCalls` and `maxSpend`; defaults
are 64 calls and $0.10 reserved estimated spend per job.
