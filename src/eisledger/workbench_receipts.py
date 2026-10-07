"""Select native receipts from public apply/status/helper envelopes, no inference."""
import re
from copy import deepcopy


def saved_apply_brief(value,operations,reference):
    """Collapse only inputs proven by the exact native verified operation."""
    from .accounting_workbench import transport_contract
    try:
        rows=native_receipts(value)
        selected={op['key']:op for op in operations}
        if set(selected)!={row['key'] for row in rows}:
            raise ValueError('Native keys differ from requested operation keys')
        output=[];source_hashes={}
        for receipt in rows:
            op=selected[receipt['key']]
            if receipt['request_sha256']!=transport_contract().digest(op):
                raise ValueError('Native request digest differs from exact operation')
            if receipt['state']!='verified':
                output.append(deepcopy(receipt))
                continue
            if len(receipt['readbacks'])!=len(op['verify']):
                raise ValueError('Native readback/check inventory differs')
            for source in receipt['sources']:
                if source['reference'] in source_hashes and source_hashes[source['reference']]!=source['sha256']:
                    raise ValueError('Source reference has conflicting retained hashes')
                source_hashes[source['reference']]=source['sha256']
            row={k:deepcopy(receipt[k]) for k in ('key','state','request_sha256')}
            row.update({k: deepcopy(receipt[k]) for k in ('operation_id', 'source_coverage') if k in receipt})
            row['source_refs']=[s['reference'] for s in receipt['sources']]
            row['readbacks']=[]
            for readback,check in zip(receipt['readbacks'],op['verify']):
                if readback['model']!=check['model'] or not isinstance(readback['records'],list):
                    raise ValueError('Native model/readback contract differs')
                compared=set(check['expected'])
                records=[]
                for record in readback['records']:
                    if not isinstance(record,dict) or type(record.get('id')) is not int or record['id']<=0 or not compared<=set(record):
                        raise ValueError('Native identity/verified input fields absent')
                    records.append({k:deepcopy(v) for k,v in record.items() if k=='id' or k not in compared})
                row['readbacks'].append({'model':readback['model'],
                    'verified_expected_fields':sorted(compared),
                    'observed_fields':sorted({key for record in records for key in record if key!='id'}),
                    'records':records})
            output.append(row)
        return {'saved':reference,'receipt_summaries':output,'source_hashes':source_hashes,
            'semantics':'verified_expected_fields passed native equality checks against this exact request; their values remain in saved evidence. observed_fields are returned values, not source comparisons. Sol assesses source selection and treatment. Reuse these readbacks while unaffected by later work; inspect missing saved fields locally, query Odoo only for missing or changed state. A verified operation does not prove all source items were processed. Audit/recovery use the full saved file.'}
    except (ValueError,KeyError,TypeError):
        return {'saved':reference,'native':deepcopy(value),'projection':'full_evidence_fallback',
            'reason':'Native receipt/request shape not proven for compact projection; no verification, retry or accounting outcome inferred.'}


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
