"""Explicit live-Jev corpus probe through the new email/event/vault/final handler path.

Native context is mocked and final prose is deterministic. Nothing is delivered.
Only input text is released to the runner; expected labels stay outside it.
"""
import argparse,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);p.add_argument('--live',action='store_true',required=True);a=p.parse_args()
a.out.mkdir(parents=True,exist_ok=False)
fixtures=[json.loads(line) for line in (ROOT/'experiments/jev/fixtures/cases.jsonl').read_text().splitlines() if line.strip()]
summary=[]
for fixture in [f for f in fixtures if f['task']=='email']:
 out=a.out/fixture['id'];workspace=out/'workspace';workspace.mkdir(parents=True)
 job={'id':fixture['id'],'tenant':{'id':fixture['id']},'message':{'external_message_id':f'<{fixture["id"]}@scenario.invalid>','subject':'Frozen email corpus','body':fixture['input']['text'],'attachments':[]}}
 job_path=out/'job.json';job_path.write_text(json.dumps(job));(out/'document-extraction.json').write_text(json.dumps({'version':2,'attachments':[]}))
 config={'probe':'disposable-event-scenario/v1','mockOdoo':True,'out':str(out.resolve()),'jobPath':str(job_path.resolve()),'workspace':str(workspace.resolve()),'company':{'name':'Fictional Office SARL'},'identity':{'tenantId':fixture['id'],'ledgerId':'mock:'+fixture['id'],'companyId':1}}
 config_path=out/'config.json';config_path.write_text(json.dumps(config))
 with (out/'runner.log').open('w') as log:
  code=subprocess.run(['node','--experimental-sqlite',str(ROOT/'experiments/jev/workflows/event_scenario_live.mjs'),str(config_path)],cwd=ROOT,stdout=log,stderr=log).returncode
 result=json.loads((out/'result.json').read_text()) if (out/'result.json').is_file() else {}
 summary.append({'fixture':fixture['id'],'exitCode':code,'complete':result.get('execution',{}).get('complete'),'reply':bool(result.get('replyPath')),'routing':result.get('snapshot',{}).get('routing'),'blockers':result.get('snapshot',{}).get('internalBlockers'),'probe':result.get('probe')})
(a.out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))
if any(x['exitCode'] for x in summary):sys.exit(1)
