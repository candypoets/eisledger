# Persistent document intake experiment

This is the first opt-in slice of the proposed Jev-led tenant workflow. It does
not change incoming mail routing, deployed tenants, Codex instructions, or Odoo.
The existing experimental workflows and any pre-existing worktree edits remain
in place.

`document_intake.mjs` registers one document occurrence and its immutable
extraction in the tenant-local workflow registry, then runs three named nodes:

1. `document.classification`: verify the original hash; ask Jev for archive
   category, tenant relationship, and textual completeness. Persist the full
   request, answer, source linkage, and decision. Missing confidence, partial or
   warned extraction, oversized input and OCR-only evidence remain review work.
2. `document.archive`: copy exact source bytes to the canonical category-first
   archive. Unknown fiscal years use `undated`; payroll includes the additional
   `undated` period directory. Definitely unrelated evidence stays in the inbox.
3. `document.readiness`: expose unresolved review work or the as-yet-unimplemented
   fiscal-period resolution dependency. No condition in this slice automatically
   becomes a client-document request. Completing classification is not completing
   accounting or visually verifying the original.

The document occurrence ID comes from Message-ID and preserved source path. It
is not a transaction identity. Re-registering identical evidence does not create
another extraction. Changed extraction creates a new version and invalidates
prior conclusions. The caller must retain the existing tenant job lock around
registration and execution; the runtime also serializes workflow execution.

The file publisher has a private immutable publication intent under
`internal/evidence/publications/`, uses an atomic no-replace link, and verifies
the original and destination hashes. Replay recovers an already-published file.
A changed category after publication stops for review rather than silently
moving/deleting evidence or leaving another classified copy. A future explicit
refiling operation is needed for reviewed corrections. This is separate from
the registry's native-effect protocol, which correctly requires real scoped
Odoo record identities.

The hosting orchestrator must call its existing `prepare_vault_view()` and Vault
refresh after publication. The offline Python integration test calls the actual
Vault document discovery and confirms the source appears while internal state
and inbox originals do not. No new Vault document tree is introduced.

## Run

From the repository root, Node 22.12+:

```sh
node --experimental-sqlite --test experiments/jev/workflows/document_intake.test.mjs
node --experimental-sqlite experiments/jev/workflows/document_intake_demo.mjs
```

The demo creates a new temporary synthetic tenant workspace and prints its
location and persisted states. Its default judge is a deterministic test double.
To use the existing Jev credential adapter for one real request:

```sh
node --experimental-sqlite experiments/jev/workflows/document_intake_demo.mjs --live
```

`--out NEW_DIRECTORY` retains the demonstration under an explicitly chosen new
directory. Live mode makes at most one model request with a conservative $0.01
reservation ceiling; it never calls Odoo or sends email. Reservations are not
provider-reported billed cost. The .90 selected probability / .80 confidence
thresholds are exploratory, not calibrated accounting assurance.

## First real-model observation

On 2026-09-18, one synthetic CSV statement was evaluated by `jev-1.13.0`.
It selected `bank_statements` with probability .92 / confidence .91, and
`single` with probability .98 / confidence .97. Tenant relationship was less
certain: `tenant` probability .63 / confidence .45. The workflow therefore
published under `archive/needs_review/undated/` and persisted
`uncertain_classification`, without making a client request. One source does
not establish classification accuracy. No thresholds were relaxed to accept it.

## Next integration boundaries

- Connect the manifest runner to the tenant's selected orchestration mode;
  the manifest adapter described below already consumes actual extraction output.
- Resolve fiscal period from supported evidence and the company's actual
  fiscal-year definition; implement reviewed reclassification/refiling.
- Decompose bundles and handle visual-review requirements.
- Link classified documents to persistent economic cases and wake dependencies.
- Add semantic email routing, engine-owned accounting results and the final
  correspondence snapshot, then replace Codex's accounting instructions.

Until those boundaries are wired, do not enable this as the production tenant
runner or claim a completed email-to-accounting integration.

## Existing extraction manifest connection

`document_manifest.mjs` now connects `prepare_document_inputs()` output to
`runManifestIntake({registry, jobPath, workspace, company, ask})`. It reads the
version-2 `document-extraction.json` beside the trusted job file, binds every
record to inbound attachment metadata and verifies the preserved original's
hash and size. Missing/duplicate sources and tenant mismatches are rejected
before classification. Extraction artifacts must be regular, non-symlink files
inside this job's `document-extraction/` directory. `/run/job/document-extraction/`
paths from the container are remapped only to that directory.

Embedded text is preferred when nonempty. Otherwise OCR pages are joined in
manifest order with explicit page boundaries. Both complete text views, their
hashes, image paths/hashes, extraction warnings, page count, and the outstanding
visual-review status remain in immutable provenance. No image bytes are sent
to Jev. OCR-only cases still require visual review; incomplete or warned
extractions remain review work without a model call, except that the normal
missing-embedded-text warning permits provisional classification when every
page has an image and nonempty OCR. The original warning is retained.
This connection does not
add a vision model or claim text classification visually verifies a PDF.

To run existing prepared job evidence with real Jev, create a trusted local
configuration (never accept this file from an email):

```json
{
  "jobPath": "/durable/jobs/job_example/job.json",
  "workspace": "/durable/tenants/opaque_id/workspace",
  "identity": {
    "tenantId": "opaque_id",
    "ledgerId": "actual-durable-ledger-incarnation",
    "companyId": 1
  },
  "company": {"name": "Evidence-backed tenant company name"},
  "maxCalls": 32,
  "maxReserved": 0.05
}
```

```sh
node --experimental-sqlite experiments/jev/workflows/document_manifest_run.mjs /path/to/trusted-config.json
```

Supply actual tenant/ledger identity and retained company context, not the
example values. The runner uses the canonical tenant registry and stores a new
private Jev audit/result under `internal/jev/manifest-*`. Run under the host's
tenant job exclusivity, then apply `prepare_vault_view()` and refresh the Vault.
It does not send email or run accounting operations. Python integration tests
exercise the real extraction wrapper with fake external document tools and a
fake Jev transport, including PDFs, PNG OCR, warning propagation, container path
mapping, unchanged replay, source/tenant mismatch, and Vault discovery.

The separate [real-tool and real-Jev probe](DOCUMENT_MANIFEST_LIVE_RESULTS.md)
has now been executed against text PDF, image-only PDF, PNG and JPEG fixtures.
Its retained results distinguish successful integration from unresolved tenant
relationship classification.
