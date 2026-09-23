"""Release frozen email evidence into the current JS runner on an owned disposable tenant.

Explicit integration only: live Jev/native Odoo, deterministic final prose; no mail.
Use disposable_tenant.py create/cleanup around this command. Never pass a client DB.
"""
import argparse, hashlib, json, os, shutil, subprocess, sys
from pathlib import Path
from scenarios import release_stage
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'src'))
from eisledger.document_extract import prepare_document_inputs
from eisledger.odoo import OdooClient,OdooCredentials
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--manifest',type=Path);p.add_argument('--mock-odoo',action='store_true');p.add_argument('--workspace',type=Path);p.add_argument('--company');p.add_argument('--out',type=Path,required=True)
p.add_argument('--stage-file',type=Path,help='Explicit synthetic extension fixture, with pinned source hashes');p.add_argument('--scenario',required=True);p.add_argument('--stage',type=int,required=True)
p.add_argument('--live-correspondence',action='store_true');p.add_argument('--ocr-root',type=Path);p.add_argument('--files',nargs='*');p.add_argument('--live',action='store_true',required=True);p.add_argument('--handler-concurrency',type=int,choices=range(1,33),default=8)
a=p.parse_args()
node_executable=shutil.which('node')
if not node_executable:raise RuntimeError('Node executable unavailable for event scenario')
if a.ocr_root:
 ocr=a.ocr_root.resolve();os.environ.update(PATH=str(ocr/'usr/bin')+os.pathsep+os.environ['PATH'],LD_LIBRARY_PATH=str(ocr/'usr/lib/x86_64-linux-gnu'),TESSDATA_PREFIX=str(ocr/'usr/share/tesseract-ocr/5/tessdata'),OMP_THREAD_LIMIT='1')
if a.mock_odoo:
 assert not a.manifest and a.workspace and a.company
 m={'tenant':'scenario-'+a.scenario,'database':'mock','workspace':str(a.workspace.resolve()),'companyId':1}
 a.workspace.mkdir(parents=True,exist_ok=True)
else:
 assert a.manifest
 m=json.loads(a.manifest.read_text());root=Path(m['root']).resolve()
 assert m['phase']=='ready'
 if m['createdBy']=='eisledger-event-test-controller-v1':
  environment=json.loads(Path(m['environment']).read_text())
  assert environment['owner']==m['createdBy'] and environment['root']==str(root)
  owned=environment['tenants'][m['tenant']]
  assert owned['state']=='acquired' and owned['run']==m['run'] and owned['database']==m['database']
 else:
  assert m['createdBy']=='jev-branching-lab' and root.parent==Path('/srv') and root.name.startswith('eisledger-jev-disposable-')
 assert m['database']=='acct_'+m['tenant'] and Path(m['workspace']).resolve().is_relative_to(root)
 assert Path(m['secret']).resolve().is_relative_to(root)
if a.stage_file:
 stage=json.loads(a.stage_file.read_text())
 for source in stage['documents']:
  source_path=(a.stage_file.parent/source['path']).resolve()
  assert source_path.is_relative_to(a.stage_file.parent.resolve())
  assert hashlib.sha256(source_path.read_bytes()).hexdigest()==source['sha256']
  source['path']=str(source_path)
else:stage=release_stage(a.scenario,a.stage)
sources=stage['documents']
if a.files:
 assert set(a.files)<=set(d['name'] for d in sources);sources=[d for d in sources if d['name'] in a.files]
a.out.mkdir(parents=True,exist_ok=False);workspace=Path(m['workspace']);attachments=[]
job_id=f'event-scenario-{a.scenario}-{stage["stage_key"]}-{a.out.name}'
for source in sources:
 data=Path(source['path']).read_bytes();rel=Path('inbox')/job_id/source['name'];dest=workspace/rel;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
 attachments.append(dict(filename=source['name'],stored_path=str(rel),sha256=source['sha256'],size=len(data),content_type='text/csv' if source['name'].endswith('.csv') else 'application/pdf'))
job={'id':job_id,'tenant':{'id':m['tenant'],'odoo_database':m['database'],'odoo_provisioner':'live'},'message':{'external_message_id':f'<{job_id}@synthetic.invalid>','subject':f'{a.scenario} {stage["stage_key"]}','body':stage['message'],'attachments':attachments}}
job_path=a.out/'job.json';job_path.write_text(json.dumps(job));prepare_document_inputs(job,workspace,a.out)
if a.mock_odoo:
 company={'name':a.company,'vat':False,'fiscalyear_last_month':12,'fiscalyear_last_day':31};ledger_id='mock:'+m['tenant']
else:
 c=OdooClient(OdooCredentials.from_file(Path(m['secret']),expected_tenant_id=m['tenant'],expected_database=m['database']))
 company=c.execute_kw('res.company','read',[[m['companyId']],['name','vat','fiscalyear_last_day','fiscalyear_last_month']])[0]
 ledger_id=c.execute_kw('ir.config_parameter','get_param',['database.uuid'])
config={'codexExecutable':shutil.which('codex'),'liveCorrespondence':a.live_correspondence,'probe':'disposable-event-scenario/v1','mockOdoo':a.mock_odoo,'concurrency':a.handler_concurrency,'out':str(a.out.resolve()),'jobPath':str(job_path.resolve()),'workspace':str(workspace),'company':{'name':company['name'],'vat':company['vat'],'fiscalYearEnd':{'month':int(company['fiscalyear_last_month']),'day':company['fiscalyear_last_day']}},'identity':{'tenantId':m['tenant'],'ledgerId':ledger_id,'companyId':m['companyId']}}
(a.out/'config.json').write_text(json.dumps(config));(a.out/'released-sources.json').write_text(json.dumps({**stage,'documents':sources,'selection':a.files or None},indent=2))
env={**os.environ,'EISLEDGER_PYTHON':sys.executable}
if not a.mock_odoo:env.update(EISLEDGER_ODOO_SECRET=m['secret'],EISLEDGER_TENANT_ID=m['tenant'],EISLEDGER_ODOO_DATABASE=m['database'])
subprocess.run([node_executable,'--experimental-sqlite',str(ROOT/'experiments/jev/workflows/event_scenario_live.mjs'),str(a.out/'config.json')],env=env,cwd=ROOT,check=True)
