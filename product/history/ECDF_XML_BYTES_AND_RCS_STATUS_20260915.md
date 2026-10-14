# Exact XML bytes and annual TVA RCS status — source freeze 2026-09-15

Implemented the two user-authorized findings from retained run
`086ac0a4b952ba4ec6b84cb3`. No old artifacts were changed. No deployment, external
submission, accounting replay or model switch performed by Odoo specialist.

## Exact immutable XML export

New tenant-bound command:

```text
eisledger-odoo export-xml VERSION_ID /workspace/reports/annual_accounts/2025/accounts-exact.xml
```

Applies to any `ecdf.filing.version` (monthly/quarterly/annual TVA and annual accounts).
The CLI reads only the selected immutable XML content and stored SHA-256, encodes
UTF-8 exactly, verifies the digest, and writes binary bytes with no appended newline,
trimming or reserialization. It refuses an existing destination including a symlink,
creates mode0600 files, and returns metadata `{path,bytes,sha256,odoo_model,odoo_id}`.
The JSON metadata printed by the command is not the XML document. A pre-existing
trailing newline in immutable content is preserved rather than removed.

A stored-hash mismatch stops before creating the destination. Generic `call` remains
a JSON RPC interface; extracting XML through echo/print/jq-r is not the supported
artifact export path. Module-owned annual TVA and annual-accounts knowledge now
instructs the agent to use this exact-byte command and preserve prior files under
their original paths. Old run's 5123-byte download is not rewritten to match its
5122-byte Odoo source.

## Verified 2025 annual TVA semantics

Official 2025 TVA_DECA model1 version2025M1V002, page11/13, section **F. Comptes annuels**:
“Dépôt effectué au Registre de Commerce et des Sociétés (RCS)”; oui=998, non=999.
The older 2020 section lettering must not be carried over as the 2025 section label.

Source retrieved 2026-09-15:
https://ecdf.b2g.etat.lu/ecdf/formdocs/2025/TVA_DECA/2025M1V002/TVA_DECA_FORMSTATIC_FR_2025_2025M1V002.pdf
SHA-256 `d36761a8513338babf0664c4a3ec05d56c6470f95d4d97b032dc2296b02ce1b5`.
The repository's pinned `TVA_DECA-2025.fieldlist` independently gives the same
completed-deposit wording and yes/no mapping. The public PDF was fetched directly
from the official site when the browser tool could not open its link.

This asks about an actual deposit already performed for the relevant year. It does
not ask whether accounts will accompany the TVA return, whether to file later, or
whether the client elects a filing workflow. Preparing annual accounts does not
establish that a deposit occurred.

New named operation on `lu.annual.vat.declaration`:

```text
action_set_rcs_deposit_status(deposited, reference, sha256)
```

The boolean must be explicit: true maps to `{998:1,999:0}`, false to `{998:0,999:1}`.
Unknown, numeric pseudo-booleans and missing evidence are rejected. The method
preserves other choices, records source reference/hash/year/fact, and uses existing
input-change invalidation. Exact retries do not append duplicate evidence. A later
changed status retains the previous source observation and updates current inputs;
historical versions remain immutable. It applies only to standard TVA_DECA.

The synthetic fixture's explicit statement that no previous 2025 filing exists is
sufficient evidence for false/999; use its retained source/hash without asking again.
An absent receipt by itself does not prove no filing. For a genuinely unknown fact,
ask plainly whether that year's annual accounts have already been filed with the
Luxembourg company register. Never ask clients to choose numeric field codes.
Service errors and installed annual-vat knowledge now describe this factual question.
No blanket default999 was introduced.

## Tests and changed files

223 host tests passed:
`tests/test_odoo_cli.py tests/test_ecdf_generators.py tests/test_accounting_knowledge.py`.
Coverage: exact UTF-8 XML with/without pre-existing newline, stored digest/byte count,
exclusive no-overwrite, bad-digest refusal, CLI output metadata, yes/no2025 XML choices,
unknown rejection, official pinned field labels, knowledge discovery. Compile and
scoped diff checks passed.

Native tests prepared/imported, **unrun at this freeze**:
- `/l10n_lu_ecdf_base:TestImmutableXmlPdfDigest` renders cached PDF, extracts its
  printed XML SHA with pdftotext, checks cached XML/PDF hashes and repeat PDF bytes.
  It explicitly skips if pdftotext is unavailable; a skip is not a PDF validation pass.
- `/l10n_lu_ecdf:TestAnnualDepositStatus` checks unknown remains unset, evidence
  requirements, fixture-supported no, idempotent retry and later evidenced yes.

Changed: `src/eisledger/odoo_cli.py`; new `tests/test_odoo_cli.py`; generator tests;
TVA `services/annual_tva.py`, `models/annual_vat.py`, `knowledge/annual-tva-preparation.md`,
knowledge index and new annual-deposit ORM test/import; base localization knowledge
and new XML/PDF digest ORM test/import; base/TVA manifests. CLI ownership was
confirmed by coordinator before editing. Unrelated dirty work preserved; no commit.

## Handoff / rollout

Frozen source versions: base **17.0.6.0.3**, TVA **17.0.10.0.3**. No new database fields;
base/TVA managed updates refresh matching version/knowledge. Annual-accounts source
unchanged in this increment. Deploy matching agent image for the new CLI plus serving
addons/bootstrap through Trust/coordinator's paired scripts/deploy.sh workflow.
Run native tests only in the nominated dedicated synthetic DB on existing Odoo.
Then real smoke must export to a NEW path via export-xml and compare downloaded bytes,
immutable Odoo XML SHA and PDF-printed XML SHA. Do not repair the old retained evidence.

Trust owns requested next full replay and verifying gpt-5.3-codex-spark availability.
No native, deployment, paid replay or authority-success claim is made from host tests.
The previously observed year-end PDF simulation-label finding is not changed by these
two scoped fixes.

## Trust native verification

The first run skipped the PDF check because the serving image has no `pdftotext`.
A disposable non-serving maintenance image added Poppler without changing the
serving image. This exposed Odoo's test-mode HTML fallback: the test needed
`force_report_rendering=True`. The narrow test fix also asserts the PDF signature
and reports bounded extraction diagnostics.

Final exact-target run on `acct_tnt_918eb7909be9c169c76e`: **2 tests passed,
0 failures, 0 errors, no skips**. Private evidence:
`/srv/eisledger-test-library/accounting/runs/allocator-orm-e07e87645007bdbb5b1e/`.
Ordinary host suite: **945 passed**. No paid jobs were run for these checks.

Post-deployment smoke is manually gated and preserves all old exports:

```sh
EISLEDGER_RUN_EXACT_XML_SMOKE=tnt_918eb7909be9c169c76e \
  .venv/bin/python acceptance/ecdf_exact_bytes_smoke.py
```

It invokes the deployed CLI against the dedicated synthetic tenant's retained
version 8, exports to a cryptographically unique new directory, verifies exact
stored XML bytes, command metadata and the PDF-printed hash, and tests existing
file/symlink refusal. It does not run the accounting agent or submit anything.

## Controlled deployment and real smoke completed

2026-09-15: 31 existing Odoo databases passed the controlled upgrade with unchanged
accounting fingerprints and inventory. Verified database/addon/config backups and
a consistent allocator SQLite backup are retained privately at
`/root/odoo-docker/backups/shared-upgrade-0a3ec4a299d0000ea15d141f`.
Only the existing serving Odoo was restarted. Paired deployment through
`sh scripts/deploy.sh` passed all image-parity checks; public vault health was 200.
The deployed agent CLI source hash matches the frozen implementation.

Actual deployed `export-xml` smoke passed against synthetic version 8:
4194 bytes; XML SHA-256
`ba2e0a8c034ab19ee36108b6699127bd27f09a0fc8abe61d029b9fec4b993ed6`
matches command metadata, immutable stored XML bytes, and the PDF-printed XML SHA.
Existing destination and symlink writes were refused. No old artifact was changed;
the earlier annual XML's mismatched export is explicitly retained unchanged.
Redacted report:
`/srv/eisledger-test-library/accounting/runs/exact-xml-061582777d18a983a132cfec/report.json`.
No paid job, model change, filing or payment was performed in this verification.
