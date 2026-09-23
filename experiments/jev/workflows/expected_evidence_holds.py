"""Controller-only temporal assertions for frozen, deliberately withheld evidence.

These expectations never enter tenant inputs. Missing native records are excused
only while their specific source-backed handler is demonstrably parked.
"""
import json
import sqlite3
from pathlib import Path

REFS = ('EU-04', 'EU-05', 'EU-06')
CROSS_BORDER = '208b597dfec9b786d515490b47c1506e95e0ec8a52de753733bfc4fa92210a90'
STATUS_SOURCE = '5df244b8065c090d06ad6a5c17432f191c51621dbb2de4482a09a9830b04da8a'


def expected_holds(scenario_root, index):
    path = scenario_root/'manifest.json'
    if not path.exists() or index < 2:
        return ()
    manifest = json.loads(path.read_text())
    if manifest.get('scenario') != 'international':
        return ()
    assert manifest['files']['cross-border.pdf']['sha256'] == CROSS_BORDER
    assert manifest['files']['eu-evidence.pdf']['sha256'] == STATUS_SOURCE
    assert 'eu-evidence.pdf' not in manifest['stages'][2]['files']
    assert manifest['stages'][3]['files'] == ['eu-evidence.pdf']
    return REFS


def with_bucket_details(events, workspace):
    # Reply snapshots intentionally omit potentially large diagnostic bookkeeping.
    # Read only the corresponding account buckets; never alter exported events.
    path = Path(workspace)/'internal/workflows/registry.sqlite'
    with sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True) as db:
        details = {row[0]: json.loads(row[1] or '{}') for row in db.execute(
            "SELECT id,detail FROM domain_events WHERE kind='invoice.counterparty_resolved'")}
    return [{**event, 'detail': details.get(event['id'], {})} for event in events]


def check_holds(refs, index, events, native, job_id):
    results = []
    for ref in refs:
        stages = [e for e in events if e['kind'] == 'invoice.counterparty_resolved'
                  and e['content'].get('facts', {}).get('reference', {}).get('value') == ref]
        reasons = []
        if len(stages) != 1:
            reasons.append('Expected exactly one retained treatment event')
        elif index == 2:
            event = stages[0]
            if event['bucket'] != 'replayable' or event.get('reason') != 'tax_source_evidence_required':
                reasons.append('Expected treatment parked on missing tax source evidence')
            detail = event.get('detail', {})
            if detail.get('owner') != 'client' or not detail.get('request', '').strip():
                reasons.append('Missing precise client request')
            if not {'document.classified', 'document.archived'} <= set(event['dependencies']):
                reasons.append('Missing immutable evidence wake-up subscriptions')
            if any(row['ref'] == ref for row in native['invoices']):
                reasons.append('Invoice was recorded before its required evidence arrived')
        elif index == 3:
            old = stages[0]
            selected = [e for e in events if e['kind'] == 'invoice.treatment_selected'
                        and e['tags'].get('resolved_event_id') == old['id']]
            evidence_docs = {e['content'].get('documentId') for e in events
                             if e['kind'] == 'document.classified' and e['bucket'] == 'finalized'
                             and e['content'].get('classification', {}).get('sourceHash') == STATUS_SOURCE
                             and e['content'].get('classification', {}).get('reason') is None}
            evidence_runs = {e['tags'].get('run_id') for e in events
                             if e['kind'] == 'document.classified' and e['bucket'] == 'finalized'
                             and e['content'].get('classification', {}).get('sourceHash') == STATUS_SOURCE
                             and e['content'].get('classification', {}).get('reason') is None}
            if old['bucket'] != 'finalized' or old['tags'].get('run_id') == job_id:
                reasons.append('Earlier treatment did not resolve across runs')
            if len(selected) != 1 or selected[0]['tags'].get('run_id') not in evidence_runs or not any(
                e.get('document_id') in evidence_docs for e in selected[0]['tags'].get('unblocked_by', [])):
                reasons.append('Resolution lacks the newly supplied status evidence and current run provenance')
        results.append({'reference': ref, 'phase': 'held' if index == 2 else 'released',
                        'status': 'mismatch' if reasons else 'matched', 'reasons': reasons})
    return results
