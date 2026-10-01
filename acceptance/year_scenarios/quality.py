"""Read-only independent acceptance observations; never calculate accounting."""
from collections import defaultdict
from decimal import Decimal, InvalidOperation
import json


def comparative_observation(expected, ledger):
    """Compare source-stated expectations with Odoo output; never calculate a report."""
    if not expected:
        return {'status': 'not_evaluated', 'reason': 'No frozen comparative expectation'}
    versions = ledger.get('annual_versions', [])
    if not isinstance(versions, list):
        return {'status': 'failed', 'reason': 'Annual snapshot unavailable'}
    candidates = []
    for version in versions:
        try:
            snapshot = json.loads(version['snapshot_json'])
            if (snapshot.get('period_start'), snapshot.get('period_end')) != tuple(expected['period']):
                continue
            candidates.append((version['id'], snapshot))
        except (ValueError, KeyError, TypeError):
            return {'status': 'failed', 'reason': 'Malformed annual snapshot'}
    if not candidates:
        return {'status': 'failed', 'reason': 'No annual calculation snapshot for required period'}
    version_id, snapshot = max(candidates, key=lambda row: row[0])
    checks = {}
    for form, fields in expected['forms'].items():
        for field, amount in fields.items():
            try:
                checks[f'{form}:{field}'] = Decimal(str(snapshot['forms'][form][field])) == Decimal(amount)
            except (KeyError, TypeError, InvalidOperation):
                checks[f'{form}:{field}'] = False
    return {'status': 'passed' if checks and all(checks.values()) else 'failed',
            'version_id': version_id, 'checks': checks}


def duplicate_invoices(ledger):
    groups = defaultdict(list)
    for row in ledger.get('moves', []):
        if row.get('state') != 'posted' or row.get('move_type') not in ('in_invoice', 'out_invoice'):
            continue
        if not row.get('ref'):
            continue
        def relation(value):
            return value[0] if isinstance(value, list) and value else value
        key = (row['move_type'], row['ref'], row.get('invoice_date'),
               relation(row.get('partner_id')), relation(row.get('currency_id')))
        groups[key].append(row['id'])
    # Suspected duplicates require inspection; equality does not prove legitimacy.
    return [{'reference': key[1], 'record_ids': ids} for key, ids in groups.items() if len(ids) > 1]


def preparation_observations(result):
    """Keep blockers visible, not automatically accepted as justified."""
    return [{'kind': row.get('kind'), 'scope': row.get('scope'),
             'state': row.get('state'), 'blockers': row.get('blockers', []),
             'artifact_count': len(row.get('artifacts', [])),
             'blocker_justification': 'requires_source_review' if row.get('blockers') else 'not_applicable'}
            for row in result.get('filing_preparations', [])]


def capability_failures(observed):
    return [name for name, supported in observed.items() if supported is not True]
