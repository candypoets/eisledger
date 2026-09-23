import copy
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from expected_evidence_holds import check_holds, STATUS_SOURCE


def held():
    return {'id': 'old', 'kind': 'invoice.counterparty_resolved', 'bucket': 'replayable',
            'reason': 'tax_source_evidence_required', 'detail': {'owner': 'client', 'request': 'Supply Q2 status'},
            'dependencies': ['document.classified', 'document.archived'], 'tags': {'run_id': 'prior'},
            'content': {'facts': {'reference': {'value': 'EU-04'}}}}


def test_deliberate_hold_requires_real_pending_state_and_absent_ledger_effect():
    event = held()
    assert check_holds(['EU-04'], 2, [event], {'invoices': []}, 'prior')[0]['status'] == 'matched'
    for change in [{'bucket': 'failed'}, {'detail': {'owner': 'internal_review'}}, {'dependencies': []}]:
        assert check_holds(['EU-04'], 2, [{**event, **change}], {'invoices': []}, 'prior')[0]['status'] == 'mismatch'
    assert check_holds(['EU-04'], 2, [event], {'invoices': [{'ref': 'EU-04'}]}, 'prior')[0]['status'] == 'mismatch'


def test_release_requires_actual_new_source_not_broad_notification():
    event = {**held(), 'bucket': 'finalized'}
    selected = {'kind': 'invoice.treatment_selected', 'content': {}, 'tags': {'run_id': 'current', 'resolved_event_id': 'old', 'unblocked_by': [{'document_id': 'new-source'}]}}
    source = {'kind': 'document.classified', 'bucket': 'finalized', 'tags': {'run_id': 'current'},
              'content': {'documentId': 'new-source', 'classification': {'sourceHash': STATUS_SOURCE, 'reason': None}}}
    events = [event, selected, source]
    assert check_holds(['EU-04'], 3, events, {'invoices': []}, 'current')[0]['status'] == 'matched'
    bad = copy.deepcopy(events)
    bad[1]['tags']['unblocked_by'] = [{'kind': 'document.archived'}]
    assert check_holds(['EU-04'], 3, bad, {'invoices': []}, 'current')[0]['status'] == 'mismatch'


def test_snapshot_omits_bookkeeping_but_verifier_reads_durable_bucket(tmp_path):
    import sqlite3
    import json
    from expected_evidence_holds import with_bucket_details
    path = tmp_path/'internal/workflows/registry.sqlite'
    path.parent.mkdir(parents=True)
    event = held()
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE domain_events (id TEXT, kind TEXT, detail TEXT)')
        db.execute('INSERT INTO domain_events VALUES (?,?,?)', (event['id'], event['kind'], json.dumps(event.pop('detail'))))
    events = with_bucket_details([event], tmp_path)
    assert 'detail' not in event
    assert check_holds(['EU-04'], 2, events, {'invoices': []}, 'prior')[0]['status'] == 'matched'
