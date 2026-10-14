# Odoo readiness audit

Audit date: 2026-09-08. Owner: eis-odoo. This is a bounded engineering audit of the current working tree; existing unrelated changes are preserved. No deployment, client-ledger mutation, simulation change, filing, payment, or client email is part of this audit.

## Assessment and evidence boundary

The repository supplies nine Odoo 17 addons covering the core Luxembourg ledger, quarterly TVA preparation, annual-account review workpapers, archived authority evidence and monthly payroll. Source availability is not proof of installation, configuration completeness, statutory coverage, or authority acceptance. The PRD's remaining invoicing, owner-money, document drafting, professional-review and submission workflows cannot be inferred from the presence of Odoo accounting.

Requirements inspected: `AGENTS.md`, `product/PRD.md`, `product/TEST_ORCHESTRATOR.md`, `product/history/OWNER_CC_ROUTING_RECOVERY.md`, custom payroll/evidence READMEs, vendored payroll READMEs and provenance, payroll schema resource README, manifests, bootstrap entrypoint, company/access hooks, Odoo adapter, addon tests and host tests. No independent regulatory revalidation was performed; date/format coverage below describes the installed source contract.

## Capability-to-module matrix

| Expected capability | Module / source version | Dependencies and readiness evidence | Remaining configuration / limitation |
| --- | --- | --- | --- |
| Fresh isolated tenant, LU/EUR company | `eisledger_company_seed` 17.0.1.0.0 | `base`; initial hook binds configuration to database and records opaque tenant identity | Name/email seeded; legal identifiers must come from evidence. Existing client DB must never be a template. |
| Ledger, invoices/bills, journal posting, reconciliation | core `account`, `l10n_lu` | Explicit bootstrap installation; chart loads after LU seed | Source manifest does not establish running core version or complete end-to-end invoicing product. |
| Administrator-equivalent tenant accounting agent | `eisledger_agent_access` 17.0.2.0.0 | `account`, `l10n_lu`, `l10n_lu_ecdf`; separate audit user gets administrator groups and one company; bootstrap reconfigures on ensure | Isolation remains database/workspace/credential boundary; no artificial RPC allowlist is added. |
| eCDF identifiers and offline envelope validation | `l10n_lu_ecdf_base` 17.0.1.0.0 | `account`, `l10n_lu`; bundled XSD and identifier constraints | Matricule, assigned six-character prefix and interface identifier required; no authority credentials. |
| Quarterly TVA XML and review PDF | `l10n_lu_ecdf` 17.0.3.0.1 (audit fix; prior 17.0.3.0.0) | `account`, `l10n_lu`, eCDF base; posted tax tags, report formula mapping, deterministic XML and local validation | Exact calendar quarters; declared regression profile 2024–2026. Nonzero unsupported fields block generation. PDF is review-only. |
| Annual PCN, abbreviated balance/P&L review PDFs | `l10n_lu_ecdf_annual_accounts` 17.0.1.0.0 | `account`, `l10n_lu`, eCDF base; posted ledger or supplied audited CSV profile | Twelve-month year; supported account mappings only. Official interactive eCDF templates are not installed by this addon; no annual submission XML generator. |
| Immutable archived authority correspondence projection | `eisledger_authority_evidence` 17.0.1.0.0 | `hr`; source Message-ID/path/SHA, employee/company links and effective-dated correction chains | Source archive bytes and extracted authority/company/employee facts still required; projection does not authenticate issuer. |
| Employee/contract/payroll primitives | `payroll` 17.0.1.2.1; `payroll_account` 17.0.1.0.2 | Vendored OCA commit `7971c8cd711e5dff8ebade472a186134d39d86ad`; `hr_contract`, `hr_holidays`, `mail`, `account` | Generic OCA accounting rule configuration alone does not establish LU statutory payroll readiness. |
| Monthly payroll calculations, posting, immutable payslips and correction chain | `eisledger_lu_payroll` 17.0.4.2.0 | `payroll_account`, `l10n_lu`, authority evidence; LU_MONTHLY, per-employee cases, roster and immutable attempt/export evidence | Company payroll journal/accounts, authority identifiers/risk evidence, employee identity, contract/classification, tax card and prior YTD context needed. Missing inputs block affected work only; no certified ruleset prerequisite. |
| Payroll declarations and certificates | same LU payroll addon | DECSAL/DECSAL_REVIEW, DECMAL, DECAFF, RTS review/XML, ECSP control/XML, salary certificate services and pinned schemas | Monthly calculator source range 2025–2026; ECSP XML and Model 160 source coverage 2025. Partial periods and other documented unsupported cases remain precise exceptions. Preparation never means filing/payment. |
| Client-facing invoice issuance, owner-money and controlled drafting | no dedicated addon in this inventory | PRD explicitly lists remaining implementation | Core ledger primitives support accounting work, but compliant immutable client document workflows need separate product validation. |
| Professional acceptance and authority submission | separate orchestrator/professional workflow | No authority/payment integration established by these modules | Human review before external acts; tenant agent never receives authority/payment credentials. |

## Updated filing capability matrix — base-alignment fixes 2026-09-08

| Capability | Source module/profile | Implementation and limits |
| --- | --- | --- |
| Quarterly TVA XML/review PDF | l10n_lu_ecdf 17.0.9.0.0; TVA_DECT/model 1, 2023–2026 | Exact quarters; supplied VAT preserved; native recognition; explicit accrual/cash sales regime. |
| Monthly TVA XML/review PDF | l10n_lu_ecdf 17.0.9.0.0; TVA_DECM/model 1, 2023–2026 | Exact months; separate profiles; supplied VAT preserved; native recognition and explicit regime. |
| Annual TVA XML/review PDF | l10n_lu_ecdf 17.0.9.0.0; TVA_DECA/TVA_DECAS model 1, 2023–2026 | Base Odoo amounts and supplementary facts; monthly/quarterly reconciliation; full calendar years only. |
| Annual accounts XML/review PDFs | l10n_lu_ecdf_annual_accounts 17.0.3.0.0 | Official PCN/abbreviated statements/tableau; one immutable snapshot for all PDFs/XML; prior earnings and evidenced allocations/closing entries; native or explicit comparative dates; EUR company. |
| Current schema/authority acceptance | Not established | Public v2 XSD and implemented form controls; interface acceptance and universal statutory/client coverage remain unverified. |

This matrix describes source capabilities, not a deployment or tenant upgrade.
See [alignment fixes](ODOO_BASE_ALIGNMENT_FIXES.md) for validation and exact source boundaries.
Current-year appropriations need a supported pre-allocation source; missing earnings
origin evidence must not be guessed. Audited CSVs still need compatible PCN inputs.

## Findings by severity

1. **High — existing-database upgrade coverage incomplete.** Bootstrap `ensure` originally updated company seed, authority evidence, LU payroll and access only. It ran `--init` for TVA/annual modules, which is not an installed-module upgrade. eCDF base, TVA and annual schema/data revisions could remain unapplied. Platform has fixed the update list in the working tree and updated its host regression test; both now include all three omitted modules. No client upgrade is authorized or executed by this audit.
2. **High — stale TVA artifacts after recomputation, fixed in source.** `action_compute` previously replaced figures but retained old XML, XML hash, PDF/hash and validation timestamps. `action_generate_pdf` could validate that old XML because it already existed. The fix invokes the existing reset path before computing, retaining manual overrides and removing stale generated artifacts. Module version bumped to 17.0.3.0.1. New ORM regression exercises recomputation with pre-existing XML/PDF and a preserved manual field.
3. **High — required annual module absent in four tenant databases.** Platform read-only inventory found `l10n_lu_ecdf_annual_accounts` installed in 18 of 22 opaque tenant databases and uninstalled in four, including `tnt_7981433caca954a7bb8d`. Its Odoo annual-account capability is unavailable until a coordinated install/ensure. This does not erase any existing workspace workpapers. Exact affected IDs are in the operational audit.
4. **High — application deployment does not roll out Odoo artifacts.** `scripts/deploy.sh` builds app/agent/Vault images only. The serving Odoo addon directory and bootstrap image require the separate steps described in README; Odoo registry/schema updates must also be coordinated. Without those steps, application parity can pass while addon code stays old. Platform owns the rollout plan; this audit does not deploy.
5. **High for payroll posting/eCDF export — current tenant is not configured.** Read-only aggregate inspection confirms LU/EUR, the LU chart and 753 nondeprecated accounts, but no payroll journal or any of the six explicit payroll account bindings (benefit clearing is conditional), and no eCDF matricule/prefix/interface. Complete supported bookkeeping and preparation; configure the missing facts from evidence before affected posting/export. Do not invent authority identifiers or change the simulation context.
6. **Medium — broader report lifecycle follow-up.** TVA and annual reports use mutable draft/generated records, unlike immutable payroll exports. Direct edits to inputs after generation and annual PDF metadata invalidation warrant dedicated lifecycle/versioning coverage. Immutable workspace archival must preserve any issued/reviewed version; this bounded fix does not claim full report immutability.
7. **Medium — statutory/product breadth remains narrower than module presence.** Annual documents are review PDFs, quarterly TVA is a bounded profile, and payroll excludes documented unsupported periods/schemes. Preserve explicit exceptions and complete supported employee work; do not convert engine limitations into a prerequisite for all payroll preparation.

## Validation

- Host command `.venv/bin/pytest tests/test_odoo.py tests/test_payroll_addon.py tests/test_lu_*.py`: **319 passed** (initial 0.45 s; repeated after coordinated bootstrap change: 0.50 s). Tests use mocks/pure calculation services; this does not execute Odoo ORM tests. An earlier command included a nonexistent `tests/test_authority*.py` glob and collected no tests; corrected command above passed.
- Parsed all addon Python files; checked all nine manifests' data/demo paths; parsed 46 referenced XML files successfully. External dependencies: `account`, `base`, `hr`, `hr_contract`, `hr_holidays`, `l10n_lu`, `mail`. This validates syntax/resources, not Odoo model/view semantics.
- `git diff --check`: passed at source-check time.
- **Real Odoo fresh install: 81 tests, zero failures, zero errors. Real Odoo baseline-to-current upgrade: 81 tests, zero failures, zero errors.** Read `fresh.log` and `upgrade.log` under `/tmp/eisledger-orm-audit-ubpTShiH`. The new recompute regression appears in the fresh log at 11:55:16 UTC; final summaries are 11:55:46 and 11:56:01 UTC. Platform created separate empty databases on the dedicated payroll integration PostgreSQL/network, used read-only source snapshots and production's actual Odoo image, and installed baseline commit `f08060069b90f84417503c2aaf35e16832a7f873` before updating the upgrade DB. No client DB template was used.
- Odoo coverage includes real salary-structure calculations, balanced posting and archived PDF locking (QWeb HTML rendered, PDF bytes mocked; actual wkhtmltopdf rendering remains unverified), correction ordering, per-employee isolation, immutable authority evidence and declaration package behavior. Tag selection and exact environment are in [the platform audit](ODOO_OPERATIONAL_AUDIT_20260908.md). These runs validate addon installation/upgrade; they do not execute the full orchestrator bootstrap `create`/`ensure` secret lifecycle or prove all tenant configuration.
- Install logs contain existing RST description warnings, including `Unexpected indentation`; the Odoo test runner itself reports zero errors. Formatting warnings are not an installation failure.

## Operational inventory and next action

Platform's read-only inventory is retained in [ODOO_OPERATIONAL_AUDIT_20260908.md](ODOO_OPERATIONAL_AUDIT_20260908.md). Actual serving image: `sha256:dee58cfee7b0e452a99a8c2751092a7c023dde9ff1e3cfbb5e4ca0949bdae583`; server `17.0-20260504`. Inspected core versions: `base` 17.0.1.3, `account` 17.0.1.2, `l10n_lu` 17.0.2.2. Inspected payroll/evidence/eCDF base versions match the matrix; TVA remains **17.0.3.0.0 in production**, so the source fix is not deployed. All 22 tenant catalogs report account, l10n_lu, eCDF base/TVA and Eisledger payroll installed. The annual exception is above. Catalog versions are not code hashes or proof that a long-running Python registry has reloaded. `Dockerfile.odoo-bootstrap` pins base image digest `sha256:f4d974041d580ef358ab2d7a49a67439252797a791b7799d3a3432da3ac92722` and packages addons at `/opt/eisledger-addons` ahead of host addons. App/agent parity checks from the prior deployment do not establish Odoo addon/runtime parity by themselves.

Fresh install, controlled upgrade and addon ORM checks now pass. Before a platform-owned rollout, establish runtime/addon parity, verify the complete bootstrap lifecycle in isolation, and obtain configuration evidence for the particular tenant's requested work. Production PDF rendering, unaffected-tenant configuration and full external-format acceptance remain unverified. Use `sh scripts/deploy.sh` for production/test parity; deployment and any tenant lifecycle execution remain coordinator/platform owned. Preserve existing client data and simulation configuration.

## Filing-generator follow-up — 2026-09-08

Source implementation and final isolated validation now supersede the earlier
filing capability gaps in this audit: see
[FILING_GENERATORS_20260908.md](FILING_GENERATORS_20260908.md). Quarterly TVA
2023–2026 is strengthened; separate standard annual TVA core and standard-PCN
abbreviated annual-account XML packages are implemented with immutable review
snapshots. Explicit exclusions and partial validation remain documented there.
Host tests passed 714; fresh Odoo installation and baseline upgrade each passed
85 tests. Three matching synthetic XML/PDF packages are retained. These results
do not change serving versions or tenant configuration: no rollout occurred.
Current developer XSD/interface-scope evidence remains outstanding.
