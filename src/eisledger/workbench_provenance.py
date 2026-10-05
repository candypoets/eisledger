"""Mechanical original/archive identities shared by early work and completion."""
from pathlib import PurePosixPath
import re

from .contracts import Evidence
from .filing_preparation import verified_bytes


def archive_path(source_id, source_path, folder):
    from .workbench_help import INTAKE_ARCHIVE_POLICY
    if (type(source_id) is not int or source_id <= 0 or not isinstance(folder, str)
            or not re.fullmatch(r'[a-z_]+/(?:[0-9]{4}|undated)(?:/[0-9]{4}-[0-9]{2})?', folder)
            or folder.split('/')[0] not in INTAKE_ARCHIVE_POLICY['categories']):
        raise ValueError('Select canonical CATEGORY/NATIVE_YEAR[/PERIOD]; unknown year uses undated')
    return f'archive/{folder}/{source_id:03d}-{PurePosixPath(source_path).name}'


def authority_archives(records, manifest, root):
    """Validate every explicit authority provenance before copying or any RPC."""
    selected = []
    for record in records:
        if record['model'] != 'eisledger.authority.document':
            continue
        values = record['values']
        if 'archive_path' not in values:
            continue  # Ordinary updates remain ordinary native operations.
        candidates = [source for source in manifest if source['sha256'] == values.get('source_sha256')
                      and any(ref['sha256'] == source['sha256'] and ref['reference'] == source['source_path']
                              for ref in record['sources'])]
        if len(candidates) != 1:
            raise ValueError('Authority archive needs one exact selected original and its source_sha256')
        source = candidates[0]
        target = Evidence(path=values['archive_path'], sha256=source['sha256'])
        if PurePosixPath(target.path).parts[0] != 'archive':
            raise ValueError('Authority document archive must be in archive/')
        current = root
        for part in PurePosixPath(target.path).parts:
            current = current / part
            if current.is_symlink():
                raise ValueError('Symlink archive forbidden')
        verified_bytes(root, Evidence(path=source['source_path'], sha256=source['sha256']))
        if current.exists():
            verified_bytes(root, target)
        selected.append((target, root / source['source_path']))
    # Conflicting targets must fail for the whole batch, before any copy.
    identities = {}
    for target, _ in selected:
        if target.path in identities and identities[target.path] != target.sha256:
            raise ValueError('Conflicting authority archive destination')
        identities[target.path] = target.sha256
    return selected
