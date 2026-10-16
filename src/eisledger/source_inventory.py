"""Hash-verified inventory of the job's attachments, recorded before the agent starts.

Nothing is read, extracted, OCR'd or rendered on the agent's behalf: the agent
opens every original itself (images directly; PDFs rendered or read on demand).
The inventory only fixes each source's identity (ordinal, path, SHA-256) so
later commands can bind ledger work to exactly the bytes that were received.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable


TOOL_TIMEOUT_SECONDS = 20
SIGNATURES = (
    (b"%PDF-", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"RIFF", "image/webp"),
    (b"GIF8", "image/gif"),
    (b"PK\x03\x04", "application/zip"),
)
TEXT_SUFFIXES = {".txt", ".csv", ".tsv", ".xml", ".json"}


class SourceInventoryError(RuntimeError):
    pass


@dataclass(frozen=True)
class SourceInventory:
    manifest_path: Path


ToolRunner = Callable[..., subprocess.CompletedProcess[str]]


def _default_runner(command: list[str], *, timeout: int = TOOL_TIMEOUT_SECONDS) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=timeout, check=False)
    except FileNotFoundError as exc:
        raise SourceInventoryError(f"required tool is unavailable: {command[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise SourceInventoryError(f"tool timed out: {command[0]}") from exc


def _contained_source(workspace: Path, stored_path: Any) -> Path:
    if not isinstance(stored_path, str) or not stored_path:
        raise SourceInventoryError("attachment has no stored path")
    workspace = workspace.resolve()
    source = (workspace / stored_path).resolve(strict=True)
    try:
        relative = source.relative_to(workspace)
    except ValueError as exc:
        raise SourceInventoryError("attachment path escapes the workspace") from exc
    if not relative.parts or relative.parts[0] != "inbox" or not source.is_file():
        raise SourceInventoryError("attachment path is outside the inbox")
    return source


def _verified_source(workspace: Path, attachment: dict[str, Any]) -> Path:
    source = _contained_source(workspace, attachment.get("stored_path"))
    content = source.read_bytes()
    if attachment.get("sha256") != hashlib.sha256(content).hexdigest():
        raise SourceInventoryError("attachment checksum does not match preserved metadata")
    if attachment.get("size") != len(content):
        raise SourceInventoryError("attachment size does not match preserved metadata")
    return source


def _detected_type(source: Path) -> str | None:
    with source.open("rb") as handle:
        head = handle.read(12)
    for signature, content_type in SIGNATURES:
        if head.startswith(signature):
            if content_type == "image/webp" and head[8:12] != b"WEBP":
                return None
            return content_type
    return None


def _pdf_page_count(runner: ToolRunner, source: Path) -> tuple[int | None, list[str]]:
    """Page count bounds reviewed_pages; it is metadata, not content."""
    try:
        completed = runner(["pdfinfo", str(source)], timeout=TOOL_TIMEOUT_SECONDS)
    except SourceInventoryError:
        completed = None
    match = completed and re.search(r"(?mi)^Pages:\s+(\d+)\s*$", completed.stdout or "")
    if not match or completed.returncode != 0:
        return None, ["PDF page count is unavailable; open the original to establish it."]
    warnings = []
    if re.search(r"(?mi)^Encrypted:\s+yes\b", completed.stdout):
        warnings.append("The PDF is encrypted; it may not open without a password.")
    return int(match.group(1)), warnings


def record_source_inventory(
    job: dict[str, Any],
    workspace: Path,
    job_dir: Path,
    *,
    runner: ToolRunner = _default_runner,
) -> SourceInventory:
    records: list[dict[str, Any]] = []
    for attachment in job.get("message", {}).get("attachments", []):
        record: dict[str, Any] = {
            "filename": attachment.get("filename"),
            "source_path": attachment.get("stored_path"),
            "declared_content_type": attachment.get("content_type"),
            "detected_content_type": None,
            "sha256": attachment.get("sha256"),
            "size": attachment.get("size"),
            "status": "error",
            "page_count": None,
            "warnings": [],
        }
        try:
            source = _verified_source(workspace, attachment)
            detected = _detected_type(source)
            if detected is None and source.suffix.lower() in TEXT_SUFFIXES:
                detected = "text/plain"
            record["detected_content_type"] = detected
            if detected == "application/pdf":
                record["page_count"], record["warnings"] = _pdf_page_count(runner, source)
            elif detected and detected.startswith("image/"):
                record["page_count"] = 1
            elif detected is None:
                record["warnings"].append("Unrecognized format; inspect the original with the tools available.")
            record["status"] = "available"
        except (SourceInventoryError, OSError, ValueError) as exc:
            record["warnings"] = [str(exc)]
        records.append(record)

    manifest_path = job_dir / "document-extraction.json"
    manifest = {
        "version": 3,
        "meaning": "Hash-verified received originals. Nothing was extracted, OCR'd or rendered; read each original directly.",
        "attachments": records,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return SourceInventory(manifest_path)
