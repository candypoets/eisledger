from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from PIL import Image, ImageOps


MAX_PDF_PAGES = 200
MAX_PREPARED_PAGES_PER_JOB = 200
VISUAL_BATCH_SIZE = 8
MAX_EXTRACTED_TEXT_BYTES = 4 * 1024 * 1024
MAX_OCR_TEXT_BYTES = 2 * 1024 * 1024
MAX_RENDERED_PAGE_BYTES = 8 * 1024 * 1024
MAX_RENDERED_JOB_BYTES = 64 * 1024 * 1024
MAX_VISUAL_INPUTS_PER_JOB = 32
MAX_IMAGE_DIMENSION = 12_000
MAX_IMAGE_PIXELS = 40_000_000
TOOL_TIMEOUT_SECONDS = 20
PDF_SIGNATURE = b"%PDF-"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
JPEG_SIGNATURE = b"\xff\xd8\xff"
OCR_LANGUAGES = "eng+fra+deu+ltz"


class DocumentToolError(RuntimeError):
    pass


@dataclass(frozen=True)
class DocumentInputs:
    manifest_path: Path
    image_paths: tuple[Path, ...]


ToolRunner = Callable[..., subprocess.CompletedProcess[str]]


def _default_runner(
    command: list[str], *, timeout: int = TOOL_TIMEOUT_SECONDS
) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            command,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise DocumentToolError(f"required tool is unavailable: {command[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise DocumentToolError(f"document tool timed out: {command[0]}") from exc


def _run_checked(
    runner: ToolRunner,
    command: list[str],
    *,
    timeout: int = TOOL_TIMEOUT_SECONDS,
) -> subprocess.CompletedProcess[str]:
    completed = runner(command, timeout=timeout)
    if completed.returncode != 0:
        raise DocumentToolError(f"document tool failed: {command[0]}")
    return completed


def _contained_source(workspace: Path, stored_path: Any) -> Path:
    if not isinstance(stored_path, str) or not stored_path:
        raise DocumentToolError("attachment has no stored path")
    workspace = workspace.resolve()
    source = (workspace / stored_path).resolve(strict=True)
    try:
        relative = source.relative_to(workspace)
    except ValueError as exc:
        raise DocumentToolError("attachment path escapes the workspace") from exc
    if not relative.parts or relative.parts[0] != "inbox" or not source.is_file():
        raise DocumentToolError("attachment path is outside the inbox")
    return source


def _verified_source(workspace: Path, attachment: dict[str, Any]) -> tuple[Path, str]:
    source = _contained_source(workspace, attachment.get("stored_path"))
    content = source.read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    expected_digest = attachment.get("sha256")
    if not isinstance(expected_digest, str) or digest != expected_digest:
        raise DocumentToolError("attachment checksum does not match preserved metadata")
    expected_size = attachment.get("size")
    if not isinstance(expected_size, int) or expected_size != len(content):
        raise DocumentToolError("attachment size does not match preserved metadata")
    return source, digest


def _detected_type(source: Path) -> str | None:
    with source.open("rb") as handle:
        signature = handle.read(8)
    if signature.startswith(PDF_SIGNATURE):
        return "application/pdf"
    if signature.startswith(PNG_SIGNATURE):
        return "image/png"
    if signature.startswith(JPEG_SIGNATURE):
        return "image/jpeg"
    return None


def _image_dimensions(source: Path, detected_type: str) -> tuple[int, int]:
    content = source.read_bytes()
    if detected_type == "image/png":
        if len(content) < 24 or not content.startswith(PNG_SIGNATURE):
            raise DocumentToolError("PNG header is incomplete")
        width = int.from_bytes(content[16:20], "big")
        height = int.from_bytes(content[20:24], "big")
    else:
        width = height = 0
        offset = 2
        start_of_frame = {
            0xC0,
            0xC1,
            0xC2,
            0xC3,
            0xC5,
            0xC6,
            0xC7,
            0xC9,
            0xCA,
            0xCB,
            0xCD,
            0xCE,
            0xCF,
        }
        while offset + 4 <= len(content):
            if content[offset] != 0xFF:
                offset += 1
                continue
            while offset < len(content) and content[offset] == 0xFF:
                offset += 1
            if offset >= len(content):
                break
            marker = content[offset]
            offset += 1
            if marker in {0x01, 0, 0xD9}:
                continue
            if offset + 2 > len(content):
                break
            segment_length = int.from_bytes(content[offset : offset + 2], "big")
            if segment_length < 2 or offset + segment_length > len(content):
                break
            if marker in start_of_frame and segment_length >= 7:
                height = int.from_bytes(content[offset + 3 : offset + 5], "big")
                width = int.from_bytes(content[offset + 5 : offset + 7], "big")
                break
            offset += segment_length
        if not width or not height:
            raise DocumentToolError("JPEG dimensions could not be read")
    if (
        width < 1
        or height < 1
        or width > MAX_IMAGE_DIMENSION
        or height > MAX_IMAGE_DIMENSION
        or width * height > MAX_IMAGE_PIXELS
    ):
        raise DocumentToolError("image dimensions exceed the visual-input limit")
    return width, height


def _pdf_metadata(runner: ToolRunner, source: Path) -> tuple[int, bool]:
    completed = _run_checked(runner, ["pdfinfo", str(source)])
    page_match = re.search(r"(?mi)^Pages:\s+(\d+)\s*$", completed.stdout)
    encrypted_match = re.search(r"(?mi)^Encrypted:\s+(yes|no)\s*$", completed.stdout)
    if page_match is None or encrypted_match is None:
        raise DocumentToolError("pdfinfo returned incomplete metadata")
    return int(page_match.group(1)), encrypted_match.group(1).lower() == "yes"


def _bounded_text(path: Path, maximum: int) -> bool:
    if not path.is_file():
        return False
    if path.stat().st_size == 0 or path.stat().st_size > maximum:
        path.unlink()
        return False
    return True


def _ocr_image(runner: ToolRunner, image: Path, output: Path) -> bool:
    completed = _run_checked(
        runner,
        ["tesseract", str(image), "stdout", "-l", OCR_LANGUAGES],
    )
    content = completed.stdout.encode("utf-8")
    if not content.strip() or len(content) > MAX_OCR_TEXT_BYTES:
        return False
    output.write_bytes(content)
    return True


def _process_pdf(
    runner: ToolRunner,
    source: Path,
    output: Path,
    rendered_budget: int,
    visual_slots: int,
) -> tuple[dict[str, Any], list[Path], int]:
    page_count, encrypted = _pdf_metadata(runner, source)
    details: dict[str, Any] = {
        "page_count": page_count,
        "embedded_text_path": None,
        "page_images": [],
        "ocr_text_paths": [],
        "warnings": [],
    }
    if encrypted:
        details["status"] = "encrypted"
        details["warnings"].append("The PDF is encrypted and was not processed.")
        return details, [], 0
    if page_count < 1 or page_count > MAX_PDF_PAGES:
        details["status"] = "page_limit_exceeded"
        details["warnings"].append(
            f"The PDF has {page_count} pages; the per-document limit is {MAX_PDF_PAGES}."
        )
        return details, [], 0
    if page_count > visual_slots:
        details["status"] = "job_page_limit_exceeded"
        details["warnings"].append(
            "The complete PDF would exceed the per-job prepared-page limit."
        )
        return details, [], 0

    embedded_text = output / "embedded.txt"
    try:
        _run_checked(
            runner,
            [
                "pdftotext",
                "-f",
                "1",
                "-l",
                str(page_count),
                "-layout",
                str(source),
                str(embedded_text),
            ],
        )
        if _bounded_text(embedded_text, MAX_EXTRACTED_TEXT_BYTES):
            details["embedded_text_path"] = str(embedded_text)
        else:
            details["warnings"].append("Embedded PDF text was empty or exceeded its limit.")
    except DocumentToolError:
        details["warnings"].append("Embedded PDF text extraction failed.")

    images: list[Path] = []
    rendered_bytes = 0
    for page_number in range(1, page_count + 1):
        prefix = output / f"page-{page_number:04d}"
        image = prefix.with_suffix(".jpg")
        try:
            _run_checked(
                runner,
                [
                    "pdftoppm",
                    "-f",
                    str(page_number),
                    "-l",
                    str(page_number),
                    "-singlefile",
                    "-jpeg",
                    "-jpegopt",
                    "quality=85",
                    "-scale-to",
                    "2400",
                    str(source),
                    str(prefix),
                ],
            )
        except DocumentToolError:
            details["warnings"].append(f"Page {page_number} could not be rendered.")
            continue
        if not image.is_file():
            details["warnings"].append(f"Page {page_number} produced no image.")
            continue
        image_size = image.stat().st_size
        if (
            image_size > MAX_RENDERED_PAGE_BYTES
            or rendered_budget + rendered_bytes + image_size > MAX_RENDERED_JOB_BYTES
        ):
            image.unlink()
            details["warnings"].append(f"Page {page_number} exceeded the rendered-image limit.")
            continue
        rendered_bytes += image_size
        images.append(image)
        details["page_images"].append(str(image))
        ocr_path = output / f"page-{page_number:04d}.ocr.txt"
        try:
            if _ocr_image(runner, image, ocr_path):
                details["ocr_text_paths"].append(str(ocr_path))
            else:
                details["warnings"].append(f"Page {page_number} OCR was empty or too large.")
        except DocumentToolError:
            details["warnings"].append(f"Page {page_number} OCR failed.")

    details["status"] = "processed" if len(images) == page_count else "partial"
    if details["status"] == "partial":
        details["warnings"].append("Not every PDF page is available for visual inspection.")
    return details, images, rendered_bytes


def _orient_image(runner: ToolRunner, source: Path, target: Path) -> dict[str, Any]:
    """Normalize EXIF and select an OCR-readable rotation without altering evidence."""
    with Image.open(source) as raw:
        exif_orientation = raw.getexif().get(274, 1)
        normalized = ImageOps.exif_transpose(raw).convert("RGB")
        preview = normalized.copy()
        preview.thumbnail((2000, 2000))
        scores = []
        for angle in (0, 90, 180, 270):
            probe = target.with_name(f"orientation-{angle}.jpg")
            preview.rotate(-angle, expand=True).save(probe, quality=90)
            try:
                result = _run_checked(runner, ["tesseract", str(probe), "stdout", "-l", OCR_LANGUAGES, "--psm", "11", "tsv"])
                score = 0.0
                for row in result.stdout.splitlines()[1:]:
                    columns = row.split("\t")
                    if len(columns) == 12:
                        try:
                            confidence = float(columns[10])
                        except ValueError:
                            continue
                        if confidence >= 50:
                            score += confidence * len(columns[11].strip())
                scores.append((score, angle))
            except DocumentToolError:
                scores.append((0, angle))
            finally:
                probe.unlink(missing_ok=True)
        angle = max(scores, key=lambda pair: pair[0])[1]
        normalized = normalized.rotate(-angle, expand=True)
        normalized.save(target, **({"quality": 95} if target.suffix == ".jpg" else {}))
        return {"exif_orientation": exif_orientation, "clockwise_rotation": angle,
                "orientation_scores": [{"angle": a, "score": v} for v, a in scores]}


def _process_image(
    runner: ToolRunner,
    source: Path,
    detected_type: str,
    output: Path,
    rendered_budget: int,
    visual_slots: int,
) -> tuple[dict[str, Any], list[Path], int]:
    suffix = ".png" if detected_type == "image/png" else ".jpg"
    image = output / f"image{suffix}"
    image_size = source.stat().st_size
    details: dict[str, Any] = {
        "page_count": 1,
        "embedded_text_path": None,
        "page_images": [],
        "ocr_text_paths": [],
        "warnings": [],
    }
    if visual_slots < 1:
        details["status"] = "job_page_limit_exceeded"
        details["warnings"].append("The per-job prepared-page limit was reached.")
        return details, [], 0
    try:
        width, height = _image_dimensions(source, detected_type)
    except DocumentToolError as exc:
        details["status"] = "invalid_image"
        details["warnings"].append(str(exc))
        return details, [], 0
    details["image_width"] = width
    details["image_height"] = height
    if (
        image_size > MAX_RENDERED_PAGE_BYTES
        or rendered_budget + image_size > MAX_RENDERED_JOB_BYTES
    ):
        details["status"] = "image_limit_exceeded"
        details["warnings"].append("The image exceeded the visual-input limit.")
        return details, [], 0
    try:
        details["image_transform"] = _orient_image(runner, source, image)
    except (OSError, ValueError, Image.DecompressionBombError):
        details["status"] = "invalid_image"
        return details, [], 0
    image_size = image.stat().st_size
    if image_size > MAX_RENDERED_PAGE_BYTES or rendered_budget + image_size > MAX_RENDERED_JOB_BYTES:
        image.unlink(missing_ok=True)
        details["status"] = "image_limit_exceeded"
        return details, [], 0
    details["page_images"].append(str(image))
    ocr_path = output / "image.ocr.txt"
    try:
        if _ocr_image(runner, image, ocr_path):
            details["ocr_text_paths"].append(str(ocr_path))
        else:
            details["warnings"].append("Image OCR was empty or too large.")
    except DocumentToolError:
        image.unlink(missing_ok=True)
        details["page_images"] = []
        details["status"] = "invalid_image"
        details["warnings"].append("The image decoder rejected the attachment.")
        return details, [], 0
    details["status"] = "processed"
    return details, [image], image_size


def prepare_document_inputs(
    job: dict[str, Any],
    workspace: Path,
    job_dir: Path,
    *,
    runner: ToolRunner = _default_runner,
) -> DocumentInputs:
    output_root = job_dir / "document-extraction"
    output_root.mkdir(parents=True, exist_ok=True)
    attachments = job.get("message", {}).get("attachments", [])
    records: list[dict[str, Any]] = []
    image_paths: list[Path] = []
    rendered_bytes = 0

    for index, attachment in enumerate(attachments, start=1):
        record: dict[str, Any] = {
            "filename": attachment.get("filename"),
            "source_path": attachment.get("stored_path"),
            "declared_content_type": attachment.get("content_type"),
            "detected_content_type": None,
            "sha256": attachment.get("sha256"),
            "status": "not_processed",
            "page_count": None,
            "embedded_text_path": None,
            "page_images": [],
            "ocr_text_paths": [],
            "warnings": [],
        }
        try:
            source, digest = _verified_source(workspace, attachment)
            detected_type = _detected_type(source)
            record["detected_content_type"] = detected_type
            output = output_root / f"{index:02d}_{digest[:12]}"
            output.mkdir(parents=True, exist_ok=True)
            if detected_type == "application/pdf":
                details, images, used = _process_pdf(
                    runner,
                    source,
                    output,
                    rendered_bytes,
                    MAX_PREPARED_PAGES_PER_JOB - len(image_paths),
                )
            elif detected_type in {"image/png", "image/jpeg"}:
                details, images, used = _process_image(
                    runner,
                    source,
                    detected_type,
                    output,
                    rendered_bytes,
                    MAX_PREPARED_PAGES_PER_JOB - len(image_paths),
                )
            elif source.suffix.lower() in {".csv", ".txt", ".tsv"} and attachment.get("content_type", "").split(";")[0] in {"text/csv", "text/plain", "text/tab-separated-values"}:
                # Plain text needs no raster/OCR path. Decode strictly and retain
                # the entire source; never silently truncate rows or guess encoding.
                if source.stat().st_size > MAX_EXTRACTED_TEXT_BYTES:
                    raise DocumentToolError("Text attachment exceeded the extraction limit.")
                raw = source.read_bytes()
                try:
                    text = raw.decode("utf-8-sig")
                except UnicodeDecodeError as exc:
                    raise DocumentToolError("Text attachment is not valid UTF-8.") from exc
                if not text.strip() or any(ord(c) < 32 and c not in "\n\r\t" for c in text):
                    raise DocumentToolError("Text attachment is empty or contains binary control bytes.")
                text_path = output / "embedded.txt"
                text_path.write_text(text, encoding="utf-8")
                record["detected_content_type"] = "text/plain"
                details = {"status": "processed", "page_count": 0, "embedded_text_path": str(text_path), "warnings": []}
                images, used = [], 0
            else:
                details = {
                    "status": "unsupported_visual_type",
                    "warnings": [
                        "No PDF or supported image signature was detected; inspect the original file."
                    ],
                }
                images = []
                used = 0
            record.update(details)
            image_paths.extend(images)
            rendered_bytes += used
        except (DocumentToolError, OSError, ValueError) as exc:
            record["status"] = "error"
            record["warnings"] = [str(exc)]
        records.append(record)

    # Prepared images stay on disk; only a bounded prefix is injected into the
    # initial model input. The agent opens remaining batches with its image tool.
    initial_images = image_paths[:MAX_VISUAL_INPUTS_PER_JOB]
    initial_set = set(initial_images)
    for record in records:
        pages = record["page_images"]
        record["visual_batches"] = [
            pages[start : start + VISUAL_BATCH_SIZE]
            for start in range(0, len(pages), VISUAL_BATCH_SIZE)
        ]
        record["initial_image_paths"] = [
            page for page in pages if Path(page) in initial_set
        ]
        record["deferred_image_paths"] = [
            page for page in pages if Path(page) not in initial_set
        ]
        record["visual_review_status"] = "not_applicable" if record["detected_content_type"] == "text/plain" else "not_reviewed"

    manifest_path = job_dir / "document-extraction.json"
    manifest = {
        "version": 2,
        "limits": {
            "max_pdf_pages": MAX_PDF_PAGES,
            "max_prepared_pages_per_job": MAX_PREPARED_PAGES_PER_JOB,
            "visual_batch_size": VISUAL_BATCH_SIZE,
            "max_rendered_page_bytes": MAX_RENDERED_PAGE_BYTES,
            "max_rendered_job_bytes": MAX_RENDERED_JOB_BYTES,
            "max_visual_inputs_per_job": MAX_VISUAL_INPUTS_PER_JOB,
            "max_image_dimension": MAX_IMAGE_DIMENSION,
            "max_image_pixels": MAX_IMAGE_PIXELS,
            "tool_timeout_seconds": TOOL_TIMEOUT_SECONDS,
        },
        "attachments": records,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return DocumentInputs(manifest_path, tuple(initial_images))
