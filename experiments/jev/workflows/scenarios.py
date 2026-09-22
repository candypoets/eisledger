"""Release exactly one frozen client stage; never read evaluator expectations."""
import hashlib
import json
import os
from pathlib import Path

# Trusted lab control only; the release boundary still exposes one stage's documents.
PACK = Path(os.environ.get('EISLEDGER_EVENT_SCENARIO_PACK','/srv/eisledger-test-library/accounting/full-year-20260915-complete'))
SCENARIOS = ('consulting', 'retail', 'construction', 'payroll', 'takeover', 'international', 'lending')


def release_stage(scenario, index, pack=PACK):
    if scenario not in SCENARIOS or type(index) is not int or index < 0:
        raise ValueError('Explicit known scenario and zero-based stage required')
    root = (pack / scenario).resolve()
    manifest_bytes = (root / 'manifest.json').read_bytes()
    manifest = json.loads(manifest_bytes)
    if index >= len(manifest['stages']):
        raise ValueError('Stage out of bounds')
    stage = manifest['stages'][index]
    documents = []
    for name in stage['files']:
        path = (root / 'documents' / name).resolve()
        if not path.is_relative_to(root / 'documents'):
            raise ValueError('Source outside frozen document directory')
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        entry = manifest['files'][name]
        if digest != entry['sha256'] or len(raw) != entry['bytes']:
            raise ValueError('Frozen source mismatch')
        documents.append({'name': name, 'path': str(path), 'sha256': digest, 'bytes': len(raw)})
    # Deliberately omit company metadata, expected outcomes, stage count and future
    # filenames. The message and released attachments establish accounting facts.
    return {'scenario': scenario, 'stage_index': index, 'stage_key': stage['key'],
            'message': stage['text'], 'documents': documents,
            'manifest_sha256': hashlib.sha256(manifest_bytes).hexdigest()}


def catalog(pack=PACK):
    """Control-plane metadata only; do not feed this cross-stage map to a model."""
    rows = []
    for name in SCENARIOS:
        path = pack / name / 'manifest.json'
        raw = path.read_bytes()
        m = json.loads(raw)
        rows.append({'scenario': name, 'manifest_sha256': hashlib.sha256(raw).hexdigest(),
                     'status': m['status'], 'stages': len(m['stages']),
                     'documents': len(m['files'])})
    return {'audience': 'lab control plane only', 'scenarios': rows}
