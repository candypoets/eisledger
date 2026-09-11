"""One-time conversion of legacy Vault files; no ledger reads or accounting jobs."""
from __future__ import annotations

import hashlib
import json

from .util import new_id


def migrate_publications(settings, store) -> None:
    # These imports are delayed to avoid coupling module initialization.
    from .vault import _write_atomic
    from .vault_gateway import _safe_file, _read_workspace_file, OPAQUE_ID

    with store.connect() as db:
        subjects = db.execute("SELECT id,tenant_id FROM vault_subjects").fetchall()
    for subject in subjects:
        subject_id, tenant_id = subject["id"], subject["tenant_id"]
        if not OPAQUE_ID.fullmatch(subject_id) or not OPAQUE_ID.fullmatch(tenant_id):
            raise ValueError("Invalid Vault migration identity")
        base = settings.resolved_vault_public_root / "subjects" / subject_id
        destination = base / "current"
        manifest_path = destination / "manifest.json"
        source_root = destination
        if manifest_path.exists():
            manifest = json.loads(_safe_file(destination, "manifest.json").read_bytes())
            if manifest.get("version") == 6:
                continue
            if manifest.get("version") != 5 or manifest.get("subject") != subject_id:
                raise ValueError("Unknown Vault publication format")
        elif (base / "current.json").exists():
            pointer = json.loads(_safe_file(base, "current.json").read_bytes())
            version = str(pointer.get("version") or "")
            if not OPAQUE_ID.fullmatch(version):
                raise ValueError("Invalid legacy Vault publication")
            source_root = base / "versions" / version
            raw = _safe_file(source_root, "manifest.json").read_bytes()
            if hashlib.sha256(raw).hexdigest() != pointer.get("manifest_sha256"):
                raise ValueError("Legacy Vault manifest checksum mismatch")
            manifest = json.loads(raw)
            if manifest.get("subject") != subject_id or manifest.get("projection") != version:
                raise ValueError("Legacy Vault subject mismatch")
        else:
            continue
        publication = new_id("vpub")
        prefix = f"views/{publication}"

        def content(reference):
            if isinstance(reference, str):
                return _safe_file(source_root, reference).read_bytes()
            if reference.get("source") == "workspace":
                return _read_workspace_file(settings.data_root / "tenants", tenant_id, reference["path"])[0]
            return _safe_file(source_root, reference["path"]).read_bytes()

        migrated = dict(manifest, version=6, mode="workspace", subject=subject_id, publication=publication)
        for group in ("views", "accounts"):
            migrated[group] = {}
            for name, reference in manifest.get(group, {}).items():
                if not name or "/" in name or name.startswith("."):
                    raise ValueError("Invalid legacy view name")
                relative = f"{prefix}/{group}/{name}.json"
                _write_atomic(destination / relative, content(reference))
                migrated[group][name] = {"source": "public", "path": relative}
        migrated["downloads"] = {}
        for handle, reference in manifest.get("downloads", {}).items():
            # Original evidence remains referenced, not duplicated.
            if reference.get("source") == "workspace" and handle != "grand-livre-csv":
                migrated["downloads"][handle] = reference
                continue
            raw = content(reference)
            if reference.get("sha256") and hashlib.sha256(raw).hexdigest() != reference["sha256"]:
                raise ValueError("Legacy download checksum mismatch")
            relative = f"{prefix}/downloads/{hashlib.sha256(raw).hexdigest()}"
            _write_atomic(destination / relative, raw)
            migrated["downloads"][handle] = dict(reference, source="public", path=relative)
        # Preserve the original as migration evidence. Never change timestamps to imply fresh accounting.
        _write_atomic(base / "pre-migration-manifest.json", json.dumps(manifest, sort_keys=True).encode())
        _write_atomic(manifest_path, json.dumps(migrated, sort_keys=True).encode())
        store.audit("vault.publication_migrated", {"subject_id": subject_id, "publication": publication}, tenant_id)
