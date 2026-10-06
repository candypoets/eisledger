"""Source-only decision checkpoints before native work; completion stays explicit."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path

from .contracts import Evidence
from .filing_preparation import verified_bytes
from .source_identifiers import load_catalog
from .workbench_audit import audit_template, _archive, _selected_facts
from .workbench_artifacts import private_path, save_private
from .workbench_commands import MAX_INPUT_BYTES, WorkCommandError
from .workbench_decisions import _load, compile_decisions, _exception_evidence, provenance_view


EARLY_FIELDS = {'documents', 'exceptions', 'notes', 'actions', 'missing', 'risks', 'conditions'}


def _identity(template, job, root):
    catalog = load_catalog(job, root)
    manifest = json.loads((Path(job) / 'document-extraction.json').read_text())['attachments']
    return {'source_message_id': template['source_message_id'], 'source_inventory': template['source_inventory'],
            'page_counts': [source.get('page_count') for source in manifest],
            'text_inventory': {key: {field: item[field] for field in
                ('source_path', 'source_sha256', 'text_sha256', 'channel', 'page')}
                for key, item in catalog['texts'].items()}}


def validate_checkpoint(checkpoint, template, job, root):
    if checkpoint.get('mode') != 'source_decisions' or checkpoint.get('identity') != _identity(template, job, root):
        raise WorkCommandError('Source decisions belong to different intake, source bytes, text or page coverage')
    for ref in checkpoint.get('evidence', []):
        verified_bytes(root, Evidence(**ref))
    verified_bytes(root, Evidence(**checkpoint['commands']))
    # Source checkpoints cannot import old scope outcomes or readiness judgments.
    if any(value for key, value in checkpoint['decisions'].items() if key not in EARLY_FIELDS):
        raise WorkCommandError('Source checkpoint cannot carry native scope/readiness decisions')
    for document in checkpoint['decisions']['documents'].values():
        source = template['source_inventory'][document['source_id'] - 1]
        verified_bytes(root, Evidence(path=document['archive_path'], sha256=source['sha256']))


def record(job, workspace, payload, destination, *, previous=None, previous_sha256=None):
    root = Path(workspace).resolve(); job = Path(job)
    folder = private_path(root, destination)
    folder.mkdir(parents=True, mode=0o700, exist_ok=False)
    if not isinstance(payload, bytes) or len(payload) > MAX_INPUT_BYTES or b'\0' in payload:
        raise WorkCommandError('Bounded UTF8 decision commands required')
    path = folder / 'commands.txt'
    with path.open('xb') as output:
        os.fchmod(output.fileno(), 0o600)
        output.write(payload); output.flush(); os.fsync(output.fileno())
    try:
        template = audit_template(job, root)
        old = None; old_ref = None
        if previous:
            if not previous_sha256:
                raise WorkCommandError('Pinned source delta requires --previous-sha256')
            checkpoint, old_ref = _load(root, previous, previous_sha256)
            validate_checkpoint(checkpoint, template, job, root)
            old = checkpoint['decisions']
        decisions = compile_decisions(payload.decode('utf-8'), {'scopes': {}, 'native_blockers': {}, 'outcomes': {}},
                                      template, old, complete=False)
        manifest = json.loads((job / 'document-extraction.json').read_text())['attachments']
        archives = []; catalog_cache = {}
        # Validate every selected document/fact/page before copying any original.
        for document in decisions['documents'].values():
            source = manifest[document['source_id'] - 1]
            reviewed, unreadable = document['reviewed_pages'], document['unreadable_pages']
            for pages in (reviewed, unreadable):
                if len(pages) != len(set(pages)) or any(type(p) is not int or p <= 0 or
                        type(source.get('page_count')) is int and p > source['page_count'] for p in pages):
                    raise WorkCommandError('Source decisions need distinct actual page numbers')
            if set(reviewed) & set(unreadable):
                raise WorkCommandError('A page cannot be reviewed and unreadable')
            _selected_facts(document['facts'], job, root, source, [], {}, catalog_cache)
            target = Evidence(path=document['archive_path'], sha256=source['sha256'])
            current = root
            for part in Path(target.path).parts:
                current = current / part
                if current.is_symlink():
                    raise WorkCommandError('Symlink archive forbidden')
            if current.exists():
                verified_bytes(root, target)
            archives.append((target, root / source['source_path']))
        evidence = []
        for exception in decisions['exceptions'].values():
            evidence.extend(_exception_evidence(root, p) for p in exception['evidence'])
        for condition in decisions.get('conditions', {}).values():
            evidence.extend(_exception_evidence(root, p) for p in condition['evidence'])
        archived = [_archive(root, target.path, source, target.sha256) for target, source in archives]
        command_ref = {'path': str(path.relative_to(root)), 'sha256': hashlib.sha256(payload).hexdigest()}
        checkpoint = save_private(root, folder / 'decisions.json', {'schema_version': 1, 'mode': 'source_decisions',
            'identity': _identity(template, job, root), 'commands': command_ref, 'previous': old_ref,
            'evidence': evidence, 'decisions': decisions})
        remaining = [sid for sid in range(1, len(manifest) + 1) if str(sid) not in decisions['documents']]
        return {'decisions': checkpoint, 'recorded_sources': sorted(int(key) for key in decisions['documents']),
            'provenance': provenance_view(decisions, checkpoint),
            'source_review_limits': decisions['notes'].get('source_review_limits'),
            'recorded_exception_keys': list(decisions['exceptions']),
            'conditions': decisions.get('conditions', {}),
            'remaining_source_ids': remaining,
            'archives': [{'source_id': int(key), 'path': value['archive_path'],
                          'sha256': manifest[int(key) - 1]['sha256']}
                         for key, value in decisions['documents'].items()],
            'ledger_dispatch': 'not_called', 'readiness': 'unassessed',
            'completion': 'Pass --previous PATH --previous-sha256 SHA to decide BUNDLE COMMANDS at completion; source decisions reuse, native scopes/checks require current explicit assessment.'}
    except Exception as error:
        save_private(root, folder / 'failure.json', {'ledger_dispatch': 'not_called', 'retried': False,
            'error_type': type(error).__name__})
        raise WorkCommandError(str(error)) from None
