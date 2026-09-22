"""Three synthetic emails through real extraction, JS handlers, Jev and owned native Odoo."""
import argparse,hashlib,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
p=argparse.ArgumentParser();p.add_argument('--manifest',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--ocr-root',type=Path,required=True);p.add_argument('--resume-from',type=int,choices=[0,1,2,3],default=0);a=p.parse_args()
a.out.mkdir(parents=True,exist_ok=a.resume_from>0)
scenario=json.loads((ROOT/'experiments/jev/fixtures/workforce/scenario.json').read_text())
def pdf(text):
 # Minimal textual PDF; production extraction and rendered-page verification
 # still run normally. No fabricated extraction manifests.
 lines=text.splitlines();escape=lambda s:s.replace('\\','\\\\').replace('(','\\(').replace(')','\\)')
 stream=('BT /F1 11 Tf 40 800 Td 14 TL '+' '.join('('+escape(line)+') Tj T*' for line in lines)+' ET').encode()
 objects=[b'<< /Type /Catalog /Pages 2 0 R >>',b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',b'<< /Length '+str(len(stream)).encode()+b' >>\nstream\n'+stream+b'\nendstream']
 data=b'%PDF-1.4\n';offsets=[0]
 for i,obj in enumerate(objects,1):offsets.append(len(data));data+=str(i).encode()+b' 0 obj\n'+obj+b'\nendobj\n'
 xref=len(data);data+=b'xref\n0 6\n0000000000 65535 f \n'+b''.join(f'{n:010d} 00000 n \n'.encode() for n in offsets[1:]);return data+b'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n'+str(xref).encode()+b'\n%%EOF\n'
results=json.loads((a.out/'results.json').read_text()) if a.resume_from else []
assert len(results)==a.resume_from
for i,stage in enumerate(scenario['stages']):
 if i<a.resume_from:continue
 filename=stage['stage_key']+'.pdf';source=a.out/filename;source.write_bytes(pdf(stage['text']))
 fixture={**stage,'documents':[{'name':filename,'path':filename,'sha256':hashlib.sha256(source.read_bytes()).hexdigest()}]};stage_file=a.out/(stage['stage_key']+'.json');stage_file.write_text(json.dumps(fixture))
 out=a.out/f'{i+1:02d}-{stage["stage_key"]}'
 command=[sys.executable,str(ROOT/'experiments/jev/workflows/run_event_scenario.py'),'--manifest',str(a.manifest),'--out',str(out),'--scenario','workforce','--stage',str(i),'--stage-file',str(stage_file),'--ocr-root',str(a.ocr_root),'--live','--live-correspondence']
 with (a.out/(stage['stage_key']+'.log')).open('w') as log:result=subprocess.run(command,cwd=ROOT,stdout=log,stderr=log)
 if result.returncode:raise RuntimeError('Fixture failed: '+stage['stage_key'])
 d=json.loads((out/'result.json').read_text());events=d['snapshot']['events'];pending=[e for e in events if e['kind']=='vault.report_inputs_requested' and e['bucket']=='replayable']
 records=[e for e in events if e['kind']=='workforce.evidence_recorded'];artifacts=d['snapshot']['accounting']['artifacts']
 row={'stage':stage['stage_key'],'pendingAnnual':len(pending),'workforceRecords':[e['content'] for e in records],'artifacts':len(artifacts),'reply':d['replyPath']};results.append(row)
 (a.out/'results.json').write_text(json.dumps(results,indent=2));print(json.dumps(row),flush=True)
 if i<2:assert any(e['reason']=='average_staff_required' for e in pending), 'Point headcount must not resolve annual staff'
 if i==1:assert any(e['content']['metric']=='point_headcount' for e in records)
 if i==2:assert not pending and len(artifacts)>=3 and any(e['content']['metric']=='annual_average' for e in records)

# Verify the native facts and cross-email provenance, not only returned events.
d=json.loads((a.out/'03-annual_average'/'result.json').read_text());events=d['snapshot']['events']
import importlib.util
spec=importlib.util.spec_from_file_location('workforce_lab',ROOT/'scripts/odoo_test_env.py')
lab=importlib.util.module_from_spec(spec);spec.loader.exec_module(lab)
manifest=json.loads(a.manifest.read_text());env=lab.Environment(Path(manifest['root']))
assert manifest['createdBy']==lab.OWNER
assert env.read()['tenants'][manifest['tenant']]['run']==manifest['run']
rpc=env.client(manifest['tenant']).execute_kw
facts=rpc('eisledger.workforce.evidence','search_read',[[]],{'fields':['metric','period_start','period_end','value','source_sha256','source_reference']})
assert len(facts)==2 and {(r['metric'],r['value']) for r in facts}=={('point_headcount',4),('annual_average',2.5)}
annual=rpc('lu.annual.accounts','search_read',[[]],{'fields':['period_start','period_end','average_staff','average_staff_confirmed']})
assert len(annual)==1 and annual[0]['average_staff']==2.5 and annual[0]['average_staff_confirmed']
assert not [e for e in events if e['bucket']=='failed']
resolved=[e for e in events if e.get('tags',{}).get('resolved_event_id') and e['kind']=='vault.report_computed']
assert resolved and all(e['tags'].get('unblocked_by') for e in resolved)
assert any(e['tags']['run_id']!=next(old['tags']['run_id'] for old in events if old['id']==e['tags']['resolved_event_id']) for e in resolved)
native={'facts':facts,'annualDrafts':annual,'resolvedReports':[{'id':e['id'],'tags':e['tags']} for e in resolved]}
(a.out/'native-verification.json').write_text(json.dumps(native,indent=2))
print('PASS: native workforce facts, one report draft and cross-email resolution provenance',flush=True)
