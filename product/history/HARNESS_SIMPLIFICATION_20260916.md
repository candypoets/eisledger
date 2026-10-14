# Typed evidence application and instruction consolidation

Source implementation only, 2026-09-16. No deployment, paid replay, live Odoo
mutation, mail, cleanup, or commit was performed for this change. Unrelated dirty
worktree changes remain intact.

## What the audit supports

The tenant `agent_context/AGENTS.md` was 331 lines, not approximately 1,200;
the root engineering `AGENTS.md` is 43 lines and was not edited in this change.
The larger reading load comes from combined instructions, installed knowledge
and tool output. In the last focused payroll failure
(`focused-52ee71c8da4b8677237f3db6`, `job_d3d296bc64024c0b9b98`), one field-discovery
output alone contained 123,916 characters. This is not a measured token count or
proof that instruction length caused the failure.

Observed failures were more concrete: an extra RPC argument wrapper, malformed
JSON, then separate recording of evidence before consumer validation, and an
unnecessary exceptional-rate evidence binding. Shorter instructions alone cannot
guarantee a correction; the command now removes the fragile argument assembly.

## Changes and ownership

- `src/eisledger/odoo_evidence.py` and `odoo_cli.py`: typed `evidence-apply`, explicit
  create/write, positive distinct IDs, a values-object file, and a required receipt.
  Ordinary calls/searches also accept `--args-file` and `--kwargs-file` without
  changing their RPC contracts or removing inline JSON support.
- `src/eisledger/odoo_batch.py`: reuse the existing durable, private, one-use receipt
  for the single atomic server operation. Ordinary multi-RPC batches remain
  non-atomic. Neither path automatically retries an ambiguous outcome.
- `agent_context/AGENTS.md`: 331 to 164 lines. Owns operating mandate, tenant/company
  boundary, evidence, company-field ownership and consolidated client reply.
- `agent_context/filing-preparation.md`: 185 to 125 lines. Owns result/readiness,
  artifact and payroll-reference contracts. Removed version-specific generator
  snapshots; installed, relevant knowledge topics own their actual procedures.
- `skills/odoo-accounting/SKILL.md`, `references/record-operations.md`,
  `references/rpc-execution.md`, and payroll's installed
  `knowledge/luxembourg-payroll.md`: route to the typed command; prefer selected
  field discovery; distinguish applicable inputs from optional exception fields.
  The skill-creator guidance informed this separation of shared rules and
  task-specific references, rather than appending another generic checklist.
- `acceptance/focused_regressions.py`: separate `vault_session` from a mandatory
  payroll download gate. The downloaded review PDF's hash must match Odoo's
  payslip hash; an empty authenticated vault is insufficient.
- `tests/test_odoo_evidence_cli.py`, `tests/test_focused_regressions.py`: regressions
  for the CLI boundary, receipt failures, exact source copying, and artifact gate.

Example syntax (IDs and filenames are illustrative, not defaults):

```sh
eisledger-odoo evidence-apply --evidence 7 8 --model res.company --write 1 \
  --values-file internal/company-values.json --receipt internal/company-apply-01.jsonl
```

The values file is one JSON object, not an RPC argument array. The command invokes
the existing `eisledger.authority.document.record_and_apply` once. Odoo retains
permissions, consumer validation, savepoint rollback, and every calculation.
It does not infer source bindings, facts or classifications. `$source` exact-copy
handles remain supported. Read back destination records before claiming success.

Invalid file shape, duplicate keys, non-finite numbers, oversized files, invalid
IDs, or unresolved references fail before credentials/RPC. Existing receipt paths
and symlinks cannot be reused. A lost response may follow a commit: inspect the
ledger before retrying; changing the receipt name is not deduplication.

## Verification and limits

Full host suite (`.venv/bin/pytest -o addopts='' -q`): 1,286 passed in 65.30 seconds,
with one existing Starlette/httpx deprecation warning. Focused offline checks:
188 passed. Skill and agent-context validators, Python compile checks, CLI help,
and `git diff --check` passed. All tests used temporary/mocked state, not real Odoo.
Native savepoint behavior was validated in the prior evidence setup work; this
turn does not claim a new native or container integration run.

Read-only evaluation of retained evidence confirmed the added download gate
passes the earlier successful payroll campaign
`focused-57b08f862d19151f6f7c0bc6` and fails the empty-vault campaign above.
No historical reports or artifacts were rewritten.

The three runtime passes, model configuration, retry/recovery boundaries, tenant
administrator authority and isolation are unchanged. No new phase, permission
allowlist, calculation service, dependency or schema migration was added.

Next validation: paired deployment under `scripts/deploy.sh`, including the updated
installed payroll knowledge, then one fresh focused Luna payroll replay. Compare
argument/setup errors, successful typed application, exact identifier read-back,
native payroll totals and the actual vault PDF download. Speed and agent behavior
improvements remain hypotheses until that replay; job success alone is not a pass.
