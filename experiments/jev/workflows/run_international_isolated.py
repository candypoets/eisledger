"""Fresh dedicated Odoo server for the synthetic international performance replay."""
import json,secrets,subprocess,sys,time,shutil,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];LAB=ROOT/'experiments/jev';PY='/root/code/eisledger/.venv/bin/python'
OUT=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else LAB/'runs/international-row-parallel-v1';OUT.mkdir(mode=0o700)
run_dir=OUT/'international';run_dir.mkdir()
name='jev-international-'+secrets.token_hex(5);tenant='tnt_'+secrets.token_hex(10);db='acct_'+tenant
private=Path('/srv')/name;private.mkdir(mode=0o700);(private/'workspace').mkdir()
image=subprocess.check_output(['docker','inspect','odoo-app','--format','{{.Config.Image}}'],text=True).strip()
intake=LAB/'runs/scenario-comparison-v1/full-year-intake/international'
company=json.loads((intake/'stage-0/0-request.json').read_text())['packet']['state']['tenantCompany']['name']
seed={'tenant_id':tenant,'database':db,'username':'agent@synthetic.invalid','password':secrets.token_urlsafe(32),'admin_username':'admin@synthetic.invalid','admin_password':secrets.token_urlsafe(32),'company':{'name':company,'email':'synthetic@example.invalid'}}
seed_path=private/'seed.json';seed_path.write_text(json.dumps(seed));seed_path.chmod(0o644)
pg=name+'-pg';volume=name+'-files';server=name+'-server'
life={'createdBy':'jev-branching-lab','phase':'provisioning','tenant':tenant,'database':db,'companyId':1,'workspace':str(private/'workspace'),'secret':str(private/'credentials.json'),'image':image,'network':name,'server':server,'postgres':pg,'productionTouched':False}
manifest=OUT/'tenant-lifecycle.json'
def retain():manifest.write_text(json.dumps(life,indent=2)+'\n')
def run(args,**kwargs):return subprocess.run(args,check=True,**kwargs)
def command(args,container):
 return ['docker','run','-i','--name',container,'--network',name,'-v',str(ROOT/'odoo_addons')+':/mnt/extra-addons:ro','-v',str(seed_path)+':/run/tenant.json:ro','-v',volume+':/var/lib/odoo','-e','EISLEDGER_TENANT_CONFIG=/run/tenant.json','--entrypoint','odoo',image,*args,'--db_host',pg,'--db_user','odoo','--db_password','synthetic-only','-d',db,'--addons-path=/mnt/extra-addons,/usr/lib/python3/dist-packages/odoo/addons','--workers=0','--max-cron-threads=0','--log-level=warn']
retain()
try:
 run(['docker','network','create',name],stdout=subprocess.DEVNULL)
 run(['docker','volume','create',volume],stdout=subprocess.DEVNULL)
 run(['docker','run','-d','--name',pg,'--network',name,'--tmpfs','/var/lib/postgresql/data','-e','POSTGRES_USER=odoo','-e','POSTGRES_PASSWORD=synthetic-only','postgres:15-alpine'],stdout=subprocess.DEVNULL)
 for _ in range(120):
  if subprocess.run(['docker','exec',pg,'pg_isready','-U','odoo'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0:break
  time.sleep(.5)
 with (OUT/'install.log').open('w') as log:
  for modules in ['base,eisledger_company_seed','account,l10n_lu,l10n_lu_ecdf,l10n_lu_ecdf_annual_accounts,eisledger_authority_evidence,eisledger_lu_payroll,eisledger_agent_access,currency_rate_update','eisledger_bank_reconcile']:
   cmd=command(['-i',modules,'--without-demo=all','--stop-after-init','--no-http'],name+'-init');cmd.insert(3,'--rm');run(cmd,stdout=log,stderr=subprocess.STDOUT)
 cmd=command(['--http-interface=0.0.0.0','--http-port=8069','--no-database-list'],server)
 cmd[2:3]=['-d','-p','127.0.0.1::8069'];run(cmd,stdout=subprocess.DEVNULL)
 port=subprocess.check_output(['docker','port',server,'8069'],text=True).strip().rsplit(':',1)[1];url='http://127.0.0.1:'+port
 credentials={k:seed[k] for k in ['tenant_id','database','username','password']};credentials['url']=url
 Path(life['secret']).write_text(json.dumps(credentials));Path(life['secret']).chmod(0o600)
 for _ in range(120):
  try:
   urllib.request.urlopen(url+'/web/login',timeout=2).close();break
  except Exception:time.sleep(.5)
 life.update(phase='ready',url=url);retain()
 prior=LAB/'runs/international-parallel-32-v1/international/execution/interrupted-report.json'
 config={'manifest':str(manifest),'priorReport':str(prior),'out':str(run_dir/'execution'),'intakeDirectory':str(intake),'stageCount':len(list(intake.glob('stage-*-inputs.json'))),'transactionConcurrency':32,'bankRowConcurrency':32,'odooRpcConcurrency':8,'maxTotalCalls':50000,'maxTotalReserved':15,'retryPolicy':{'maxRetries':6,'baseDelayMs':1000,'maxDelayMs':30000,'baseTimeoutMs':30000,'maxTimeoutMs':60000}}
 configpath=run_dir/'config.json';configpath.write_text(json.dumps(config,indent=2))
 print(json.dumps({'phase':'ready','tenant':tenant,'concurrency':32,'rowConcurrency':32}),flush=True)
 try:
  with (OUT/'runner.log').open('w') as log:run(['node',str(LAB/'workflows/year_execution_live.mjs'),str(configpath)],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
 finally:
  run([PY,str(LAB/'evaluation/snapshot.py'),str(manifest),str(run_dir/'odoo-snapshot.json')],cwd=ROOT)
  run([PY,str(LAB/'evaluation/state_expectations.py'),'/srv/eisledger-test-library/accounting/full-year-20260915-complete/international/private-expectations.json',str(run_dir/'odoo-snapshot.json'),str(run_dir/'expected-state-comparison.json')],cwd=ROOT)
finally:
 with (OUT/'server.log').open('w') as log:subprocess.run(['docker','logs',server],stdout=log,stderr=subprocess.STDOUT)
 for container in [server,name+'-init',pg]:subprocess.run(['docker','rm','-f','-v',container],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 life['volumeRemoved']=subprocess.run(['docker','volume','rm',volume],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0
 life['networkRemoved']=subprocess.run(['docker','network','rm',name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0
 shutil.rmtree(private);life.update(phase='deleted',workspaceRemoved=True);retain()
 print(json.dumps({'phase':'deleted','tenant':tenant}),flush=True)
