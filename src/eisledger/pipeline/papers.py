"""The papers of a mail: its attachments, and every file inside an attached zip.

Code unpacks archives before any session starts, so a file inside a zip is a paper
like any other: listed, checked, locked, and usable as evidence. jobs/<id>/attachments.json
is the list: {"papers": [{"name", "parent", "member", "sha256"}], "failed": [{"parent",
"member", "reason"}]}. A session never unpacks; an unlisted file is not a paper.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

MANIFEST = 'attachments.json'
ARCHIVES = 'archives'          # the zips themselves, out of the session's reach
MAX_MEMBERS = 500
MAX_MEMBER_BYTES = 50 * 1024 * 1024
MAX_TOTAL_BYTES = 300 * 1024 * 1024
SKIPPED = ('__MACOSX', '.DS_Store', 'Thumbs.db')


def load(job_dir: Path) -> dict[str, Any] | None:
    path = Path(job_dir) / MANIFEST
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and isinstance(data.get('papers'), list) else None


def members(job_dir: Path) -> dict[str, dict[str, Any]]:
    """name -> row, for the papers that came out of an archive."""
    data = load(job_dir) or {}
    return {str(row['name']): row for row in data.get('papers', [])
            if isinstance(row, dict) and row.get('name') and row.get('parent')}


def archives(job_dir: Path) -> set[str]:
    data = load(job_dir) or {}
    return {str(name) for name in data.get('archives', [])}


def failed(job_dir: Path) -> list[dict[str, str]]:
    data = load(job_dir) or {}
    return [row for row in data.get('failed', []) if isinstance(row, dict)]


def _flat(parent: str, member: str, taken: set[str]) -> str:
    parts = [part for part in PurePosixPath(member.replace('\\', '/')).parts if part not in ('', '.', '..', '/')]
    name = f'{Path(parent).stem}__' + '__'.join(parts)
    name = ''.join(ch if ch.isprintable() and ch not in '/\\\0' else '_' for ch in name)[:180] or 'member'
    stem, suffix, n = Path(name).stem, Path(name).suffix, 1
    while name in taken:
        n += 1
        name = f'{stem}-{n}{suffix}'
    return name


def unpack(job_dir: Path) -> dict[str, Any]:
    """Unpack every .zip in attachments/ once; write the manifest. The zip moves to archives/."""
    job_dir = Path(job_dir)
    existing = load(job_dir)
    if existing is not None:
        return existing
    folder = job_dir / 'attachments'
    papers: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []
    zips: list[str] = []
    names = sorted(p.name for p in folder.iterdir() if p.is_file() and not p.is_symlink()) if folder.is_dir() else []
    taken = set(names)
    for name in names:
        path = folder / name
        if path.suffix.lower() != '.zip' or not zipfile.is_zipfile(path):
            papers.append({'name': name, 'parent': None, 'member': None,
                           'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
            continue
        zips.append(name)
        total = 0
        try:
            with zipfile.ZipFile(path) as archive:
                infos = [info for info in archive.infolist() if not info.is_dir()
                         and not any(part in SKIPPED for part in PurePosixPath(info.filename).parts)]
                if len(infos) > MAX_MEMBERS:
                    failures.append({'parent': name, 'member': '', 'reason': f'more than {MAX_MEMBERS} files inside'})
                    infos = []
                for info in infos:
                    member = info.filename
                    if info.flag_bits & 0x1:
                        failures.append({'parent': name, 'member': member, 'reason': 'password-protected'})
                        continue
                    if info.file_size > MAX_MEMBER_BYTES or total + info.file_size > MAX_TOTAL_BYTES:
                        failures.append({'parent': name, 'member': member, 'reason': 'too large to unpack'})
                        continue
                    try:
                        data = archive.read(info)
                    except Exception as error:   # a damaged entry: bad CRC, unsupported method
                        failures.append({'parent': name, 'member': member,
                                         'reason': f'damaged ({type(error).__name__})'})
                        continue
                    total += len(data)
                    flat = _flat(name, member, taken)
                    taken.add(flat)
                    (folder / flat).write_bytes(data)
                    (folder / flat).chmod(0o644)
                    papers.append({'name': flat, 'parent': name, 'member': member,
                                   'sha256': hashlib.sha256(data).hexdigest()})
        except (OSError, zipfile.BadZipFile) as error:
            failures.append({'parent': name, 'member': '', 'reason': f'the archive cannot be opened ({type(error).__name__})'})
        (job_dir / ARCHIVES).mkdir(exist_ok=True)
        shutil.move(str(path), str(job_dir / ARCHIVES / name))
    manifest = {'papers': papers, 'archives': zips, 'failed': failures}
    (job_dir / MANIFEST).write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    (job_dir / MANIFEST).chmod(0o644)
    return manifest


def is_set_aside(data: Any) -> bool:
    """A result that says the paper cannot be done: nothing of it is booked."""
    return isinstance(data, dict) and 'attachment' in data and isinstance(data.get('cannot'), dict)
