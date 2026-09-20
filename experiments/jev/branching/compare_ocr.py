"""Compare retained live runs, without any model calls or accounting arithmetic."""
import hashlib
import json
from pathlib import Path
lab=Path(__file__).resolve().parents[1]
read=lambda p:json.loads(p.read_text())
base=lab/'runs/branching-jev-live-v4'
ocr=lab/'runs/branching-jev-tesseract-v1'
a,b=read(base/'report.json'),read(ocr/'report.json')
assert not b['budget']['stopped'] and 'failure' not in b['state']
assert b['employeeRun']['status']['ensure_employee']=='complete'
assert all(s=='complete' for s in b['writeRun']['status'].values())
fixture=read(lab/'runs/mapping-frozen-v5/fixtures.json')[0]
ocr_docs={d['id']:d for d in fixture['sources'] if d['view']=='ocr'}
for i in range(5):
    p=read(ocr/f'{i}-request.json')['packet']['state']['document']
    assert p['id'] in ocr_docs and p['text']==ocr_docs[p['id']]['text']
    assert hashlib.sha256(p['text'].encode()).hexdigest()==p['textSha256']
for f in b['state']['facts'].values():
    s=f['source'];doc=ocr_docs[s['doc']]
    assert doc['text'].encode()[s['startByte']:s['endByte']].decode()==f['value']
    assert s['textSha256']==doc['textSha256']
keys=sorted(set(a['state']['facts'])|set(b['state']['facts']))
changes=[]
for key in keys:
    left=a['state']['facts'].get(key,{}).get('value');right=b['state']['facts'].get(key,{}).get('value')
    if left!=right:changes.append({'field':key,'embedded':left,'tesseract':right})
def stats(directory,result):
    responses=[read(p) for p in directory.glob('*-response.json')]
    return {'calls':result['budget']['calls'],'reportedCostUsd':result['budget']['reportedCost'],'inputTokens':sum(r['usage']['inputTokens'] for r in responses),'selectedSourceFields':len(result['state']['facts']),'employeeId':result['state']['records']['employee']['id'],'contractRecords':len(result['finalContext']['contract']['records']),'taxCardState':result['finalContext']['tax_card']['records'][0]['state'],'nextBranch':read(directory/'post-write-decision.json')['answers']['next']['choice'],'handoffs':[{'node':h['node'],'reason':h['reason']} for h in result['state']['handoffs']]}
summary={'input':'Retained Tesseract eng+fra+deu+ltz text only; no new OCR process, PDF/image or embedded text sent to Jev','embedded':stats(base,a),'tesseract':stats(ocr,b),'valueDifferences':changes,'identicalSelectedValues':len(keys)-len(changes),'unionOfSelectedFields':len(keys),'allOcrSpansVerified':True,'totalExperimentReservations':b['budget']['priorDispatchReservations']+b['budget']['calls'],'totalReservedSpendUsd':b['budget']['reserved'],'interpretation':'Same supported Odoo preparation path on this one synthetic fixture. OCR does not establish a quality improvement; it added whitespace and a January transcription error. No payroll calculation was performed.'}
(ocr/'comparison.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2))
