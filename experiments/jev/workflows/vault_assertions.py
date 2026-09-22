"""Independent lab assertions over published bytes and current native ledger data."""
from collections import Counter
import json


def verify_generated_downloads(events, downloads):
    available = {(item['path'], item['sha256']) for item in downloads}
    expected = {(item['path'], item['sha256'])
                for event in events
                if event['kind'] == 'vault.artifact_published' and event['bucket'] == 'finalized'
                for item in event['content'].get('artifacts', [])}
    missing = sorted(expected - available)
    assert not missing, f'Generated artifacts missing from vault downloads: {missing}'
    return len(expected)


def verify_ledger_projection(entries, native_rows, accounts):
    """Compare native values directly, including multiplicity; do no accounting math."""
    by_id = {row['id']: row for row in accounts}
    fields = ('date', 'move', 'account_code', 'account_name', 'partner', 'label',
              'debit', 'credit', 'balance', 'currency')
    expected = []
    for row in native_rows:
        account = by_id[row['account_id'][0]]
        expected.append(dict(date=row['date'], move=row['move_name'] or '',
                             account_code=str(account['code']), account_name=account['name'],
                             partner=row['partner_id'][1] if row['partner_id'] else '',
                             label=row['name'] or '', debit=row['debit'], credit=row['credit'],
                             balance=row['balance'],
                             currency=row['currency_id'][1] if row['currency_id'] else ''))
    def signature(row):
        return json.dumps([row[key] for key in fields], ensure_ascii=False)
    assert Counter(map(signature, entries)) == Counter(map(signature, expected)), \
        'Vault ledger values differ from current native posted entries'
    return len(expected)
