"""Select native receipts from public apply/status/helper envelopes, no inference."""
import re


def native_receipts(value):
    if not isinstance(value,dict):
        raise ValueError('Select a native workbench apply or exact-key status receipt file')
    if 'receipts' in value:
        rows=value['receipts']
    else:
        operations=value.get('operations')
        if operations is None and isinstance(value.get('receipt'),dict):operations=[value['receipt']]
        if not isinstance(operations,list) or not 1<=len(operations)<=100:
            raise ValueError('Select native receipts or status --key KEY, not raw event history')
        rows=[]
        for operation in operations:
            if not isinstance(operation,dict) or not isinstance(operation.get('receipt'),dict):
                raise ValueError('Native status omits readbacks unless exact --key KEY is selected')
            receipt=operation['receipt']
            if any(operation.get(k)!=receipt.get(k) for k in ('key','state','request_sha256')):
                raise ValueError('Native status metadata differs from its exact receipt')
            rows.append(receipt)
    if not isinstance(rows,list) or not 1<=len(rows)<=100:
        raise ValueError('Select 1..100 actual native receipts, not null or event history')
    seen=set()
    for row in rows:
        if (not isinstance(row,dict) or not isinstance(row.get('key'),str) or row['key'] in seen
                or row.get('state') not in {'verified','blocked'} or not isinstance(row.get('request_sha256'),str)
                or not re.fullmatch(r'[0-9a-f]{64}',row['request_sha256'])
                or not isinstance(row.get('sources'),list) or not row['sources']):
            raise ValueError('Native receipts require distinct actual keys, state, request hash and sources')
        if any(not isinstance(s,dict) or not isinstance(s.get('reference'),str) or not s['reference']
               or not isinstance(s.get('sha256'),str) or not re.fullmatch(r'[0-9a-f]{64}',s['sha256']) for s in row['sources']):
            raise ValueError('Native source receipts require retained reference and exact SHA-256')
        if row['state']=='verified' and not isinstance(row.get('readbacks'),list):
            raise ValueError('Verified native receipt needs its actual readbacks')
        seen.add(row['key'])
    return rows
