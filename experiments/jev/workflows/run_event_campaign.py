"""Seven isolated accounts in parallel; eight sequential fixture emails each.

Host lab controller only. No mail delivery. Progress and evidence survive failure.
Create OUT/STOP to drain active emails and prevent admission of the next stage.
"""
import sqlite3
from campaign_failures import active_failed_ids
import argparse, collections, concurrent.futures, datetime, hashlib, importlib.util, json, os, shutil, subprocess, sys, threading, time
from pathlib import Path
from scenarios import SCENARIOS, PACK, release_stage
ROOT=Path(__file__).resolve().parents[3]
spec=importlib.util.spec_from_file_location('event_environment',ROOT/'scripts/odoo_test_env.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
from verify_event_vault import verify_vault
from verify_event_links import verify_reconciled_outcomes
from evaluate_event_stage import evaluate_stage
from event_envelope_assertions import verify_immutable_envelopes
from campaign_resume import resume_campaign
from snapshot import capture
from report_request_assertions import missing_requested_reports
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--root',type=Path,required=True);parser.add_argument('--out',type=Path,required=True);parser.add_argument('--ocr-root',type=Path,required=True)
parser.add_argument('--emails',type=int,choices=range(1,9),default=8)
parser.add_argument('--resume-from',type=Path,help='Prior campaign with a validated contiguous checkpoint for every scenario')
parser.add_argument('--start-email',type=int,choices=range(1,9),help='One-based next email; requires --resume-from when greater than one')
parser.add_argument('--handler-concurrency',type=int,choices=range(1,33),default=8,
                    help='Accounting handler limit per tenant job; vault remains serial')
args=parser.parse_args()
if not args.resume_from and args.start_email not in (None,1):parser.error('--start-email requires a retained campaign via --resume-from')
node=shutil.which('node')
if not node or subprocess.run([node,'--experimental-sqlite','-e','require("node:sqlite")'],
                              capture_output=True).returncode:
 parser.error('Node with built-in SQLite support is required before allocating tenants')
ocr=args.ocr_root.resolve()
if not (ocr/'usr/bin/tesseract').is_file():parser.error('OCR root has no usr/bin/tesseract')
ocr_env={**os.environ,'LD_LIBRARY_PATH':str(ocr/'usr/lib/x86_64-linux-gnu')}
if subprocess.run([str(ocr/'usr/bin/tesseract'),'--version'],env=ocr_env,
                  capture_output=True).returncode:parser.error('OCR root tesseract cannot load its libraries')
args.out.mkdir(parents=True,exist_ok=False)
lock=threading.Lock();progress={};started=time.monotonic()
def log(scenario,**fields):
 with lock:
  progress.setdefault(scenario,{}).update(fields)
  module.save(args.out/'progress.json',{'updated':datetime.datetime.now(datetime.timezone.utc).isoformat(),'elapsedSeconds':round(time.monotonic()-started,1),'scenarios':progress})
  with (args.out/'progress.jsonl').open('a') as f:f.write(json.dumps({'scenario':scenario,**fields})+'\n')
  print(json.dumps({'scenario':scenario,**fields}),flush=True)
def control(*argv):
 return [sys.executable,str(ROOT/'scripts/odoo_test_env.py'),'--root',str(args.root),*argv]
def native_snapshot(manifest):
 env=module.Environment(args.root);c=env.client(manifest['tenant']);result={}
 for model,fields in [('account.move',['id','move_type','state','ref','amount_total','amount_residual','payment_state','currency_id']),('account.bank.statement.line',['id','date','payment_ref','amount','is_reconciled','currency_id']),('hr.payslip',['id','state'])]:
  try:result[model]={'count':c.execute_kw(model,'search_count',[[]]),'rows':c.execute_kw(model,'search_read',[[]],{'fields':fields,'limit':1000,'order':'id'})}
  except Exception as error:result[model]={'errorType':type(error).__name__}
 return result
# Verify every source before any allocation. Only coordinator sees future stages.
for scenario in SCENARIOS:
 for stage in range(8):release_stage(scenario,stage)
code={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for base in ['packages/tenant-workflows','packages/workflow-runtime'] for p in (ROOT/base).rglob('*.mjs') if 'node_modules' not in p.parts}
module.save(args.out/'baseline.json',{'fixturePack':str(PACK),'commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'codeHashes':code,'handlerConcurrency':args.handler_concurrency,'mode':'native Odoo, live Jev, live Codex final drafting; direct email-job intake, no mailbox transport/delivery'})
manifests={};retained={};start_email=1
if args.resume_from:
 start_email,retained=resume_campaign(args.resume_from,args.root,SCENARIOS,PACK,capture,args.start_email)
 if start_email>args.emails:raise ValueError('Resume starts after the requested final email')
 module.save(args.out/'resume.json',{'from':str(args.resume_from.resolve()),'startEmail':start_email})
for scenario in SCENARIOS:
 if retained:
  manifest=retained[scenario]['manifest'];manifests[scenario]=manifest
  log(scenario,state='ready',run=manifest['run'],tenant=manifest['tenant'],resumedAfter=start_email-1)
  continue
 name=args.out.name+'-'+scenario;company=json.loads((PACK/scenario/'manifest.json').read_text())['company']
 log(scenario,state='allocating')
 run=subprocess.run(control('acquire',name,'--company',company),cwd=ROOT,capture_output=True,text=True)
 if run.returncode:raise RuntimeError('Tenant allocation failed: '+scenario)
 manifest=json.loads((args.root/'runs'/name/'tenant.json').read_text());manifests[scenario]=manifest;log(scenario,state='ready',run=name,tenant=manifest['tenant'])
gate=threading.Barrier(len(SCENARIOS)); stop=threading.Event()
def scenario_run(scenario):
 manifest=manifests[scenario];rows=list(retained[scenario]['stages']) if retained else [];prior_envelopes=verify_immutable_envelopes(manifest['workspace'],{}) if retained else {}
 for index in range(start_email-1,args.emails):
  if (args.out/'STOP').exists():stop.set();gate.abort()
  if stop.is_set():break
  stage=release_stage(scenario,index);label=f'email-{index+1:02d}-{stage["stage_key"]}';out=args.root/'runs'/manifest['run']/label
  log(scenario,state='running',email=index+1,stage=stage['stage_key'],attachments=len(stage['documents']))
  start=time.monotonic()
  with (args.out/f'{scenario}-{index+1:02d}.controller.log').open('w') as f:
   process=subprocess.run(control('run',manifest['run'],'--scenario',scenario,'--stage',str(index),'--label',label,'--ocr-root',str(args.ocr_root),'--handler-concurrency',str(args.handler_concurrency),'--live-correspondence'),cwd=ROOT,stdout=f,stderr=f)
  row={'email':index+1,'stage':stage['stage_key'],'attachments':len(stage['documents']),'exitCode':process.returncode,'seconds':round(time.monotonic()-start,2),'out':str(out)}
  if (out/'result.json').exists():
   d=json.loads((out/'result.json').read_text());snapshot=d['snapshot'];events=snapshot['events'];job=snapshot['jobId'];current=[e for e in events if e['tags'].get('run_id')==job]
   envelopes=verify_immutable_envelopes(manifest['workspace'],prior_envelopes)
   module.save(out/'immutable-envelopes.json',envelopes)
   # All seven frozen onboarding emails explicitly request both preparations.
   # Record existence is insufficient if routing silently loses that request.
   row['missingRequestedVaultKinds']=missing_requested_reports(events,['vat','year_end'])
   row['immutablePriorEventsVerified']=len(prior_envelopes);prior_envelopes=envelopes
   opening_hashes={doc['sha256'] for doc in stage['documents'] if Path(doc['name']).name=='opening.pdf'}
   row['missingOpeningRoutes']=[digest for digest in opening_hashes if not any(e['kind']=='opening_balance.received' and e['content'].get('sourceHash')==digest for e in events)]
   row.update(engineComplete=d['execution']['complete'],reply=bool(d.get('replyPath')),replyPath=d.get('replyPath'),jev=d['probe']['budget'],accountInterpretations=d['probe'].get('accountInterpretations'),peakParallelJev=d['probe']['peakParallelJev'],newKinds=dict(collections.Counter(e['kind'] for e in current)),newBuckets=dict(collections.Counter(e['bucket'] for e in current)),backlog=dict(collections.Counter((e['kind']+' / '+str(e['reason'])) for e in events if e['bucket'] in ['failed','replayable','ready'])),resolvedEarlier=snapshot['resolvedEarlier'],clientRequests=snapshot['clientRequests'])
  native=native_snapshot(manifest);module.save(out/'native-after.json',native);row['nativeCounts']={k:v.get('count',v.get('errorType')) for k,v in native.items()}
  from jev_request_profile import profile
  request_profile=profile(out/'jev',Path(manifest['workspace'])/'internal/workflows/registry.sqlite')
  module.save(out/'jev-request-profile.json',request_profile)
  row['jevRequestProfile']={key:request_profile[key] for key in ['dispatches','initialDecisions','retries','identicalInitialRepeats','contextReuseHits']}
  row['recordComparison']=evaluate_stage(manifest,PACK/scenario,index,out)
  if (out/'result.json').exists():
   links=verify_reconciled_outcomes(events,job,json.loads((out/'native-complete.json').read_text()))
   module.save(out/'native-reconciliation-links.json',links)
   row['nativeReconciliation']={key:value for key,value in links.items() if key!='links'}
  row['recordFailures']=any(row['recordComparison']['counts'][key] for key in ['missing','duplicate','mismatch']) or bool(row.get('nativeReconciliation',{}).get('unverifiedOutcomes'))
  if (out/'result.json').exists():
   row['vault']=verify_vault(module.Environment(args.root),manifest,d,out)
   with sqlite3.connect((Path(manifest['workspace'])/'internal/workflows/registry.sqlite').as_uri()+'?mode=ro',uri=True) as db: failures=active_failed_ids(db)
   row['failedHandlers']=[{'id':e['id'],'kind':e['kind'],'reason':e['reason']} for e in events if e['id'] in failures]
  rows.append(row);module.save(args.out/(scenario+'.json'),{'scenario':scenario,'manifest':manifest,'stages':rows})
  log(scenario,state='email_finished',**row)
  reply_path=Path(row['replyPath']) if row.get('replyPath') else None
  valid_reply=False
  if reply_path and reply_path.is_file():
   reply=json.loads(reply_path.read_text());valid_reply=bool(reply.get('subject','').strip() and reply.get('body','').strip())
  if process.returncode or not row.get('engineComplete') or not valid_reply or row.get('failedHandlers') or row.get('recordFailures') or row.get('missingOpeningRoutes') or row.get('missingRequestedVaultKinds') or row.get('vault',{}).get('missingOriginals') or not row.get('vault',{}).get('correspondenceAvailable'):
   stop.set();gate.abort();log(scenario,state='stopped_for_inspection',email=index+1)
   break
  if (args.out/'STOP').exists():
   stop.set();gate.abort();log(scenario,state='stopped_for_inspection',email=index+1,reason='operator_stop_file');break
  try:gate.wait()
  except threading.BrokenBarrierError:break
 log(scenario,state='finished',emails=len(rows))
 return {'scenario':scenario,'stages':rows}
results=[]
with concurrent.futures.ThreadPoolExecutor(max_workers=7) as pool:
 futures={pool.submit(scenario_run,s):s for s in SCENARIOS}
 for f in concurrent.futures.as_completed(futures):
  try:results.append(f.result())
  except Exception as error:stop.set();gate.abort();log(futures[f],state='harness_failed',errorType=type(error).__name__,error=str(error));results.append({'scenario':futures[f],'error':str(error)})
module.save(args.out/'summary.json',{'elapsedSeconds':time.monotonic()-started,'results':results})

if any(len(r.get('stages',[]))!=args.emails or r.get('error') or any(s.get('failedHandlers') or s.get('recordFailures') or s.get('missingOpeningRoutes') or s.get('missingRequestedVaultKinds') or s.get('exitCode') or not s.get('engineComplete') or not s.get('vault',{}).get('correspondenceAvailable') or s.get('vault',{}).get('missingOriginals') for s in r.get('stages',[])) for r in results):raise SystemExit(1)
