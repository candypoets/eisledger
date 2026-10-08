"""Compact final-review inputs; raw audit evidence stays in the durable snapshot."""
from __future__ import annotations
import json
from pathlib import Path


def event_index(event: dict) -> dict:
    return {key: event.get(key) for key in
            ('id', 'caseId', 'kind', 'bucket', 'reason', 'tags', 'parentId')}


def backlog_index(item: dict) -> dict:
    detail = item.get('detail') or {}
    diagnostic = detail.get('diagnostic') or {}
    facts = (diagnostic.get('decisionContext') or {}).get('facts') or {}
    reference = facts.get('reference') or {}
    return {key: item.get(key) for key in
            ('eventId', 'caseId', 'kind', 'status', 'reason', 'owner')} | {
        'reference': reference.get('value') if isinstance(reference, dict) else reference,
        'request': detail.get('request'),
        'sourceRefs': [{'documentId': source.get('documentId'), 'sourceHash': source.get('sourceHash')}
                       for source in item.get('sources', [])],
        'detail_reader_id': item.get('eventId'),
    }


def working_set(snapshot: dict) -> dict:
    """Explicit projection, never copies full content/diagnostics into the prompt."""
    run_id = snapshot.get('jobId')
    current = [event for event in snapshot.get('events', [])
               if event.get('tags', {}).get('run_id') == run_id]
    companies = [event.get('content', {}).get('company')
                 for event in snapshot.get('events', [])
                 if event.get('kind') == 'tenant.context_verified']
    recovery = [event for event in current if event.get('kind') == 'accounting.recovery_decided']
    recovery_ids = {event['id'] for event in recovery}
    accounting = snapshot.get('accounting', {})
    records = [{key: record.get(key) for key in
                ('model', 'id', 'reference', 'ref', 'state', 'move_type', 'amount_total',
                 'currency_id', 'payment_state', 'amount_residual') if key in record}
               for record in accounting.get('records', [])]
    return {
        'jobId': run_id, 'tenantId': snapshot.get('tenantId'),
        'conversation': snapshot.get('conversation'),
        'goal': (snapshot.get('mailInterpretation') or {}).get('goal'),
        'company': next((company for company in reversed(companies) if company), None),
        'accounting': {'records': records, 'reconciliations': accounting.get('reconciliations', []),
                       'artifacts': accounting.get('artifacts', []),
                       'payrollCaseIds': [case.get('id') for case in accounting.get('payrollCases', [])]},
        'accountingComplete': snapshot.get('accountingComplete', False),
        'clientRequests': snapshot.get('clientRequests', []),
        'sourceInventory': snapshot.get('sourceInventory', []),
        'blockedCases': [backlog_index(item) for item in snapshot.get('blockedCases', [])],
        'recoveryResults': [{'targetEventId': event.get('content', {}).get('eventId'),
                             'action': event.get('content', {}).get('action'),
                             'reason': event.get('content', {}).get('reason'),
                             'validationError': event.get('content', {}).get('validationError')}
                            for event in recovery],
        'events': [{'id': event.get('id'), 'kind': event.get('kind'), 'bucket': event.get('bucket')}
                   for event in current if not event.get('kind', '').startswith('accounting.recovery_')],
        # A recovery decision is already listed above and is not itself a
        # verified accounting resolution. Preserve real outcomes separately.
        'resolvedEarlier': [item for item in snapshot.get('resolvedEarlier', [])
                            if item.get('eventId') not in recovery_ids],
        'unmatchedFinding': snapshot.get('unmatchedFinding'),
        'administrativeCorrespondence': snapshot.get('administrativeCorrespondence', []),
        'previousCorrespondence': snapshot.get('previousCorrespondence', [])[-1:],
        'delivery': snapshot.get('delivery'), 'status': snapshot.get('status'),
    }


def write_reader(directory: Path, snapshot: dict) -> None:
    """Readers expose one case/section at a time, with lossless bounded pages."""
    sections = working_set(snapshot)
    sections['blockedDetails'] = snapshot.get('blockedCases', [])
    sections['accountingDetails'] = snapshot.get('accounting', {})
    sections['eventDetails'] = snapshot.get('events', [])
    sections['hints'] = snapshot.get('hints', [])
    sections['previousCorrespondence'] = snapshot.get('previousCorrespondence', [])
    sections['previousDeliveries'] = snapshot.get('previousDeliveries', [])
    sections['administrativeCorrespondence'] = snapshot.get('administrativeCorrespondence', [])
    sections['unmatchedFinding'] = snapshot.get('unmatchedFinding')
    sections['internalBlockers'] = snapshot.get('internalBlockers', [])
    sections['archived'] = snapshot.get('archived', [])
    path = directory / 'reader-data.json'
    path.write_text(json.dumps(sections, ensure_ascii=False))
    path.chmod(0o600)
    # A page is capped at 16 KB, including JSON escaping and pagination metadata.
    reader = directory / 'read.cjs'
    reader.write_text(r'''const fs=require('node:fs'),path=require('node:path');
const [section,offset='0',id]=process.argv.slice(2);
const data=JSON.parse(fs.readFileSync(path.join(__dirname,'reader-data.json'),'utf8'));
if(!Object.hasOwn(data,section))throw Error('Sections: '+Object.keys(data).join(', '));
const value=data[section];let records=Array.isArray(value)?value:[value];
if(id)records=records.filter(row=>row&&(row.eventId===id||row.id===id||row.caseId===id));
const rows=records.flatMap((record,index)=>{
 const text=JSON.stringify(record);if(Buffer.byteLength(text)<12000)return [record];
 const chars=Array.from(text),parts=[];
 for(let start=0;start<chars.length;start+=1200)parts.push(chars.slice(start,start+1200).join(''));
 return parts.map((json_fragment,part)=>({record:index,part,parts:parts.length,json_fragment}));
});
let next=Number(offset);
if(!Number.isSafeInteger(next)||next<0||next>rows.length)throw Error('Invalid offset');
const selected=[];
for(;next<rows.length;next++){
 const result={rows:[...selected,rows[next]],next:next+1<rows.length?next+1:null,total:rows.length};
 if(Buffer.byteLength(JSON.stringify(result))>16000)break;
 selected.push(rows[next]);
}
if(next<rows.length&&!selected.length)throw Error('Record exceeds reader bound');
process.stdout.write(JSON.stringify({rows:selected,next:next<rows.length?next:null,total:rows.length})+'\n');
''')
    reader.chmod(0o600)


def inline_working_set(working: dict, limit: int = 64000) -> dict:
    """Keep small facts inline when one large section needs on-demand reads."""
    result = dict(working)
    deferred = set()
    while len(json.dumps(result, ensure_ascii=False).encode()) > limit:
        choices = [key for key in result if key not in deferred]
        if not choices:
            raise ValueError('Working-set section index exceeds inline bound')
        key = max(choices, key=lambda name: len(json.dumps(result[name], ensure_ascii=False).encode()))
        value = result[key]
        result[key] = {'reader': {'section': key, 'offset': 0},
                       'records': len(value) if isinstance(value, list) else 1}
        deferred.add(key)
    return result
