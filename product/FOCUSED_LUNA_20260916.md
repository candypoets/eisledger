# Focused Luna repair and acceptance, 2026-09-16

Implemented a three-case, one-message iteration loop instead of an eight-stage
journey. Cases run concurrently in fresh synthetic tenants on the existing HTTP
test orchestrator/Odoo; model remains `gpt-5.6-luna`, low reasoning. No external
mail, payment, filing, second server, client template, or commit.

## Repair and deployment

- Annual addon 17.0.3.0.4 adds explicit `ledger_comparative` source mode: current
  posted ledger plus independently evidenced comparative CSV, with retained hash.
  It does not create historical journal entries or label management evidence audited.
- `inspect_preparation` reports missing configuration and all non-zero unmapped
  accounts together without generating a version or choosing classifications.
- The Odoo completion skill routes to that diagnostic and to payroll case outcomes
  and investigated missing-fact handling. Three wrapper passes remain unchanged.
- Focused payroll sources explicitly provide the previously absent employer facts.
  Its hidden amounts reuse the native statutory-workflow golden case; the agent
  receives sources, not expected answers. Odoo remains the calculator.

Final offline verification: `pytest -q -o addopts=''` passed 1,188 tests; the 17
focused-harness tests, skill validation and scoped diff checks also passed.

Native verification: four annual/evidence tests plus one real payroll golden-line
test passed on dedicated `acct_tnt_918eb7909be9c169c76e`, using non-serving
maintenance processes, not another Odoo server. Evidence directories:
`allocator-orm-508c6e3675a3d9b3eb66` and `allocator-orm-928010b403a3c06e28a9`
under `/srv/eisledger-test-library/accounting/runs/`.

Serving annual source was installed with recoverable module backup, then both
environments were deployed through `sh scripts/deploy.sh`. No existing client DB
schema upgrade was performed. The rollout preserved the full 97-database inventory
and accounting fingerprints of all 94 databases containing accounting tables.
Private proof: `/root/odoo-docker/backups/harness-code-5a4f127d73aec4aa8b24/report.json`.
Paired deployment/controller evidence:
`/srv/eisledger-test-library/accounting/runs/focused-launch-4a0cdf35a9990d686860`.

At the user's request, the consulting driver was stopped and its active
`job_a165b73a2e724d54b325` interrupted. Three prior jobs had succeeded. Its partial
ledger/evidence are retained and were not reused. Cancellation is annotated in
`full-year-20260916-evidence-v2/execution-7a294aa567dfc31001099ffb/report.json`.

## Execution

```sh
EISLEDGER_RUN_HTTP_ACCEPTANCE=1 EISLEDGER_EXPECT_CODEX_MODEL=gpt-5.6-luna \
  .venv/bin/python -u acceptance/focused_regressions.py --execute --job-budget 3
```

Campaign: `/srv/eisledger-test-library/accounting/runs/focused-875f511551ff79d21579fdb5`.
Three paid jobs, maximum concurrency three, one per tenant. All jobs returned
success; accounting acceptance is **two passes, one failure**, not three passes.
Total campaign 13m37s including provisioning; paid phase approximately 9m51s.
This shorter scope is not evidence of a faster model on identical workloads.

| Case | Time | Accounting result | Job | Tenant (database is `acct_` + this ID) |
| --- | --- | --- | --- | --- |
| Takeover year-end | 5m48s | Pass: comparatives, XML, three PDFs, immutable hashes, vault downloads | `job_9e68563d54f74cea9711` | `tnt_181548ffed799ff3ef00` |
| VAT/bank | 7m26s | Pass: exact invoice, amounts/dates, reconciled bank row, Q1 XML/PDF and vault | `job_df7e562262144b008b11` | `tnt_f544f848856c89c76a57` |
| Payroll month | 9m51s | Fail: no calculated payslip, no payslip PDF, employer configuration unapplied | `job_7f61d29f3ea34c3d8ab9` | `tnt_7b98f30c3fe5d1a1a57a` |

All observed container boundaries passed, all jobs were observed, no active jobs
remain, raw messages/source bytes were preserved, and Message-ID replays created
no additional jobs. Test resources remain retained; no database/workspace cleanup
was attempted. Vault checks use the loopback test gateway, not public live HTTPS.

### Harness corrections (no additional paid jobs)

The first launch stopped before paid intake because the snapshot helper received
a tenant object instead of its opaque ID. Fixed, guarded, and covered by regression.
Its unused tenant `tnt_e219cebbe89377126022` and evidence
`focused-159a0cb9842c99a504313159` are retained.

The original VAT assertion mistakenly checked field 461 (reverse-charge deduction).
The pinned 2025 TVA_DECT fieldlist identifies domestic purchases as 458 and total
deduction as 104. The retained version has 458=17, 104=17, 105=-17. The corrected
gate checks all three. Original evidence is unchanged; a saved-evidence-only
recheck records the corrected assessment and evaluator/original-report hashes:
`recheck-fda8cd5995956f04.json`. This command performs no RPC or paid invocation.
Final evaluator recheck (same two passes/one failure): `recheck-c48083ad2597b814.json`.
The evaluator also refuses to promote partially executed harness failures to passes.

Post-campaign read-only verification again confirmed the protected 97-database
inventory and all 94 protected accounting fingerprints unchanged. Exactly four
synthetic databases were added: the three execution tenants and the unused
preflight tenant listed above. No active jobs or destructive cleanup remain.

## Payroll diagnosis and next target

The source employer PDF, embedded extraction and OCR all contain **TST001**.
Luna entered **TS001**, hit the six-character validation, then falsely described
the source as having the shorter value and requested client correction. The
source image was inspected; this is not an OCR extraction failure. The complete
fixture and native calculator test do not establish that the agent applied them.

Other observed errors: wrong RPC argument shape, missing evidence name, timestamp
format, display labels instead of authority selection values, generic document
types, missing typed facts, and tax-card projection linkage. Recorded incorrect
projections required corrections. No fabricated salary calculation escaped into
the ledger: calculation never occurred. There were 65 shell commands, 21 nonzero
exits and four successful shell exits containing a traceback (these counts are
observations, not all distinct accounting defects).

Next narrow target: exact identifier/source-value verification before recording
immutable evidence, plus a source-backed authority-evidence input builder/validator
that supplies mechanical metadata without guessing client facts. Then rerun only
`--scenarios payroll_month --job-budget 1`, with separate authorization for that
additional paid job. Do not add another broad prompt pass or replay the whole year
merely to test that correction.

The full-year frozen pack was not rewritten. Broader company judgment, corrections,
monthly payroll continuity, FX and complex closing remain separate acceptance work.
