# Evidence setup reliability — 16 September 2026

At initial handoff this was implemented and regression-tested, not yet deployed.
The subsequently authorized rollout and single Luna replay are recorded in
[the replay report](EVIDENCE_SETUP_REPLAY_20260916.md): deployment passed, but the
accounting acceptance test failed. No external mail, filing, payment or commit.
Test model configuration remains Luna. No fourth workflow pass was added.

## Observed problem and fixes

The successful focused payroll run `focused-57b08f862d19151f6f7c0bc6`, job
`job_94675238ff8f4cec803d`, passed its 23 gates but had 11 nonzero shell commands.
Some commands contained multiple failed operations. An additional Odoo failure
was hidden by a later successful command in the same shell invocation. These are
setup/execution failures, not 11 independent payroll calculation defects.

| Observed failure | Change |
| --- | --- |
| Top-level `search_read` rejected | Read-only `search-read` / `search_read` aliases forward to the existing model method; JSON validation still precedes connection. |
| Required evidence display name omitted | `ingest_document` uses the supplied original filename only when `name` is absent. Explicit names remain unchanged; no accounting fact is inferred. |
| Mail ISO timestamp rejected | Ingestion normalizes an ISO timestamp with explicit offset to UTC at Odoo's second precision. Equivalent timestamp retries identify the same projection. |
| Standard employment incorrectly marked specially confirmed | Field label/help and payroll guidance explain that the flag is only for non-standard schemes. Existing validation is unchanged. |
| Tax-card treatment confused with electronic format | Field discovery includes required/relation/selection metadata; field help and installed payroll guidance distinguish treatment from document format. |
| Evidence sealed before employee linkage; subsequent edits and changed ingest retries rejected | New `eisledger.authority.document.record_and_apply(model, values, record_ids=None)` records and creates/writes its consumer inside one Odoo savepoint. Consumer failure rolls back recording too. Complete related records and evidence drafts first. |
| Incompatible authority document classification | Consumer errors identify the applicable accepted types. The agent still must select a classification supported by the retained source. |
| Tax-card path differed from its source projection | Guidance uses returned source path/hash and IDs via existing batch references, rather than reconstructing provenance. Constraints remain strict. |
| Hand-counted source offsets exceeded the line | `source-text` now returns token handles such as `{"$source":"s1-embedded:L2:T3"}`. CLI copies the selected token verbatim. Explicit spans remain supported for multi-token identifiers. |
| Shell success masked an earlier failed mutation | RPC guidance directs dependent calls through the existing fail-fast batch receipt; scripts must check each return code. No new retry loop. |

The skill update keeps generic draft/immutable-transition guidance in record
operations and RPC mechanics in their reference. Payroll-specific fields and the
atomic method contract live in installed payroll knowledge, not the three common
pass prompts. Neither root nor tenant `AGENTS.md` was edited for this change.

## Preserved boundaries and limitations

- All accounting calculations remain in Odoo. The new helper adds transaction
  composition, not a calculator, permission allowlist or privileged service.
- Ordinary ACLs and consumer constraints still run, without `sudo`. Native tests
  prove rejection of cross-company evidence, wrong employee links, classifications,
  source paths/hashes and periods; previously recorded sources remain immutable.
- The helper does not infer bindings or guarantee that every arbitrary destination
  model validates evidence. Consumers enforce their own supported contracts.
- A successful evidence application is not payroll finalization, submission
  authority or proof of source authenticity. Review requirements are unchanged.
- The create variant is **not an idempotent retry API**. After an uncertain RPC,
  inspect actual records before creating anything again. Existing source-key ingest
  idempotency still refuses changed payloads; amend a draft using `write`.
- Token handles prevent retyping/counting errors, not selecting the wrong fact or
  trusting incorrect OCR. The existing independent read-back guard is unchanged.
- No claim of faster or error-free Luna behavior: a new paid replay is still needed
  after coordinated rollout. The last successful paid result remains untouched.

## Validation

- `.venv/bin/pytest -q`: **1,246 passed**, one existing Starlette/httpx deprecation
  warning. Ordinary tests use mocks/temporary data, not live Odoo.
- Native existing-instance maintenance: **88 tests, 0 failures, 0 errors, no skips
  observed**, using tags `/eisledger_authority_evidence,/eisledger_lu_payroll`.
  All 12 newly added native test methods actually ran.
- Target was only the previously nominated synthetic
  `acct_tnt_918eb7909be9c169c76e`: simulation enabled, exact control-store/credential
  identity matched, zero jobs before/after. Both orchestrators were idle.
- Used the existing Odoo image in a **non-serving** maintenance process with
  `--stop-after-init --no-http`, upgrading only `eisledger_authority_evidence` and
  `eisledger_lu_payroll`. No new Odoo server, cloned database, agent container or
  change to serving addon files/images. The exact maintenance container was removed.
- Full database inventory unchanged: **102 entries**. Fingerprints of
  `account_move` and `account_move_line` were unchanged across **98 protected
  pre-existing accounting databases**, excluding the nominated maintenance target.
  These are ledger fingerprints, not claims of full-database byte equivalence.
- Frozen addon manifest matched the worktree after execution; manifest SHA-256:
  `902c7d080212649c6d51f01aa9bf1c7bed743072d869bfd6268763a7f586c76f`.
- Both skill validators, `scripts/validate_agent_context.py`, compilation and
  `git diff --check` passed. The skill validator used system Python because the
  project virtualenv does not include its PyYAML dependency; no dependency changed.

Private redacted control report:
`/srv/eisledger-test-library/accounting/runs/evidence-application-637732a3c3a55a616c20/report.json`

Native proof, frozen sources and private log:
`/srv/eisledger-test-library/accounting/runs/allocator-orm-a1054822323453413007/`

The native execution controller is
`/tmp/eisledger-evidence-application-native.py`; it refuses any target except the
nominated tenant and requires `EISLEDGER_NOMINATED_ORM_READY=tnt_918eb7909be9c169c76e`.
It is an operator maintenance invocation, not an ordinary pytest hook. The
synthetic database and private evidence are retained; nothing was deprovisioned.

## Files changed for this task

- `src/eisledger/odoo_cli.py`, `src/eisledger/source_identifiers.py`
- `tests/test_odoo_cli_tools.py`, `tests/test_source_identifiers.py`
- `skills/odoo-accounting/SKILL.md`, its `references/record-operations.md` and
  `references/rpc-execution.md`
- `skills/luxembourg-accounting/references/evidence-archive.md`
- `odoo_addons/eisledger_authority_evidence/{__manifest__.py,models/authority_document.py,tests/test_authority_evidence.py}`
- `odoo_addons/eisledger_lu_payroll/{__manifest__.py,knowledge/luxembourg-payroll.md,models/hr_contract.py,models/tax_card.py,models/res_company.py,tests/__init__.py,tests/test_evidence_application.py}`
- This report. Unrelated shared-worktree edits were preserved; the complete git diff
  includes earlier work and must not be attributed to this task.

## Next rollout

Versions: authority evidence `17.0.1.0.1`, payroll `17.0.4.2.3`. No new schema fields.
Deploy the tested addon code through the controlled existing-Odoo procedure and
refresh these modules' metadata on intended databases. Coordinate that with paired
app/agent rollout through `scripts/deploy.sh`, preserving production Sol and test
Luna configuration and image parity. Do not deploy only one orchestrator.

The subsequent focused replay is now complete; see the linked replay report for
its failed accounting gates and the comparison with the retained 12m38s baseline.
