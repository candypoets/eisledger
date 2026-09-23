"""Host-side coordinator for isolated, warm native-Odoo integration tests.

Only this controller accesses Docker/PostgreSQL infrastructure. Test runners get
one tenant's Odoo RPC credential, never Docker or PostgreSQL credentials.
"""
from __future__ import annotations
import argparse, dataclasses, fcntl, hashlib, io, json, os, secrets, shutil, subprocess, sys, tarfile, time, urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from eisledger.config import Settings
from eisledger.odoo import OdooClient,OdooCredentials,OdooProvisioner
OWNER='eisledger-event-test-controller-v1'
LABEL='com.eisledger.event-test-owner'
MODULES=['account','l10n_lu','l10n_lu_ecdf','l10n_lu_ecdf_annual_accounts','eisledger_lu_payroll','eisledger_bank_reconcile','currency_rate_update','eisledger_currency_rates','eisledger_authority_evidence','eisledger_agent_access']

def save(path,data):
 path.parent.mkdir(parents=True,exist_ok=True)
 temp=path.with_name('.'+path.name+'.'+secrets.token_hex(12)+'.tmp')
 try:
  with os.fdopen(os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w') as stream:
   stream.write(json.dumps(data,indent=2)+'\n');stream.flush();os.fsync(stream.fileno())
  temp.replace(path)
 finally:temp.unlink(missing_ok=True)

def validate_run_name(run):
 if not run or Path(run).name!=run or run in {'.','..'}:raise ValueError('Simple run name required')

def fingerprint():
 files=[ROOT/'Dockerfile.odoo-bootstrap',ROOT/'docker/odoo-python-requirements.txt',ROOT/'docker/odoo-bootstrap/entrypoint.sh']
 files += sorted(p for p in (ROOT/'odoo_addons').rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc')
 h=hashlib.sha256()
 for p in files:h.update(str(p.relative_to(ROOT)).encode()+b'\0'+p.read_bytes())
 return h.hexdigest(),files

class Environment:
 def __init__(self,root):
  import docker
  self.root=root.resolve();self.path=self.root/'environment.json';self.docker=docker.from_env()
  self.name='eisledger-event-tests-'+hashlib.sha256(str(self.root).encode()).hexdigest()[:10]
  self.labels={LABEL:self.name}
 def read(self):
  m=json.loads(self.path.read_text())
  if m['owner']!=OWNER or m['root']!=str(self.root) or m['name']!=self.name:raise ValueError('Test environment ownership mismatch')
  return m
 def owned(self,resource):
  if resource.attrs.get('Config',{}).get('Labels',resource.attrs.get('Labels',{})).get(LABEL)!=self.name:raise ValueError('Refusing unowned resource')
  return resource
 def rpc(self,method,args):
  m=self.read();request=urllib.request.Request(m['url']+'/jsonrpc',data=json.dumps({'jsonrpc':'2.0','method':'call','params':{'service':'db','method':method,'args':args},'id':1}).encode(),headers={'Content-Type':'application/json'})
  result=json.load(urllib.request.urlopen(request,timeout=60))
  if result.get('error'):raise RuntimeError('Test database-manager request failed')
  return result.get('result')
 def up(self,port,pool):
  started=time.monotonic();digest,files=fingerprint();image='eisledger-event-test:'+digest[:20]
  self.root.mkdir(parents=True,exist_ok=True,mode=0o700)
  if self.path.exists():
   m=self.read()
   if m['fingerprint']!=digest:raise ValueError('Addon build changed; use a new --root to retain existing scenarios')
  else:
   m={'owner':OWNER,'name':self.name,'root':str(self.root),'fingerprint':digest,'image':image,'url':f'http://127.0.0.1:{port}','port':port,'network':self.name,'tenants':{},'timings':{}}
   save(self.path,m)
   password=secrets.token_urlsafe(32);master=secrets.token_urlsafe(32)
   save(self.root/'private.json',{'postgres':password,'master':master})
   (self.root/'odoo.env').write_text(f'ODOO_DB_HOST={self.name}-postgres\nODOO_DB_USER=odoo\nODOO_DB_PASSWORD={password}\nPOSTGRES_DB=postgres\n');(self.root/'odoo.env').chmod(0o600)
   (self.root/'odoo.conf').write_text(f'[options]\nadmin_passwd = {master}\ndb_host = {self.name}-postgres\ndb_port = 5432\ndb_user = odoo\ndb_password = {password}\ndbfilter = ^acct_tnt_[0-9a-f]{{20}}$\nlist_db = True\ndata_dir = /var/lib/odoo\naddons_path = /opt/eisledger-addons,/usr/lib/python3/dist-packages/odoo/addons\nmax_cron_threads = 0\nworkers = 0\nproxy_mode = False\n');(self.root/'odoo.conf').chmod(0o640);os.chown(self.root/'odoo.conf',101,101)
  os.chown(self.root/'odoo.env',101,101);(self.root/'odoo.env').chmod(0o640)
  private=json.loads((self.root/'private.json').read_text())
  import docker
  try:built=self.docker.images.get(image)
  except docker.errors.ImageNotFound:
   print('Building dedicated Odoo image '+image,flush=True);build_start=time.monotonic()
   context=io.BytesIO()
   with tarfile.open(fileobj=context,mode='w') as archive:
    for p in files:archive.add(p,arcname=str(p.relative_to(ROOT)),recursive=False)
   context.seek(0)
   built,logs=self.docker.images.build(fileobj=context,custom_context=True,dockerfile='Dockerfile.odoo-bootstrap',tag=image,rm=True,labels=self.labels)
   (self.root/'build.log').write_text(''.join(json.dumps(row)+'\n' for row in logs));m['timings']['imageBuildSeconds']=round(time.monotonic()-build_start,2)
  m['imageId']=built.id;save(self.path,m)
  try:
   network=self.owned(self.docker.networks.get(self.name))
   if network.attrs.get('Internal'):
    # Docker suppresses published ports on an internal-only bridge. This
    # bootstrap repair is allowed only before any tenant has been allocated.
    if m['tenants']:raise RuntimeError('Network repair requires an empty test environment')
    for suffix in ['-odoo','-postgres']:
     try:self.owned(self.docker.containers.get(self.name+suffix)).remove(force=True)
     except docker.errors.NotFound:pass
    network.remove();self.docker.networks.create(self.name,labels=self.labels)
  except docker.errors.NotFound:self.docker.networks.create(self.name,labels=self.labels)
  for folder in ['postgres','odoo-data','empty-addons']:(self.root/folder).mkdir(exist_ok=True)
  os.chown(self.root/'odoo-data',101,101)
  def start(name,image,**options):
   try:container=self.owned(self.docker.containers.get(name));container.start()
   except docker.errors.NotFound:container=self.docker.containers.run(image,name=name,detach=True,network=self.name,labels=self.labels,**options)
   return container
  pg=start(self.name+'-postgres',m.get('postgresImageId','postgres:15-alpine'),environment={'POSTGRES_USER':'odoo','POSTGRES_PASSWORD':private['postgres'],'POSTGRES_DB':'postgres'},volumes={str(self.root/'postgres'):{'bind':'/var/lib/postgresql/data','mode':'rw'}})
  m['postgresImageId']=pg.image.id;save(self.path,m)
  for _ in range(60):
   if pg.exec_run(['pg_isready','-U','odoo','-d','postgres']).exit_code==0:break
   time.sleep(1)
  else:raise RuntimeError('Test PostgreSQL did not become ready')
  server=start(self.name+'-odoo',built.id,entrypoint=['/usr/bin/odoo'],command=['--config=/etc/odoo/odoo.conf'],environment={'HOST':self.name+'-postgres','USER':'odoo','PASSWORD':private['postgres']},ports={'8069/tcp':('127.0.0.1',m['port'])},volumes={str(self.root/'odoo-data'):{'bind':'/var/lib/odoo','mode':'rw'},str(self.root/'odoo.conf'):{'bind':'/etc/odoo/odoo.conf','mode':'ro'}})
  for _ in range(60):
   try:
    with urllib.request.urlopen(m['url']+'/web/health',timeout=2) as response:
     if response.status==200:break
   except Exception:time.sleep(1)
  else:raise RuntimeError('Test Odoo did not become ready')
  server.reload();assert server.image.id==built.id
  m['timings']['upSeconds']=round(time.monotonic()-started,2);save(self.path,m)
  self.fill(pool)
  current=self.read();current['timings']['readySeconds']=round(time.monotonic()-started,2);save(self.path,current)
  return self.doctor()
 def settings(self):
  m=self.read();data=self.root/'tenants-control'
  return dataclasses.replace(Settings.from_env(),data_root=data,host_data_root=data,odoo_provisioner='live',odoo_url=m['url'],odoo_bootstrap_image=m['imageId'],odoo_bootstrap_network=m['network'],odoo_host_env_file=self.root/'odoo.env',odoo_host_addons=self.root/'empty-addons',odoo_host_data=self.root/'odoo-data',workspace_uid=None,workspace_gid=None,mail_mode='mock',agent_runtime='local',agent_engine='deterministic')
 def _fill_slow(self,count):
  m=self.read()
  while sum(t['state']=='ready' for t in m['tenants'].values())<count:
   tid=next((key for key,t in m['tenants'].items() if t['state']=='provisioning'),None) or 'tnt_'+secrets.token_hex(10)
   workspace=self.root/'tenants-control'/'tenants'/tid/'workspace';workspace.mkdir(parents=True,exist_ok=True);(workspace/'odoo').mkdir(exist_ok=True)
   prov=OdooProvisioner(self.settings())
   # A bootstrap can fail before database creation. Its private intent alone
   # must not force `ensure` against an absent database on the next attempt.
   if tid in m['tenants'] and self.rpc('db_exist',['acct_'+tid]) is False:
    shutil.rmtree(prov.secret_path(tid).parent,ignore_errors=True)
   tenant={'id':tid,'email':tid+'@example.invalid','legal_name':'Synthetic unused test tenant'}
   m['tenants'][tid]={'state':'provisioning','workspace':str(workspace),'database':'acct_'+tid};save(self.path,m)
   print('Provisioning fresh pool tenant '+tid,flush=True);started=time.monotonic()
   prov=OdooProvisioner(self.settings());db=prov.provision(tenant,workspace)
   m['tenants'][tid].update(state='ready',secret=str(prov.secret_path(tid)),provisionSeconds=round(time.monotonic()-started,2));save(self.path,m)
  return {'ready':sum(t['state']=='ready' for t in m['tenants'].values())}
 def template(self):
  m=self.read()
  if m.get('templateTenant'):
   tid=m['templateTenant'];t=m['tenants'][tid]
   if t['state']!='template' or t.get('run') or t.get('templateFingerprint')!=m['fingerprint']:
    raise ValueError('Only an unused owned synthetic template can be copied')
   return tid
  # Create a NEW synthetic database. Never promote a pre-existing ready or
  # acquired database into a template, even if it appears empty.
  before=set(m['tenants']);ready=sum(t['state']=='ready' for t in m['tenants'].values())
  self._fill_slow(ready+1);m=self.read();new=set(m['tenants'])-before
  if len(new)!=1:raise RuntimeError('Fresh template creation was not confirmed')
  tid=new.pop();c=self.client(tid)
  for model in ['account.move','account.bank.statement.line','hr.payslip','eisledger.workforce.evidence','ecdf.filing.version']:
   if c.execute_kw(model,'search_count',[[]]):raise RuntimeError('Synthetic template contains business records')
  m['tenants'][tid].update(state='template',templateFingerprint=m['fingerprint'])
  m['templateTenant']=tid;save(self.path,m)
  return tid
 def fill(self,count):
  if count<=0:return {'ready':0}
  m=self.read()
  if sum(t['state']=='ready' for t in m['tenants'].values())>=count:
   return {'ready':sum(t['state']=='ready' for t in m['tenants'].values())}
  source=self.template();m=self.read();template=m['tenants'][source]
  source_secret=json.loads(Path(template['secret']).read_text())
  source_uuid=self.client(source).execute_kw('ir.config_parameter','get_param',['database.uuid'])
  private=json.loads((self.root/'private.json').read_text())
  while sum(t['state']=='ready' for t in m['tenants'].values())<count:
   started=time.monotonic();tid='tnt_'+secrets.token_hex(10);database='acct_'+tid
   workspace=self.root/'tenants-control'/'tenants'/tid/'workspace';(workspace/'odoo').mkdir(parents=True)
   # Intent is durable before copying. A failed copy is quarantined, never
   # reused as a template or handed to a scenario.
   m['tenants'][tid]={'state':'cloning','workspace':str(workspace),'database':database};save(self.path,m)
   if self.rpc('duplicate_database',[private['master'],template['database'],database,False]) is not True:
    raise RuntimeError('Synthetic database copy not confirmed')
   old=OdooClient(OdooCredentials(tid,m['url'],database,source_secret['username'],source_secret['password']),timeout=120)
   uid=old.authenticate()
   for key,value in [('eisledger.tenant_id',tid),('eisledger.database',database)]:old.execute_kw('ir.config_parameter','set_param',[key,value])
   old.execute_kw('res.company','write',[[1],{'name':'Synthetic unused test tenant','email':tid+'@example.invalid'}])
   admins=old.execute_kw('res.users','search',[[['login','=like','admin+%']]])
   if len(admins)!=1:raise RuntimeError('Synthetic administrator identity is ambiguous')
   old.execute_kw('res.users','write',[admins,{'login':'admin+'+tid+'@eisledger.internal','password':secrets.token_urlsafe(42)}])
   username='agent+'+tid+'@eisledger.internal';password=secrets.token_urlsafe(36)
   old.execute_kw('res.users','write',[[uid],{'login':username,'password':password,'email':tid+'@example.invalid'}])
   secret=OdooProvisioner(self.settings()).secret_path(tid)
   save(secret,{'version':1,'tenant_id':tid,'url':m['url'],'database':database,'username':username,'password':password})
   m['tenants'][tid]['secret']=str(secret);save(self.path,m)
   context=self.client(tid).company_context()
   if context['ledger_id']==source_uuid:raise RuntimeError('Copied ledger identity was not regenerated')
   save(workspace/'odoo'/'provisioning.json',{'mode':'live','database':database,'ledger_created':True,'state':'ready','testTemplate':source})
   m['tenants'][tid].update(state='ready',provisionSeconds=round(time.monotonic()-started,2),templateSource=source)
   save(self.path,m);print('Prepared fresh isolated tenant '+tid+' in '+str(m['tenants'][tid]['provisionSeconds'])+'s',flush=True)
  return {'ready':sum(t['state']=='ready' for t in m['tenants'].values())}
 def client(self,tid):
  t=self.read()['tenants'][tid]
  return OdooClient(OdooCredentials.from_file(Path(t['secret']),expected_tenant_id=tid,expected_database=t['database']),timeout=120)
 def acquire(self,run,company):
  started=time.monotonic()
  validate_run_name(run)
  m=self.read();path=self.root/'runs'/run/'tenant.json'
  if path.exists():raise ValueError('Run already owns a tenant; use its existing manifest for follow-ups')
  ready=[tid for tid,t in m['tenants'].items() if t['state']=='ready']
  if not ready:self.fill(1);m=self.read();ready=[tid for tid,t in m['tenants'].items() if t['state']=='ready']
  tid=ready[0]
  canonical=self.root/'tenants-control'/'tenants'/tid/'workspace';previous=Path(m['tenants'][tid]['workspace'])
  if previous!=canonical and previous.exists():
   canonical.parent.mkdir(parents=True,exist_ok=True);previous.rename(canonical);m['tenants'][tid]['workspace']=str(canonical)
  m['tenants'][tid].update(state='acquired',run=run);save(self.path,m)
  self.client(tid).execute_kw('res.company','write',[[1],{'name':company}])
  t=m['tenants'][tid];manifest={'phase':'ready','createdBy':OWNER,'environment':str(self.path),'root':str(self.root),'tenant':tid,'database':t['database'],'workspace':t['workspace'],'secret':t['secret'],'companyId':1,'run':run}
  manifest['acquireSeconds']=round(time.monotonic()-started,3);save(path,manifest);return {'manifest':str(path),'tenant':tid,'database':t['database'],'acquireSeconds':manifest['acquireSeconds']}
 def logs(self):
  c=self.owned(self.docker.containers.get(self.name+'-odoo'));return {'status':c.status,'ports':c.attrs['NetworkSettings']['Ports'],'bindings':c.attrs['HostConfig']['PortBindings'],'networks':c.attrs['NetworkSettings']['Networks'],'log':c.logs(tail=40).decode('utf8','replace')}
 def doctor(self,tenant_id=None):
  m=self.read()
  if fingerprint()[0]!=m['fingerprint']:raise RuntimeError('Worktree addons differ from the running test build')
  server=self.owned(self.docker.containers.get(self.name+'-odoo'));server.reload()
  if server.status!='running' or server.image.id!=m['imageId']:raise RuntimeError('Test server/bootstrap image mismatch')
  contexts=[]
  for tid,t in m['tenants'].items():
   if t['state'] not in ['ready','acquired'] or tenant_id is not None and tid!=tenant_id:continue
   c=self.client(tid);context=c.company_context()
   modules=c.execute_kw('ir.module.module','search_read',[[['name','in',MODULES]]],{'fields':['name','state','installed_version']})
   if set(r['name'] for r in modules if r['state']=='installed')!=set(MODULES):raise RuntimeError('Required native modules missing')
   fields=c.execute_kw('account.bank.statement.line','fields_get',[['eisledger_import_key']],{'attributes':['type']})
   if 'eisledger_import_key' not in fields:raise RuntimeError('Native bank identity extension missing')
   contexts.append({'tenant':tid,'state':t['state'],'ledgerId':context['ledger_id'],'company':context['company'],'modules':modules,'provisionSeconds':t.get('provisionSeconds')})
  result={'healthy':True,'url':m['url'],'imageId':m['imageId'],'fingerprint':m['fingerprint'],'timings':m['timings'],'tenants':contexts};save(self.root/(f'doctor-{tenant_id}.json' if tenant_id else 'doctor.json'),result);return result
 def run(self,args):
  validate_run_name(args.run)
  m=self.read();path=self.root/'runs'/args.run/'tenant.json';manifest=json.loads(path.read_text())
  if manifest['createdBy']!=OWNER or m['tenants'][manifest['tenant']].get('run')!=args.run or m['tenants'][manifest['tenant']]['state']!='acquired':raise ValueError('Run ownership mismatch')
  self.doctor(manifest['tenant'])
  label=args.label or ('acceptance' if args.acceptance else f'{args.scenario}-stage-{args.stage}')
  if Path(label).name!=label or label in {'.','..'}:raise ValueError('Simple output label required')
  out=path.parent/label
  if out.exists():raise ValueError('Output already exists; use another --label to preserve evidence')
  environment={**os.environ,'EISLEDGER_PYTHON':sys.executable}
  if args.acceptance:
   command=['node','--experimental-sqlite',str(ROOT/'experiments/jev/workflows/event_native_acceptance.mjs'),str(path),str(out)]
  else:
   if args.scenario is None or args.stage is None:raise ValueError('Scenario and stage required')
   command=[sys.executable,str(ROOT/'experiments/jev/workflows/run_event_scenario.py'),'--manifest',str(path),'--out',str(out),'--scenario',args.scenario,'--stage',str(args.stage),'--live']
   if getattr(args,'live_correspondence',False):command+=['--live-correspondence']
   if args.files:command+=['--files',*args.files]
   if args.ocr_root:command+=['--ocr-root',str(args.ocr_root)]
   if args.handler_concurrency:command+=['--handler-concurrency',str(args.handler_concurrency)]
  code_files=[p for folder in ['packages/tenant-workflows','packages/workflow-runtime'] for p in (ROOT/folder).rglob('*.mjs') if 'node_modules' not in p.parts]
  code={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(code_files)}
  with (path.parent/(label+'.log')).open('w') as log:
   result=subprocess.run(command,cwd=ROOT,env=environment,stdout=log,stderr=log)
  if out.is_dir():save(out/'code-manifest.json',{'imageId':m['imageId'],'addonsFingerprint':m['fingerprint'],'files':code})
  return {'run':args.run,'out':str(out),'exitCode':result.returncode,'log':str(path.parent/(label+'.log'))}
 def destroy(self,run):
  validate_run_name(run)
  m=self.read();path=self.root/'runs'/run/'tenant.json';manifest=json.loads(path.read_text());tid=manifest['tenant'];t=m['tenants'][tid]
  if manifest['createdBy']!=OWNER or t.get('run')!=run or t['state']!='acquired':raise ValueError('Run ownership mismatch')
  private=json.loads((self.root/'private.json').read_text())
  with (path.parent/'run.lock').open('w') as lock:
   fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
   if self.rpc('drop',[private['master'],t['database']]) is not True:raise RuntimeError('Database removal not confirmed')
   shutil.rmtree(t['workspace']);shutil.rmtree(Path(t['secret']).parent)
   t['state']='destroyed';save(self.path,m);manifest['phase']='deleted';save(path,manifest);return {'destroyed':run,'database':t['database']}

def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--root',type=Path,default=Path('/srv/eisledger-event-tests')/hashlib.sha256(str(ROOT).encode()).hexdigest()[:10])
 sub=parser.add_subparsers(dest='command',required=True)
 up=sub.add_parser('up');up.add_argument('--port',type=int,default=18089);up.add_argument('--pool',type=int,default=2)
 sub.add_parser('logs');sub.add_parser('doctor');fill=sub.add_parser('fill');fill.add_argument('--pool',type=int,default=2)
 acquire=sub.add_parser('acquire');acquire.add_argument('run');acquire.add_argument('--company',required=True)
 run=sub.add_parser('run');run.add_argument('run');run.add_argument('--acceptance',action='store_true');run.add_argument('--live-correspondence',action='store_true');run.add_argument('--scenario');run.add_argument('--stage',type=int);run.add_argument('--label');run.add_argument('--files',nargs='*');run.add_argument('--ocr-root',type=Path);run.add_argument('--handler-concurrency',type=int,choices=range(1,33))
 destroy=sub.add_parser('destroy');destroy.add_argument('run')
 args=parser.parse_args()
 if hasattr(args,'run'):validate_run_name(args.run)
 args.root.mkdir(parents=True,exist_ok=True,mode=0o700)
 if args.command=='run':
  lock_path=args.root/'runs'/args.run/'run.lock'
  with lock_path.open('w') as run_lock:
   fcntl.flock(run_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
   result=Environment(args.root).run(args)
  print(json.dumps(result,indent=2))
  raise SystemExit(result['exitCode'])
 with (args.root/'controller.lock').open('w') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX);env=Environment(args.root)
  if args.command=='up':result=env.up(args.port,args.pool)
  elif args.command=='logs':result=env.logs()
  elif args.command=='fill':result=env.fill(args.pool)
  elif args.command=='acquire':result=env.acquire(args.run,args.company)
  elif args.command=='run':result=env.run(args)
  elif args.command=='destroy':result=env.destroy(args.run)
  else:result=env.doctor()
 print(json.dumps(result,indent=2))
 if result.get('exitCode'):raise SystemExit(result['exitCode'])
if __name__=='__main__':main()
