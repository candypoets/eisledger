"""Latest native source-review observations, using native operation order."""
from copy import deepcopy


def unresolved_coverage(observations):
    latest = {}
    unordered = []
    for receipt, evidence in observations:
        if receipt['state'] != 'verified':
            continue
        sequence = receipt.get('operation_id')
        for record in receipt.get('source_coverage', []):
            for group, review in record['groups'].items():
                item = {'evidence': deepcopy(evidence), 'receipt': deepcopy(receipt),
                        'kind': 'source_completeness', 'model': record['model'], 'id': record['id'],
                        'group': group, 'review': deepcopy(review)}
                key = (record['model'], record['id'], group)
                if type(sequence) is not int or sequence <= 0:
                    # Unordered historical observations cannot certify a correction.
                    if review['state'] != 'accounted': unordered.append(item)
                    continue
                old = latest.get(key)
                if old is None or sequence > old['receipt']['operation_id']:
                    latest[key] = item
                elif sequence == old['receipt']['operation_id'] and review != old['review']:
                    raise ValueError('Conflicting source coverage for one native operation')
    return sorted([row for row in latest.values() if row['review']['state'] != 'accounted'] + unordered,
                  key=lambda row: (row['model'], row['id'], row['group'], row['receipt']['key']))
