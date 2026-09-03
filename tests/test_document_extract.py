from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

from eisledger.document_extract import (
    MAX_PDF_PAGES,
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
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 8 + (100).to_bytes(4, "big") + (
        50
    ).to_bytes(4, "big") + b"fixture"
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
    assert [command[0] for command in tools.commands] == ["tesseract"]


def test_job_visual_input_limit_fails_closed_for_later_images(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    job_dir = tmp_path / "job"
    job_dir.mkdir()
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 8 + (20).to_bytes(4, "big") + (
        20
    ).to_bytes(4, "big") + b"fixture"
    items = []
    for index in range(MAX_VISUAL_INPUTS_PER_JOB + 1):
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
    assert len(tools.commands) == MAX_VISUAL_INPUTS_PER_JOB
