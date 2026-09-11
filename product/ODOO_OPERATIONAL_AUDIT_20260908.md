# Odoo operational audit — 2026-09-08

## Recheck at 2026-09-08 12:53 UTC

Read-only serving-file inspection and database catalog census: image/server
remain unchanged from the audit below. TVA serving manifest and all inspected
database versions remain `17.0.3.0.0`; serving `action_compute` still has no
`action_reset()` call. The tested `17.0.3.0.1` fix is therefore not rolled out.
Annual accounts serving code still explicitly declares `review_only`.

There are now **23 tenant databases** (one more than the earlier census): annual
accounts is installed in 19 and still missing in the same four listed below.
The separate `exampleco` database also has it installed. Across all 24 inspected
databases, installed versions of the other four audited modules are unchanged:
eCDF base `17.0.1.0.0`, TVA `17.0.3.0.0`, authority evidence `17.0.1.0.0`,
payroll `17.0.4.2.0`. Installed annual accounts remains `17.0.1.0.0`.

Serving source-tree SHA-256 fingerprints, excluding bytecode/cache files (sorted
relative paths, NUL, file bytes, NUL); these establish a baseline for subsequent
rollout comparison, not proof that an already-running registry loaded each byte:

| Module | Serving source SHA-256 |
| --- | --- |
| l10n_lu_ecdf_base | 6310d809d10b8668743a3e3d3ec224abd9d679277ba8798874ff0613707d2085 |
| l10n_lu_ecdf | 0b9a87faab1fe0a436ca3b69908819b85708eb21707391ba4703a141a4dbdcef |
| l10n_lu_ecdf_annual_accounts | bc5c3b44dccdb59a6fc24ed72612157bdc78149b25ee12cf38d44466603cb7a7 |
| eisledger_authority_evidence | b85e306102faeb44fa97ecb3c70689ebdf6b62550aff982907ff377b1abc8c33 |
| eisledger_lu_payroll | 16a0b9227cd34cee2c79fc0231c37826581738aa67bf908177b226938ca7b612 |

No addon edits, isolated test runs, installs, upgrades, restarts or deployments
performed during this recheck. Platform retains bootstrap/test-assertion,
orchestration/projection and coordinated rollout ownership; generator addon
implementation remains with the Odoo agent. Earlier 81-test runs validate only
their frozen snapshots, not subsequent generator work.

Platform owns bootstrap lifecycle changes and the coordinated Odoo rollout. This
report records read-only production inspection and isolated fixture validation;
it does not authorize or claim a production rollout.

## Sanitized runtime evidence

- Running container: `odoo-app`; configured image `odoo:17.0`.
- Actual image ID: `sha256:dee58cfee7b0e452a99a8c2751092a7c023dde9ff1e3cfbb5e4ca0949bdae583`.
- `odoo --version`: `Odoo Server 17.0-20260504`.
- Configuration: `addons_path = /mnt/extra-addons`; standard distribution addons
  also reside at `/usr/lib/python3/dist-packages/odoo/addons`.
- Serving mounts: `/root/odoo-docker/config` → `/etc/odoo`,
  `/root/odoo-docker/odoo-addons` → `/mnt/extra-addons`,
  `/root/odoo-docker/odoo-data` → `/var/lib/odoo` (all read-write).
- `/var/lib/odoo/addons/17.0` contained no additional addons.
- Standard `l10n_lu` exists; `account_reports` was absent from inspected addon
  directories and inspected database module catalogs.

Database `ir_module_module.latest_version` evidence (not a code checksum), checked
in `exampleco` and tenant `tnt_7981433caca954a7bb8d`:

| Module | Installed version |
| --- | --- |
| base | 17.0.1.3 |
| account | 17.0.1.2 |
| l10n_lu | 17.0.2.2 |
| l10n_lu_ecdf_base | 17.0.1.0.0 |
| l10n_lu_ecdf | 17.0.3.0.0 |
| eisledger_authority_evidence | 17.0.1.0.0 |
| eisledger_lu_payroll | 17.0.4.2.0 |
| payroll | 17.0.1.2.1 |
| payroll_account | 17.0.1.0.2 |

Annual accounts is installed at `17.0.1.0.0` in `exampleco`, but uninstalled in
`tnt_7981433caca954a7bb8d`. Across all 22 `acct_tnt_*` databases, annual accounts
was installed in 18 and uninstalled in four: `tnt_c98334e442a697aff28c`,
`tnt_b0b3b67c97d70b3ec74d`, `tnt_290290a4bb77ec7790f5`,
`tnt_7981433caca954a7bb8d`. All 22 reported account, l10n_lu, eCDF base/TVA and
Eisledger payroll installed. No credentials or client accounting records are
included in this report.

## Isolated ORM validation

### Current-tenant configuration snapshot (read-only)

Inspected `acct_tnt_7981433caca954a7bb8d` using a PostgreSQL `BEGIN READ ONLY`
transaction followed by `ROLLBACK`. Only aggregate counts were returned; no
identifier values, account codes, balances, journal names or client records were
exported. Scope: this tenant only, not a configuration census of all tenants.

| Prerequisite | Count / result |
| --- | --- |
| Companies | 1 |
| Company country LU | 1 / 1 |
| Company currency EUR | 1 / 1 |
| Chart template present / LU chart selected | 1 / 1 for each |
| Companies with account records | 1 / 1 |
| Account records / nondeprecated accounts | 753 / 753 |
| Payroll journal bound / valid | 0 / 0 |
| Salary expense account bound / valid | 0 / 0 |
| Employer contribution expense account bound / valid | 0 / 0 |
| Net salary payable account bound / valid | 0 / 0 |
| Wage withholding payable account bound / valid | 0 / 0 |
| Social-security payable account bound / valid | 0 / 0 |
| Benefit-in-kind clearing account bound / valid | 0 / 0 |
| eCDF matricule present / syntax-valid | 0 / 0 |
| eCDF file prefix present / syntax-valid | 0 / 0 |
| eCDF interface present / syntax-valid | 0 / 0 |

Binding validity checks require the referenced account to belong to the company,
be nondeprecated and have a type allowed by the addon constraint. Journal validity
requires same-company, active and miscellaneous/general type. eCDF syntax checks
mirror the addon constraints; even valid syntax would not establish verification
or authority assignment. Absent fields are absent, not malformed populated values.

Conclusion: installed localization and an available LU chart do **not** establish
configured payroll posting or eCDF export readiness. All six explicit payroll
account bindings, its journal and the three eCDF settings are missing here.
This does not block unrelated bookkeeping or preparation supported by other
evidence. No configuration was filled in, and the tenant's intended fictional
simulation context was not changed or represented as verified real-world data.

- Network: `eisledger-payroll-test-20260904-a`.
- PostgreSQL: `eisledger-payroll-pg-20260904-a`, image `postgres:15-alpine`.
- Same actual Odoo image ID as production.
- Audit directory: `/tmp/eisledger-orm-audit-ubpTShiH`.
- Read-only addon snapshots: `current/odoo_addons` and `baseline/odoo_addons`.
- Baseline commit: `f08060069b90f84417503c2aaf35e16832a7f873`.
- Fresh database: `eisledger_audit_20260908_ubptshih_fresh`.
- Upgrade database: `eisledger_audit_20260908_ubptshih_upgrade`, initialized from
  that committed baseline, never copied from a client database.
- Runner: `python3 /tmp/eisledger-orm-audit-ubpTShiH/run.py fresh`, then
  `baseline` and `upgrade` on the separate upgrade database. These stage names
  identify existing audit containers; do not blindly rerun with the same names.
- Test tags: `/l10n_lu_ecdf_base,/l10n_lu_ecdf,/l10n_lu_ecdf_annual_accounts,/eisledger_authority_evidence,/eisledger_lu_payroll`.
- Flags: `--without-demo=all --stop-after-init --no-http --test-enable`;
  baseline install omits tests. Fresh/baseline use `--init`; upgrade uses
  `--update`. No SMTP or authority credentials supplied.
- Logs: `fresh.log`, `baseline.log`, `upgrade.log`. Final results follow below.

Final results: baseline installation exited 0; fresh installation and upgrade
each exited 0 with **81 tests, zero failures and zero errors**. Both logs explicitly
show `TestTvaForm.test_recompute_invalidates_artifacts_and_preserves_manual_values`.
Both resulting databases report TVA `17.0.3.0.1` installed, eCDF base and annual
accounts `17.0.1.0.0`, authority evidence `17.0.1.0.0`, payroll `17.0.4.2.0`.
Logs include a nonfatal addon-description reStructuredText indentation diagnostic;
the Odoo test runner reports no test errors. This is ORM regression coverage, not
authority-platform acceptance or proof of actual production PDF rendering. The
bootstrap shell's exact upgrade list has local contract coverage; these ORM runs
exercise Odoo directly, not the entire orchestrator bootstrap lifecycle.

## Lifecycle correction and planned rollout ownership

Platform changed `docker/odoo-bootstrap/entrypoint.sh` so `ensure` explicitly
updates eCDF base, TVA and annual accounts in addition to existing managed
modules. `--init` alone does not upgrade installed modules. Matching exact-list
test and README updated; eight addon-contract tests and shell syntax passed.

`scripts/deploy.sh` currently builds app/agent/Vault, not the bootstrap image;
it neither synchronizes serving addons nor reloads Odoo registries. App prod/test
parity therefore cannot establish addon deployment. No deploy-script expansion
has been made in this audit.

Platform will own a separately coordinated, explicitly authorized rollout:

1. Freeze the tested addon artifact with source hashes and pinned Odoo image.
2. Back up database and filestore state and preserve company/simulation settings;
   pause new accounting work and drain active jobs before schema/code changes.
3. Build `odoo-bootstrap-image` from that same artifact and stage the matching
   serving addon tree; preserve unrelated addons. Verify hashes on both sides.
4. In a maintenance window stop serving old Python registries, run controlled
   per-tenant `ensure` installation/upgrades with the new bootstrap image, and
   restart the serving Odoo process against matching code. Avoid mixed code/schema
   service. Record individual successes/failures; do not silently skip tenants.
5. Verify installed versions, registry health, fresh-tenant provisioning and
   unaffected configuration before resuming jobs. Rollback after schema changes
   requires a coordinated backup restore, not merely an image downgrade.
6. If app/agent/Vault changes accompany this release, deploy them through
   `sh scripts/deploy.sh` and verify prod/test image parity separately.

No production addon sync, rebuild, restart, registry upgrade or client job was
performed by this audit. Test containers/databases/logs are retained for inspection.
