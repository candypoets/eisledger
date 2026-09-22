"""Resume a cohort only from retained, validated account state; never skip intake."""
import json
import sqlite3
from pathlib import Path
from event_envelope_assertions import verify_immutable_envelopes
from campaign_failures import active_failed_ids


def resume_campaign(campaign, root, scenarios, fixture_pack, capture_native, start_email=None):
    campaign, root = Path(campaign).resolve(), Path(root).resolve()
    baseline = json.loads((campaign / 'baseline.json').read_text())
    if Path(baseline['fixturePack']).resolve() != Path(fixture_pack).resolve():
        raise ValueError('Resume fixture pack differs from the retained campaign')
    retained = {}
    for scenario in scenarios:
        record = json.loads((campaign / (scenario + '.json')).read_text())
        manifest, stages = record['manifest'], record['stages']
        if record['scenario'] != scenario or Path(manifest['root']).resolve() != root:
            raise ValueError('Resume account/environment mismatch')
        if not stages or [s['email'] for s in stages] != list(range(1, len(stages) + 1)):
            raise ValueError('Resume requires contiguous prior email results')
        next_email = len(stages) + 1
        if next_email > 8 or (start_email is not None and next_email != start_email):
            raise ValueError('Requested round does not immediately follow the retained checkpoint')
        for stage in stages:
            if (stage.get('exitCode') != 0 or not stage.get('engineComplete') or not stage.get('reply')
                    or stage.get('failedHandlers') or stage.get('recordFailures')
                    or stage.get('missingOpeningRoutes') or stage.get('missingRequestedVaultKinds')
                    or stage.get('vault', {}).get('missingOriginals')
                    or not stage.get('vault', {}).get('correspondenceAvailable')
                    or stage.get('nativeReconciliation', {}).get('unverifiedOutcomes')):
                raise ValueError(f'Resume requires repair of failed email {stage["email"]}: {scenario}')
        run = root / 'runs' / manifest['run']
        on_disk = json.loads((run / 'tenant.json').read_text())
        if any(on_disk.get(k) != manifest.get(k) for k in ('tenant', 'database', 'workspace', 'companyId', 'run', 'root')):
            raise ValueError('Retained tenant manifest changed')
        for directory in run.glob('email-*'):
            if directory.is_dir() and int(directory.name.split('-')[1]) >= next_email:
                raise ValueError('Account already contains a later or unfinished email; restore a paired database/workspace checkpoint first')
        workspace = Path(manifest['workspace']).resolve()
        if not workspace.is_relative_to(root):
            raise ValueError('Resume workspace is outside the owned environment')
        with sqlite3.connect((workspace/'internal/workflows/registry.sqlite').as_uri()+'?mode=ro',uri=True) as db:
            if db.execute("SELECT count(*) FROM domain_events WHERE bucket='ready' OR claim IS NOT NULL").fetchone()[0] or active_failed_ids(db):
                raise ValueError('Resume account has unfinished or failed event work')
        last = Path(stages[-1]['out'])
        events=json.loads((last/'result.json').read_text())['snapshot']['events']
        envelope_file=last/'immutable-envelopes.json'
        current=verify_immutable_envelopes(workspace,json.loads(envelope_file.read_text()) if envelope_file.exists() else {})
        keys=('id','kind','content','dependencies','tags')
        if set(current)!={event['id'] for event in events} or any(any(current[event['id']][key]!=event[key] for key in keys) for event in events):
            raise ValueError('Event state changed since the validated checkpoint')
        expected = json.loads((last / 'native-complete.json').read_text())
        if capture_native(manifest) != expected:
            raise ValueError(f'Native account changed since the last validated email: {scenario}')
        retained[scenario] = record
    rounds = {len(record['stages']) + 1 for record in retained.values()}
    if len(rounds) != 1:
        raise ValueError('All scenarios must resume at the same email round')
    return rounds.pop(), retained
