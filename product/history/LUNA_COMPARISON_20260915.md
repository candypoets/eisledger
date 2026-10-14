# Luna low comparison — 2026-09-15

Outcome: **acceptance failed at discovery; accounting competence not established**.
No invoice or filing-generation stages were sent after the failure. Production
remained on Sol throughout. No prompts, accounting gates or model-generated
records were corrected to obtain a pass.

## Execution

The paired deployment used `EISLEDGER_TEST_CODEX_MODEL=gpt-5.6-luna sh scripts/deploy.sh`.
Both following commands were manually invoked with
`EISLEDGER_RUN_HTTP_ACCEPTANCE=1 EISLEDGER_EXPECT_CODEX_MODEL=gpt-5.6-luna`:

```sh
.venv/bin/python acceptance/luna_image_probe.py
.venv/bin/python acceptance/proactive_preparation.py --execute
```

The synthetic image probe passed in 6.252 seconds. No ledger or tenant workspace
was mounted. Evidence:
`/srv/eisledger-test-library/accounting/runs/luna-probe-f1efbbb02c052c71cce61e9e/report.json`.

First journey `87b60da472bdd3e2eb90c7fa` failed with provider capacity before any
tool execution: zero accounting entries. One bounded fresh retry was performed.
Retry `826fc84261e90c4ba141d54d` completed its first Codex job, then failed the
discovery gate. Luna found B83197, retained the research JSON and correctly named
LOG 2 GO S.A., but left Odoo `res.company.company_registry` empty. The reply and
research evidence were not substitutes for the missing ledger identity field.

## Gates

| Gate | Result |
| --- | --- |
| Test-only Luna / low, production Sol | Passed |
| Synthetic image capability | Passed |
| Fresh opaque simulation tenant/database | Passed |
| Raw MIME, attachment checksums, reply threading | Passed on discovery |
| Duplicate Message-ID | Passed on completed retry discovery |
| STATEC research and retained RCS evidence | Passed |
| RCS persisted in Odoo | **Failed** |
| No discovery accounting entries | Passed |
| Invoice facts, VAT, year-end XML/PDF, review offer | Not reached |

## Measured discovery comparison

Worker start-to-finish, excluding initial database provisioning:

| Model | Seconds | Input tokens | Cached input | Output tokens | Reasoning output |
| --- | ---: | ---: | ---: | ---: | ---: |
| Sol baseline | 205.960 | 476204 | 420864 | 6286 | 1329 |
| Luna low | 95.269 | 183251 | 140032 | 3086 | 444 |

Approximately 54% lower latency for this stage, but different task completeness.
This is not a full-journey speedup or a controlled statistical benchmark. Sol's
baseline predates the XML-byte and annual-deposit fixes. The runner records the
requested model/effort; this is not independent provider attestation. No monetary
cost claim is inferred from subscription-backed token counts.

## Retained resources and evidence

- Capacity attempt: `tnt_176317ba717d0c2946c5`, database
  `acct_tnt_176317ba717d0c2946c5`, job `job_8b361a6996224351b223`.
- Completed discovery attempt: `tnt_3c704097c5bc6e6f6840`, database
  `acct_tnt_3c704097c5bc6e6f6840`, job `job_573926311e534e0eacef`.
- Redacted journey evidence is under
  `/srv/eisledger-test-library/accounting/runs/proactive-<run>/evidence.json`.
- Both databases/workspaces are retained under the HTTP harness's review policy;
  no database deletion or client-database upgrade was performed. Zero active test
  jobs were verified after completion. Probe container removed exactly.
- Private event logs remain inside the test root. No bearer link, cookie or
  credential is included in this report.

Changes: simulation-only runner/runtime/Compose override; model/latency evidence
and preflight checks in the existing harness; separately gated image probe;
seven ordinary regression tests and runbook. Full ordinary suite (951 tests at
collection) passed; the subsequently added seventh model test also passed, and
the final focused set passed all 44 tests. Current collection totals 952 tests.
Compile and diff checks passed. No commit.

Recommendation: retain Sol for accounting. For further model evaluation, explicitly
choose either a fresh Luna medium run or a diagnostic continuation that records
the failed discovery gate permanently; do not silently repair the tenant or
weaken the gate. Restore test defaults with `sh scripts/deploy.sh` without the
Luna environment override after the comparison.

Restoration completed: `sh scripts/deploy.sh` exited zero; both orchestrators
returned `('gpt-5.6-sol', None)` from the runtime profile. All deployment health
and image-parity checks passed. The opt-in comparison implementation remains
available, but no Luna default was persisted in `.env`.
