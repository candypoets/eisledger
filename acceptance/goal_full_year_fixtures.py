"""Offline admission of the seven synthetic full-year source journeys.

The fixture is coordinator-private: release only the current mail to an isolated
accounting tenant. No expected outcomes, authoring ledger, or future stage labels
are included. Historical mail transport is absent from this source format;
accepted MIME and its admission timestamp must be generated and labelled by the
harness, not represented as historical evidence.

Admission retains ``year_scenarios.suite.verify_pack`` invariants (ready/eight
stages, contained nonsymlink files, byte/hash identity, no duplicate attachment or
private/oracle file release). This module intentionally stays independent of
that authoring/execution module and never imports its builders or renderers. It
adds a matched manifest pin, exact scalar types, complete inventory coverage,
case identity and explicit absent-transport provenance.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path
from typing import Any

SCENARIOS = (
    "consulting", "international", "payroll", "retail", "takeover",
    "construction", "lending",
)
FIRST_MATRIX = ("consulting", "international", "payroll")
DEFAULT_PACK = Path("/srv/eisledger-test-library/accounting/full-year-20260915-complete")
SOURCE_FORMAT = "full-year-stage-pack-v1"
_STAGE_COUNT = 8
_CONTENT_TYPES = {".pdf": "application/pdf", ".csv": "text/csv"}


def sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _inside(root: Path, path: Path) -> Path:
    resolved = path.resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise ValueError("Source path escapes the full-year pack")
    return resolved


def _filename(value: Any) -> str:
    if (not isinstance(value, str) or not value or value in {".", ".."}
            or "/" in value or "\\" in value or "\x00" in value):
        raise ValueError("Source filename must be a contained basename")
    return value


def _client_filename(value: Any) -> str:
    filename = _filename(value)
    if "private" in filename.lower() or "oracle" in filename.lower():
        raise ValueError("Private evaluation evidence cannot be released in client mail")
    return filename


def _digest(value: Any) -> str:
    if (not isinstance(value, str) or len(value) != 64
            or any(character not in "0123456789abcdef" for character in value)):
        raise ValueError("Source SHA-256 must be an exact lowercase hexadecimal digest")
    return value


def load_full_year_workload(
    name: str,
    *,
    pack: Path = DEFAULT_PACK,
    expected_manifest_sha256: str | None = None,
) -> dict[str, Any]:
    """Load exact original stage inputs without native or external operations.

    ``pack`` is trusted coordinator-selected synthetic fixture metadata, never
    chosen by untrusted correspondence. An optional pinned manifest hash prevents
    a changed pack from being admitted in a later matched route. The harness must
    retain and compare the returned manifest hash for both routes regardless.
    """
    if name not in SCENARIOS:
        raise ValueError(f"Unknown full-year workload: {name}")
    pack = Path(pack).resolve()
    source_root = _inside(pack, pack / name)
    manifest_path = _inside(source_root, source_root / "manifest.json")
    manifest_bytes = manifest_path.read_bytes()
    manifest_hash = sha256(manifest_bytes)
    if expected_manifest_sha256 is not None and manifest_hash != _digest(expected_manifest_sha256):
        raise ValueError("Full-year manifest hash mismatch")
    manifest = json.loads(manifest_bytes)
    if (not isinstance(manifest, dict) or manifest.get("scenario") != name
            or manifest.get("status") != "ready"):
        raise ValueError("Full-year manifest must be ready and match the selected workload")
    company = manifest.get("company")
    if not isinstance(company, str) or not company.strip():
        raise ValueError("Full-year source company must be explicit")
    stages, inventory = manifest.get("stages"), manifest.get("files")
    if not isinstance(stages, list) or len(stages) != _STAGE_COUNT:
        raise ValueError("Full-year source journey must contain eight original stages")
    if not isinstance(inventory, dict) or not inventory:
        raise ValueError("Full-year source file inventory must be explicit")
    documents_root = _inside(source_root, source_root / "documents")
    admitted: dict[str, dict[str, Any]] = {}
    for raw_name, expected in inventory.items():
        filename = _client_filename(raw_name)
        if not isinstance(expected, dict):
            raise ValueError("Invalid source inventory entry")
        digest = _digest(expected.get("sha256"))
        byte_count = expected.get("bytes")
        if type(byte_count) is not int or byte_count < 0:
            raise ValueError("Source byte count must be a nonnegative integer")
        content_type = _CONTENT_TYPES.get(Path(filename).suffix.lower())
        if content_type is None:
            raise ValueError("Unsupported source media type; source admission requires an explicit type")
        source_path = documents_root / filename
        if source_path.is_symlink():
            raise ValueError("Source attachment symlinks are not admissible")
        path = _inside(documents_root, source_path)
        content = path.read_bytes()
        if len(content) != byte_count or sha256(content) != digest:
            raise ValueError(f"Source attachment identity/hash mismatch: {name}/{filename}")
        admitted[filename] = {
            "filename": filename, "content_type": content_type,
            "sha256": digest, "size": byte_count, "source_path": str(path),
            "content_base64": base64.b64encode(content).decode("ascii"),
        }
    mails, referenced = [], set()
    for index, stage in enumerate(stages):
        if not isinstance(stage, dict) or not isinstance(stage.get("text"), str):
            raise ValueError("Original stage body must be a string")
        filenames = stage.get("files")
        if not isinstance(filenames, list):
            raise ValueError("Original stage attachment selection must be explicit")
        selected = [_filename(filename) for filename in filenames]
        if len(set(selected)) != len(selected):
            raise ValueError("Duplicate attachment within an original stage")
        if any(filename not in admitted for filename in selected):
            raise ValueError("Stage attachment is missing from source inventory")
        referenced.update(selected)
        text = stage["text"]
        try:
            body_hash = sha256(text.encode("utf-8"))
        except UnicodeEncodeError as error:
            raise ValueError("Original stage body must encode as exact UTF-8") from error
        identity = f"full-year:{manifest_hash}:{index}"
        mails.append({
            "source_job": identity,
            "source_identity": identity,
            "source_message_id": None,
            "subject": f"Bookkeeping records - message {index + 1}",
            "text": text, "body_sha256": body_hash,
            "received_at": None, "original_received_at": None,
            "original_raw_sha256": None,
            "retained_source_json_path": str(manifest_path),
            "retained_source_json_pointer": f"/stages/{index}",
            "retained_replay_raw_path": None,
            "retained_replay_raw_sha256": None,
            "transport_provenance": {
                "kind": "synthetic_source_stage",
                "historical_received_at": "absent",
                "historical_raw_mime": "absent",
                "subject": "generated_neutral_subject",
                "source_identity": "generated_manifest_hash_and_stage_index",
                "accepted_transport_required": True,
                "accepted_timestamp_authority": "trusted_benchmark_admission_clock",
            },
            "attachments": [dict(admitted[filename]) for filename in selected],
        })
    if referenced != set(admitted):
        raise ValueError("Source inventory contains documents not released by the original journey")
    return {
        "scenario": name, "legal_name": company,
        "source_format": SOURCE_FORMAT,
        "simulation_mode": True,
        "simulation_authority": "trusted_synthetic_full_year_fixture_pack",
        "source_manifest_path": str(manifest_path),
        "source_manifest_sha256": manifest_hash,
        "source_boundary": (
            "Synthetic source inputs only; fresh disposable ledger required. "
            "No historical MIME/date supplied. Authoring state and expectations "
            "are not tenant ledger inputs or independent correctness evidence."
        ),
        "mails": mails,
    }


def fixture_summary(fixture: dict[str, Any]) -> dict[str, Any]:
    """Return inventory counters and hashes, without text or source identities."""
    return {
        "scenario": fixture["scenario"], "source_format": fixture["source_format"],
        "source_manifest_sha256": fixture["source_manifest_sha256"],
        "simulation_mode": fixture["simulation_mode"],
        "stage_count": len(fixture["mails"]),
        "stage_attachment_counts": [len(mail["attachments"]) for mail in fixture["mails"]],
        "unique_document_count": len({
            (item["filename"], item["sha256"])
            for mail in fixture["mails"] for item in mail["attachments"]
        }),
        "body_hashes": [mail["body_sha256"] for mail in fixture["mails"]],
        "historical_transport": "absent; accepted transport must be generated and labelled",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=SCENARIOS)
    parser.add_argument("--pack", type=Path, default=DEFAULT_PACK)
    args = parser.parse_args()
    print(json.dumps(fixture_summary(load_full_year_workload(args.scenario, pack=args.pack)), indent=2))


if __name__ == "__main__":
    main()
