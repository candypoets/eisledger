# Seven-scenario reinforcement — in progress

Goal: all seven frozen eight-email scenarios through production event handlers,
with native isolated Odoo, dependency replay, current vault projections and
verified downloadable documents/correspondence. Stop progression on defects,
fix, and restart all seven. No real delivery or production ledger writes.

## Integration and provisioning

- Checkpoint `53be121` preserves prior report/workforce implementation.
- Merge `c372002` integrates FX branch `5bd244d` (implementation `aa592fb`).
  Catalog conflict resolved by retaining both workforce and currency-rate kinds.
- Dedicated environment `/srv/eisledger-event-tests/reinforcement-20260922`,
  localhost port 18092, pinned addon/image fingerprint in environment.json.
- One NEW synthetic unused database is prepared as a template. Existing ready,
  acquired or client databases cannot be promoted. Native Odoo duplication
  regenerates UUID, copies the filestore; tenant bindings, agent credentials and
  admin credentials are replaced before a clone becomes ready. Failed clones
  remain quarantined. The template never receives fixture evidence.
- Cold template install: 45.44s; fresh clones: 3.37–3.57s each. Initial image,
  server, template and seven ready tenants: 79.23s. Warm reruns reuse the template.
- Native checks: seven distinct ledger UUIDs, correct tenant/database bindings,
  template agent credentials rejected in all seven clones. Evidence:
  `clone-isolation-verification.json`.
- Per-email health verification now checks its own tenant instead of scanning
  every historical scenario database.

## Campaign evidence

Each campaign is under `campaigns/batch-NN`; accounts/results are under
`runs/batch-NN-SCENARIO`. Earlier failures remain retained, never relabelled passes.

Batch 01: stopped after onboarding. Company supporting sources failed because
transaction role/archive folder confidence was incorrectly required. A lender
identity declaration generated action blockers from uncertainty between fact,
header and reference roles. Final replies existed privately but were absent from
vault downloads. Originals were available.

Batch 02: those fixes verified. All current replies/originals available in vault.
Stopped after onboarding because a NONE staff selection with confidence 0.87/0.88
became an internal failure, and payroll ignored separate company-profile evidence.

Batch 03: running with those fixes, explicit production vault HTTP download checks
(authentication is an isolated simulated session), Odoo posted-line projection
count verification, and immutable envelope comparisons across emails.

## Validation so far

- FX merged baseline: 171 JS tests passed.
- First round fixes: 174 JS tests passed.
- Second round fixes: 175 JS tests passed; additional separate-company payroll
  regression tracked in `/tmp/payroll-profile-regression.log`.
- Relevant Python controller/FX/workflow/report/vault suite: 244 passed (quiet
  output; 72+72+72+28 dots), with a Starlette/httpx deprecation warning.
- Vault publication and real HTTP download paths passed against retained batch-02
  retail results; production gateway reads the actual workspace files.

## Completion is not yet established

No campaign has passed all eight emails. A reply or zero failed events alone does
not prove all required accounting is complete. The evaluator-only fixture checks
include opening balances, partial settlements, cutoff, depreciation, payroll,
loans, FX and duplicate recovery; these require native-state assertions beyond
simple event completion. Existing generic golden record comparison explicitly
leaves semantic assertions unscored. Do not claim those as passes.
