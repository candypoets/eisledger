from __future__ import annotations

import hashlib
from io import BytesIO
from PIL import Image
import json
import subprocess
from pathlib import Path

from eisledger.document_extract import (
    MAX_PDF_PAGES,
    MAX_PREPARED_PAGES_PER_JOB,
    MAX_VISUAL_INPUTS_PER_JOB,
    prepare_document_inputs,
)


def attachment(workspace: Path, content: bytes, filename: str = "invoice.pdf") -> dict:
    source = workspace / "inbox" / "message" / filename
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_bytes(content)
    return {
        "filename": filename,
        "stored_path": str(source.relative_to(workspace)),
        "content_type": "application/pdf",
        "size": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
    }


def job(item: dict) -> dict:
    return {"message": {"attachments": [item]}}


class FakeDocumentTools:
    def __init__(self, pages: int = 2) -> None:
        self.pages = pages
        self.commands: list[list[str]] = []

    def __call__(
        self, command: list[str], *, timeout: int
    ) -> subprocess.CompletedProcess[str]:
        self.commands.append(command)
        if command[0] == "pdfinfo":
            output = f"Pages:           {self.pages}\nEncrypted:       no\n"
        elif command[0] == "pdftotext":
            Path(command[-1]).write_text("Invoice 2026-001\nTotal EUR 117.00\n")
            output = ""
        elif command[0] == "pdftoppm":
            Path(command[-1]).with_suffix(".jpg").write_bytes(b"\xff\xd8\xffpage")
            output = ""
        elif command[0] == "tesseract":
            output = "Invoice 2026-001\nTotal EUR 117.00\n"
        else:
            raise AssertionError(command)
        return subprocess.CompletedProcess(command, 0, stdout=output, stderr="")


def test_pdf_extraction_preserves_source_and_records_visual_inputs(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    job_dir = tmp_path / "job"
    job_dir.mkdir()
    source_bytes = b"%PDF-1.7\nsynthetic fixture"
    item = attachment(workspace, source_bytes)
    tools = FakeDocumentTools(pages=2)

    prepared = prepare_document_inputs(job(item), workspace, job_dir, runner=tools)

    assert (workspace / item["stored_path"]).read_bytes() == source_bytes
    assert len(prepared.image_paths) == 2
    assert all(path.read_bytes().startswith(b"\xff\xd8\xff") for path in prepared.image_paths)
    manifest = json.loads(prepared.manifest_path.read_text())
    record = manifest["attachments"][0]
    assert record["status"] == "processed"
    assert record["detected_content_type"] == "application/pdf"
    assert record["page_count"] == 2
    assert Path(record["embedded_text_path"]).read_text().startswith("Invoice 2026-001")
    assert len(record["ocr_text_paths"]) == 2
    assert [command[0] for command in tools.commands].count("pdftoppm") == 2
    assert [command[0] for command in tools.commands].count("tesseract") == 2


def test_pdf_over_page_limit_is_not_partially_exposed(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    job_dir = tmp_path / "job"
    job_dir.mkdir()
    item = attachment(workspace, b"%PDF-1.7\nlong fixture")
    tools = FakeDocumentTools(pages=MAX_PDF_PAGES + 1)

    prepared = prepare_document_inputs(job(item), workspace, job_dir, runner=tools)

    assert prepared.image_paths == ()
    record = json.loads(prepared.manifest_path.read_text())["attachments"][0]
    assert record["status"] == "page_limit_exceeded"
    assert "per-document limit" in record["warnings"][0]
    assert [command[0] for command in tools.commands] == ["pdfinfo"]


def test_checksum_mismatch_fails_closed_without_running_parsers(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    job_dir = tmp_path / "job"
    job_dir.mkdir()
    item = attachment(workspace, b"%PDF-1.7\nfixture")
    item["sha256"] = "0" * 64
    tools = FakeDocumentTools()

    prepared = prepare_document_inputs(job(item), workspace, job_dir, runner=tools)

    assert prepared.image_paths == ()
    record = json.loads(prepared.manifest_path.read_text())["attachments"][0]
    assert record["status"] == "error"
    assert record["warnings"] == ["attachment checksum does not match preserved metadata"]
    assert tools.commands == []


def test_png_is_ocr_processed_and_normalized_for_visual_input(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    job_dir = tmp_path / "job"
    job_dir.mkdir()
    image_bytes = BytesIO()
    Image.new("RGB", (100, 50), "white").save(image_bytes, format="PNG")
    png = image_bytes.getvalue()
    item = attachment(workspace, png, "scan.png")
    item["content_type"] = "image/png"
    tools = FakeDocumentTools()

    prepared = prepare_document_inputs(job(item), workspace, job_dir, runner=tools)

    assert len(prepared.image_paths) == 1
    record = json.loads(prepared.manifest_path.read_text())["attachments"][0]
    assert record["status"] == "processed"
    assert record["detected_content_type"] == "image/png"
    assert (record["image_width"], record["image_height"]) == (100, 50)
    assert len(record["ocr_text_paths"]) == 1
    assert [command[0] for command in tools.commands] == ["tesseract"] * 5


def test_job_visual_input_limit_fails_closed_for_later_images(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    job_dir = tmp_path / "job"
    job_dir.mkdir()
    image_bytes = BytesIO()
    Image.new("RGB", (20, 20), "white").save(image_bytes, format="PNG")
    png = image_bytes.getvalue()
    items = []
    for index in range(MAX_PREPARED_PAGES_PER_JOB + 1):
        item = attachment(workspace, png, f"scan-{index:02d}.png")
        item["content_type"] = "image/png"
        items.append(item)
    tools = FakeDocumentTools()

    prepared = prepare_document_inputs(
        {"message": {"attachments": items}}, workspace, job_dir, runner=tools
    )

    assert len(prepared.image_paths) == MAX_VISUAL_INPUTS_PER_JOB
    records = json.loads(prepared.manifest_path.read_text())["attachments"]
    assert all(record["status"] == "processed" for record in records[:-1])
    assert records[-1]["status"] == "job_page_limit_exceeded"
    assert len(tools.commands) == MAX_PREPARED_PAGES_PER_JOB * 5


def test_long_pdf_prepares_every_page_but_bounds_initial_input(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    job_dir = tmp_path / "job"
    job_dir.mkdir()
    item = attachment(workspace, b"%PDF-1.7\nlong fixture")
    tools = FakeDocumentTools(pages=55)

    prepared = prepare_document_inputs(job(item), workspace, job_dir, runner=tools)

    record = json.loads(prepared.manifest_path.read_text())["attachments"][0]
    assert record["status"] == "processed"
    assert len(record["page_images"]) == 55
    assert len(record["ocr_text_paths"]) == 55
    assert len(prepared.image_paths) == MAX_VISUAL_INPUTS_PER_JOB
    assert len(record["deferred_image_paths"]) == 55 - MAX_VISUAL_INPUTS_PER_JOB
    assert record["deferred_image_paths"][-1].endswith("page-0055.jpg")
    assert all(len(batch) <= 8 for batch in record["visual_batches"])
    assert sum(record["visual_batches"], []) == record["page_images"]
    assert record["visual_review_status"] == "not_reviewed"


def test_tax_package_prepares_later_attachments_after_initial_image_cap(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    job_dir = tmp_path / "job"
    job_dir.mkdir()
    items = [attachment(workspace, b"%PDF-1.7\nfixture", f"tax-{i}.pdf") for i in range(3)]
    prepared = prepare_document_inputs(
        {"message": {"attachments": items}}, workspace, job_dir,
        runner=FakeDocumentTools(pages=25),
    )
    records = json.loads(prepared.manifest_path.read_text())["attachments"]
    assert all(record["status"] == "processed" for record in records)
    assert sum(len(record["page_images"]) for record in records) == 75
    assert len(prepared.image_paths) == MAX_VISUAL_INPUTS_PER_JOB
    assert len(records[-1]["deferred_image_paths"]) == 25


def test_late_render_failure_never_claims_complete_document(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    job_dir = tmp_path / "job"
    job_dir.mkdir()
    item = attachment(workspace, b"%PDF-1.7\nfixture")
    tools = FakeDocumentTools(pages=40)

    def fail_page(command, *, timeout):
        if command[0] == "pdftoppm" and command[2] == "39":
            return subprocess.CompletedProcess(command, 1, stdout="", stderr="failed")
        return tools(command, timeout=timeout)

    prepared = prepare_document_inputs(job(item), workspace, job_dir, runner=fail_page)
    record = json.loads(prepared.manifest_path.read_text())["attachments"][0]
    assert record["status"] == "partial"
    assert len(record["page_images"]) == 39
    assert any("Page 39 could not be rendered" in warning for warning in record["warnings"])
    assert record["deferred_image_paths"][-1].endswith("page-0040.jpg")


def test_csv_preserves_all_rows_without_visual_tools(tmp_path: Path) -> None:
    workspace, job_dir = tmp_path / 'workspace', tmp_path / 'job'
    job_dir.mkdir()
    raw = b'\xef\xbb\xbfdate,reference,amount\r\n2025-01-02,Invoice A,117.00\r\n2025-01-03,Fee,-2.00\r\n'
    item = attachment(workspace, raw, 'bank.csv')
    item['content_type'] = 'text/csv'
    tools = FakeDocumentTools()
    result = prepare_document_inputs(job(item), workspace, job_dir, runner=tools)
    record = json.loads(result.manifest_path.read_text())['attachments'][0]
    assert record['status'] == 'processed'
    assert Path(record['embedded_text_path']).read_bytes() == raw[3:]
    assert (workspace / item['stored_path']).read_bytes() == raw
    assert not tools.commands and not result.image_paths
    assert record['page_count'] == 0
    assert record['visual_review_status'] == 'not_applicable'


def test_csv_rejects_binary_and_unknown_encoding(tmp_path: Path) -> None:
    for index, raw in enumerate([b'date,amount\n\x00,2', b'date,amount\n\xff,2']):
        workspace, job_dir = tmp_path / f'workspace{index}', tmp_path / f'job{index}'
        job_dir.mkdir()
        item = attachment(workspace, raw, 'bank.csv')
        item['content_type'] = 'text/csv'
        result = prepare_document_inputs(job(item), workspace, job_dir, runner=FakeDocumentTools())
        record = json.loads(result.manifest_path.read_text())['attachments'][0]
        assert record['status'] == 'error'
        assert record['embedded_text_path'] is None


def test_csv_manifest_is_accepted_by_actual_js_intake(tmp_path: Path) -> None:
    workspace, job_dir = tmp_path / 'workspace', tmp_path / 'job'
    job_dir.mkdir()
    item = attachment(workspace, b'date,reference,amount\n2025-01-02,INV-1,117.00\n', 'bank.csv')
    item['content_type'] = 'text/csv'
    inbound = {'id':'csv-handoff','message':{'external_message_id':'<csv-handoff@test.invalid>','attachments':[item]}}
    prepare_document_inputs(inbound, workspace, job_dir, runner=FakeDocumentTools())
    module = Path(__file__).resolve().parents[1] / 'packages/tenant-workflows/document_manifest.mjs'
    script = "const {documentsFromManifest}=await import(process.argv[1]); const docs=documentsFromManifest(JSON.parse(process.argv[2])); process.stdout.write(JSON.stringify(docs));"
    result = subprocess.run(['node','--experimental-sqlite','--input-type=module','-e',script,module.as_uri(),json.dumps({'job':inbound,'workspace':str(workspace),'jobDirectory':str(job_dir)})],capture_output=True,text=True,check=True)
    documents = json.loads(result.stdout)
    assert len(documents) == 1
    assert documents[0]['status'] == 'processed'
    assert documents[0]['warnings'] == []
    assert documents[0]['text'] == 'date,reference,amount\n2025-01-02,INV-1,117.00\n'
    assert documents[0]['extractionContext']['visualReviewStatus'] == 'not_applicable'


def test_manifest_retains_all_pages_for_retry_after_original_job_is_removed(tmp_path: Path) -> None:
    import shutil

    workspace, job_dir = tmp_path / 'workspace', tmp_path / 'job'
    job_dir.mkdir()
    item = attachment(workspace, b'%PDF-1.7\nretained page fixture')
    inbound = {'id': 'pages', 'message': {'external_message_id': '<pages@test.invalid>', 'attachments': [item]}}
    prepare_document_inputs(inbound, workspace, job_dir, runner=FakeDocumentTools(pages=2))
    root = Path(__file__).resolve().parents[1] / 'packages/tenant-workflows'
    script = "const {documentsFromManifest}=await import(process.argv[1]); process.stdout.write(JSON.stringify(documentsFromManifest(JSON.parse(process.argv[2]))[0].extractionContext));"
    result = subprocess.run(['node', '--experimental-sqlite', '--input-type=module', '-e', script, (root / 'document_manifest.mjs').as_uri(), json.dumps({'job': inbound, 'workspace': str(workspace), 'jobDirectory': str(job_dir)})], capture_output=True, text=True, check=True)
    extraction = json.loads(result.stdout)
    shutil.rmtree(job_dir)
    invocation = tmp_path / 'invocation'
    invocation.mkdir()
    script = "const {prepareInvoicePages}=await import(process.argv[1]); process.stdout.write(JSON.stringify(prepareInvoicePages({extraction:JSON.parse(process.argv[2])},process.argv[3])));"
    result = subprocess.run(['node', '--input-type=module', '-e', script, (root / 'invoice_pages.mjs').as_uri(), json.dumps(extraction), str(invocation)], capture_output=True, text=True, check=True)
    pages = json.loads(result.stdout)
    assert [p['page'] for p in pages] == [1, 2]
    assert all(Path(p['path']).suffix == '.jpg' for p in pages)
    assert all(Path(p['path']).read_bytes() == b'\xff\xd8\xffpage' for p in pages)
