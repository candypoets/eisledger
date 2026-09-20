# POS branch extension v1

An immutable synthetic extracted-text routing suite alongside the frozen retail
scenario. Original full-year sources and evaluator expectations are unchanged.

18 independent cases cover ordinary sale, refund, grouped card settlement, split
tender, partial payment, chargeback, reserve adjustment, cash discrepancy,
retained float, grouped cash deposit, FX settlement, ordinary card settlement,
ordinary cash deposit, supporting guidance, combined grouping+FX, unrelated
company, insufficient evidence and conflicting copies.

`manifest.json` contains released source IDs, hashes and synthetic tenant identity.
`documents/` contains authored text sources representing extraction output. These
are not PDFs passed through OCR, and are not a full accounting execution pack.
`private-expectations.json` is evaluator-only. Execution reads only the manifest
and source files; no expected branch, finished Odoo state or gold outputs enter
Jev context. Monetary literals in these authored examples are source inputs,
not independently calculated accounting expectations.

This remains the original routing-only suite; its historical results certify no
accounting effects. Native exceptional executors have since been added and are
exercised separately by `../pos-execution-v1` and `../pos-partial-refunds-v1`.
Those packs supply synthetic originals/payment history, explicit component
inputs and independent native-state assertions. Combined shapes still require
an implemented composed plan, not arbitrary parallel execution.

Run actual Jev:

    node experiments/jev/workflows/pos_routes_live.mjs experiments/jev/fixtures/pos-branches-v1 <new-output-directory> <latest-budget-report>

Evaluate separately:

    python3 experiments/jev/evaluation/pos_routes.py <output-directory> experiments/jev/fixtures/pos-branches-v1/private-expectations.json

All monetary accounting remains Odoo-owned. This suite performs no Odoo writes,
no external submissions, and no calls to other models.
