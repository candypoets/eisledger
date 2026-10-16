"""The runner only inventories received originals; it never extracts or renders them."""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from eisledger.source_inventory import record_source_inventory


def attachment(workspace: Path, content: bytes, filename: str = "invoice.pdf",
               content_type: str = "application/pdf") -> dict:
    source = workspace / "inbox" / "message" / filename
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_bytes(content)
    return {
        "filename": filename,
        "stored_path": str(source.relative_to(workspace)),
        "content_type": content_type,
        "size": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
    }


def job(*items: dict) -> dict:
    return {"message": {"attachments": list(items)}}


class FakeTools:
    def __init__(self, stdout: str = "Pages:           3\nEncrypted:       no\n") -> None:
        self.stdout = stdout
        self.commands: list[list[str]] = []

    def __call__(self, command: list[str], *, timeout: int) -> subprocess.CompletedProcess[str]:
        self.commands.append(command)
        if command[0] != "pdfinfo":
            raise AssertionError(f"Inventory must not extract or render: {command}")
        return subprocess.CompletedProcess(command, 0, stdout=self.stdout, stderr="")


def inventory(tmp_path: Path, *items: dict, tools: FakeTools | None = None) -> tuple[dict, FakeTools]:
    job_dir = tmp_path / "job"
    job_dir.mkdir(exist_ok=True)
    tools = tools or FakeTools()
    result = record_source_inventory(job(*items), tmp_path / "workspace", job_dir, runner=tools)
    assert result.manifest_path == job_dir / "document-extraction.json"
    manifest = json.loads(result.manifest_path.read_text())
    assert manifest["version"] == 3
    assert not (job_dir / "document-extraction").exists()
    return manifest, tools


def test_pdf_records_identity_and_page_count_with_pdfinfo_only(tmp_path: Path) -> None:
    content = b"%PDF-1.7\nsynthetic fixture"
    item = attachment(tmp_path / "workspace", content)
    manifest, tools = inventory(tmp_path, item)
    row, = manifest["attachments"]
    assert row == {
        "filename": "invoice.pdf", "source_path": item["stored_path"],
        "declared_content_type": "application/pdf", "detected_content_type": "application/pdf",
        "sha256": item["sha256"], "size": len(content), "status": "available",
        "page_count": 3, "warnings": [],
    }
    assert [command[0] for command in tools.commands] == ["pdfinfo"]
    assert (tmp_path / "workspace" / item["stored_path"]).read_bytes() == content


def test_encrypted_pdf_and_missing_page_count_are_warnings_not_guesses(tmp_path: Path) -> None:
    item = attachment(tmp_path / "workspace", b"%PDF-1.7\nlocked")
    manifest, _ = inventory(tmp_path, item, tools=FakeTools("Pages: 2\nEncrypted: yes (print:no)\n"))
    row, = manifest["attachments"]
    assert row["status"] == "available" and row["page_count"] == 2 and "encrypted" in row["warnings"][0]
    manifest, _ = inventory(tmp_path, item, tools=FakeTools("Producer: synthetic\n"))
    row, = manifest["attachments"]
    assert row["status"] == "available" and row["page_count"] is None and row["warnings"]


@pytest.mark.parametrize("content,filename,detected", [
    (b"\xff\xd8\xff\xe0synthetic jpeg", "receipt.jpg", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\nsynthetic png", "receipt.png", "image/png"),
])
def test_images_have_one_page_and_invoke_no_tool(tmp_path: Path, content: bytes, filename: str, detected: str) -> None:
    item = attachment(tmp_path / "workspace", content, filename, detected)
    manifest, tools = inventory(tmp_path, item)
    row, = manifest["attachments"]
    assert row["status"] == "available" and row["detected_content_type"] == detected
    assert row["page_count"] == 1 and row["warnings"] == []
    assert tools.commands == []


def test_archives_and_unknown_formats_stay_available_for_direct_inspection(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    archive = attachment(workspace, b"PK\x03\x04synthetic zip", "bundle.zip", "application/zip")
    unknown = attachment(workspace, b"\x00\x01synthetic binary", "export.bin", "application/octet-stream")
    manifest, tools = inventory(tmp_path, archive, unknown)
    zipped, other = manifest["attachments"]
    assert zipped["status"] == "available" and zipped["detected_content_type"] == "application/zip"
    assert zipped["page_count"] is None
    assert other["status"] == "available" and other["detected_content_type"] is None
    assert other["page_count"] is None and "Unrecognized format" in other["warnings"][0]
    assert tools.commands == []


@pytest.mark.parametrize("field,value", [("sha256", "0" * 64), ("size", 1)])
def test_checksum_or_size_mismatch_is_an_error_without_tools(tmp_path: Path, field: str, value) -> None:
    item = attachment(tmp_path / "workspace", b"%PDF-1.7\nsynthetic fixture")
    item[field] = value
    manifest, tools = inventory(tmp_path, item)
    row, = manifest["attachments"]
    assert row["status"] == "error" and row["page_count"] is None
    assert field.replace("sha256", "checksum") in row["warnings"][0]
    assert tools.commands == []


def test_source_outside_inbox_is_an_error(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    outside = workspace / "internal" / "invoice.pdf"
    outside.parent.mkdir(parents=True)
    content = b"%PDF-1.7\nnot received"
    outside.write_bytes(content)
    item = {"filename": "invoice.pdf", "stored_path": "internal/invoice.pdf", "content_type": "application/pdf",
            "size": len(content), "sha256": hashlib.sha256(content).hexdigest()}
    escaped = dict(item, stored_path="../escaped.pdf")
    (tmp_path / "escaped.pdf").write_bytes(content)
    manifest, tools = inventory(tmp_path, item, escaped)
    assert [row["status"] for row in manifest["attachments"]] == ["error", "error"]
    assert "outside the inbox" in manifest["attachments"][0]["warnings"][0]
    assert "escapes the workspace" in manifest["attachments"][1]["warnings"][0]
    assert tools.commands == []
