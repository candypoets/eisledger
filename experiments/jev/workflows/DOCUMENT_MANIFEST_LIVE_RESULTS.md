# Real extraction and Jev probe — 2026-09-18

Executed with **real Poppler 22.12.0, Tesseract 5.3.0 and native Jev 1.13.0**.
No OCR runner or model response was mocked. Tesseract used the retained local
binary and eng/fra/deu/ltz language data. No Odoo operation or outbound email ran.

Four synthetic, clean documents contain the same bank statement: a PDF with
embedded text, a JPEG, a PNG, and an image-only PDF. This is an integration
probe, not a representative document-accuracy evaluation or four independent
accounting scenarios.

## Observations

The first run successfully extracted/OCRed all sources but made only three Jev
requests: the image-only PDF's normal missing-embedded-text warning incorrectly
blocked classification despite complete OCR. That run is retained unchanged in
`experiments/jev/runs/document-manifest-live-01`.

The adapter now records complete OCR fallback coverage. The classifier permits
the specific embedded-text-unavailable warning when every page has OCR and an
image, while retaining the warning and the visual-review requirement. Other
warnings and partial extraction still block classification.

The second run made four real requests:

| Source | Classification input | Jev category | Tenant probability / confidence | Final readiness |
| --- | --- | --- | --- | --- |
| Embedded PDF | Embedded text | bank_statements | .70 / .55 | needs_review |
| JPEG | Tesseract OCR | bank_statements | .71 / .57 | needs_review |
| PNG | Tesseract OCR | bank_statements | .63 / .44 | needs_review |
| Image-only PDF | Tesseract OCR | bank_statements | .66 / .49 | needs_review |

Category probability/confidence was 1.0/1.0 for each source. None passed the
separate .90 probability/.80 confidence tenant-relationship gate. Thresholds
were not relaxed. This establishes working extraction, classification transport,
persistence and publication, not reliable automatic tenant matching.

The actual Vault discovery code found all four archived documents under
`archive/needs_review/undated`. Each archived file matched the original bytes and
SHA-256. Original inbox files, OCR/page-image provenance, model request/response
audits, SQLite state and assessment are retained under
`experiments/jev/runs/document-manifest-live-02`.

The second run reserved an estimated $0.001575336 for four calls. Native TypeSafe
does not return billed cost; this is not a billing claim. The first run used
three additional real calls. Neither run had an automatic retry.

## Reproduce

Use a new output directory. The generation/extraction command uses system Python
with Pillow, the normal `prepare_document_inputs()` implementation and real
executables, then invokes the native Jev manifest runner. It requires the existing
private Jev credential configuration.

```sh
PYTHONPATH=src python3 experiments/jev/workflows/document_manifest_live.py --out experiments/jev/runs/document-manifest-live-NEW
```

Assess with a Python environment containing Eisledger's application dependencies:

```sh
PYTHONPATH=src python experiments/jev/workflows/document_manifest_assess.py experiments/jev/runs/document-manifest-live-NEW
```

The assessor checks all four real responses, OCR source text, persisted outputs,
archive integrity and actual Vault discovery. It makes no further model calls.
