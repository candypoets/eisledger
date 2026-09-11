# Annual TVA ledger validation — 8 September 2026

## Result and boundary

Final-v2 TVA 17.0.6.0.0 / base 17.0.4.0.0 passed **91 fresh-install and 91 upgrade ORM tests**. The count includes the two ordinary-invoice rate regressions beyond the anticipated 89. Real public-action XML/PDF generation passed for 12 monthly versions, mapped annual reconciliation, standard annex, simplified TVA_DECAS and migrated annual preparation. Local validation is **not authority acceptance or submission**.

No serving/client database, simulation configuration, production image or authority system was changed. The dedicated HTTP container `eisledger-annual-v2-eisdor83-http` was stopped after export (inspected: `exited`, running false). No published HTTP ports were used.

## Reproducible evidence

Final repository handoff: `product/examples/ecdf/annual-expanded/` retains the selected **16 packages** (12 monthly, complete office-cost annual, standard annex, TVA_DECAS and upgraded prior annual). Earlier correction versions remain in the audit directory below. The independent `scripts/verify_annual_ecdf_samples.py` comparison is retained as `product/examples/ecdf/annual-expanded/comparison.json`: **1,068 XML numeric fields and 3,419 PDF rows**, exact-original v2 XSD, table text, choices and hashes passed with zero mismatches. The Odoo owner reported the final full host suite as **825 passed, one existing warning**; this is distinct from the platform's directly executed 160-test focused run.

Audit root: `/tmp/eisledger-annual-v2-EISDor83`.

- `run.py`, `frozen-source.json`, `fresh.log`, `upgrade.log` retain isolated runner and results.
- `annual_packages.py`, `office_correction.py`, `office_complete.py` reproduce the original run and subsequent explicit fixture-classification corrections, retaining earlier versions rather than overwriting evidence.
- `packages/` contains 18 matched immutable-version exports; each includes XML, snapshot JSON, validation report, real review PDF and a hash/byte-count manifest.
- **Use `packages/annual-ledger-office-complete/` (version 46) for the complete mapped annual example.** The earlier `annual-ledger-12-months` and `annual-ledger-office-consumables` exports remain historical fixture evidence, not the final complete-cost example.
- `packages/monthly/01` through `12` are the actual same-company/year monthly source versions. Other final examples: `standard-annex`, `simplified-decas`, `upgraded-prior-annual`.
- `check_packages.py` and `comparison.json`: all 18 package hashes checked; **4,307 PDF snapshot rows** matched, including annual choices and reconciliation rows; emitted numeric values, annual XML choices and repeated expense values checked against snapshots. Both XML and snapshot digests appear in each PDF.
- `frozen-addons.tar.gz` SHA-256: `d7adbaa42a6023bffe88976587331fb067dcf06dc03de4d39891e5142b831033`.
- Fresh log SHA-256: `22b54622d649303b3575eff4bc8ed029c0a2e0ff66d22afa4f6c2eb9fe862967`.
- Upgrade log SHA-256: `b7dc79d1b0219d5e93bfc4531e841cb06ba7f814115691cde8aeea2ed8db5d07`.

## Ledger and annual results

New synthetic LU/EUR company, normal posted 2024 invoices: February sale 100, credit 20, fully deductible office-consumables purchase 50; April sale 1,000. February draft sale 1,000 remains excluded. Explicit stock Odoo 17% sale/purchase taxes; invoice-generated tags, no tag injection or ledger-extraction mock.

| Annual field | Explicit treatment | Expected = actual EUR |
| --- | --- | ---: |
| 002 / 701 | Goods resold unchanged, income account sign −1; evidenced shared rate tag mapping | 1,080.00 |
| 332 / 192 | Office-consumables expense account sign +1 / annex net total | 50.00 |
| 333 / 193 | Bill input-TVA account sign +1 / annex TVA total | 8.50 |
| 085 / 104 | Tag 458 explicitly classified as fully deductible general office cost | 8.50 |
| 103 | Output TVA | 183.60 |
| 105 | Net payable | 175.10 |

The VAT-account mapping was used only after asserting its posted 2024 company entries consist exclusively of this bill's input-tax line. This is not a blanket classification policy for mixed-use/shared accounts. The synthetic office classification is explicitly recorded as fixture evidence; it is not a claim about any client.

Automatic monthly collection selected exactly 12 current TVA_DECM versions, excluding the quarterly record. Annual 103/104/105 reconciliation differences are all zero. Missing mappings persist exceptions; missing month blocks preparation; automatic cash-ledger treatment remains needs-review. Repeating unchanged preparation reused its immutable version.

Standard annex checks: scalar 285=10, 286=1.70; repeated row 411 description, 412=30, 413=5.10; totals 414=30, 415=5.10. Separate annual-only TVA_DECAS generated real XML/PDF. All exported XML passed validation against the **unchanged pinned official v2 XSD** with xmlschema; no portal acceptance claim.

## Upgrade baseline and dependency image

Committed HEAD predates the annual model and cannot contain an annual record. The migration baseline is the previous validated local snapshot `/tmp/eisledger-invoice-rates-YcOXSOHn/fixed`, not a claimed committed-baseline annual migration. Baseline setup/seed logs remain in `/tmp/eisledger-annual-v1-F077EF0Y`.

The prior annual record/version 1 survived. Regeneration without the new deposit choice returned persistent needs-review; explicit 999=1 generated version 28 and a real PDF. Original XML/snapshot hashes remained unchanged and are recorded in its export manifest.

Dedicated DBs: `eisledger_annual_v2_eisdor83_fresh` and `eisledger_annual_f077ef0y_upgrade`; separate existing integration PostgreSQL/network, never a client DB template. Image `sha256:8d69942564b1efaed8085738b644480f4909aae4ff4e093371d919dc1ad076a7`, with xmlschema 4.2.0 / elementpath 5.1.4. See [dependency rollout plan](ODOO_XMLSCHEMA_DEPENDENCY_PLAN.md); serving/bootstrap rollout remains separately authorized work.

## Post-v2 cash-only delta

Preserved the v2 source/logs/packages. `final/odoo_addons` differs only in `services/cash_tva.py`: reject missing reference/None operation and catch malformed Decimal fractions as per-item exceptions. No ORM/XML/PDF source changed.

`cash_check.py` through the public `calculate_cash_workpaper` Odoo model method passed in a separate no-HTTP isolated container against that final snapshot: three invalid items recorded exceptions while supported partial/prior-year sales and 50% purchase deduction remained (004/701=50, 702=8.50, 085=4.25). Explicit rollback; no ORM mutation. `cash.log` retains evidence. Final focused host suite: **160 passed**, including 156 generator cases (`host-final.log`). No claim that the v2 full ORM runs tested this later helper delta.

Final addon archive SHA-256: `d39733e784db14e34798d5db05cacaea3cc96e54b65b1140f42877cae3b0645a` (`final-addons.tar.gz`). Automatic cash ledger extraction, special regimes, authority acceptance and deployment remain outside these successful checks. PDFs were text-consistency checked; no new visual usability certification is claimed.
