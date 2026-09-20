"""Dedicated integration environment, no shared Odoo or client database access."""
import json, secrets, subprocess, sys, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
OUT=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else ROOT/'experiments/jev/runs/native-bank-rules-v1'
PROBE=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else ROOT/'experiments/jev/workflows/native_bank_rules_probe.py'
name='jev-bank-rules-'+secrets.token_hex(5)
network=name; pg=name+'-pg'; db='acct_tnt_'+secrets.token_hex(10)
image='odoo:17.0'
state={'network':network,'postgres':pg,'database':db,'image':image,'productionTouched':False}
OUT.mkdir(exist_ok=True)
retained=[OUT/f for f in ('install.log','probe.log','lifecycle.json') if (OUT/f).exists()]
if retained:
 archive=OUT/('previous-'+secrets.token_hex(5));archive.mkdir()
 for artifact in retained:artifact.rename(archive/artifact.name)
def run(args,**kw):
 return subprocess.run(args,check=True,**kw)
def odoo(args,**kw):
 return run(['docker','run','-i','--rm','--name',name+'-odoo','--network',network,
  '-v',str(ROOT/'odoo_addons')+':/mnt/extra-addons:ro','--entrypoint','odoo',image,
  *args,'--db_host',pg,'--db_user','odoo','--db_password','synthetic-only',
  '-d',db,'--addons-path=/mnt/extra-addons,/usr/lib/python3/dist-packages/odoo/addons',
  '--no-http','--workers=0','--max-cron-threads=0','--log-level=warn'],**kw)
try:
 run(['docker','network','create','--internal',network],stdout=subprocess.DEVNULL)
 run(['docker','run','-d','--name',pg,'--network',network,'--tmpfs','/var/lib/postgresql/data',
  '-e','POSTGRES_USER=odoo','-e','POSTGRES_PASSWORD=synthetic-only','postgres:15-alpine'],stdout=subprocess.DEVNULL)
 for _ in range(60):
  if subprocess.run(['docker','exec',pg,'pg_isready','-U','odoo'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0:break
  time.sleep(.5)
 with (OUT/'install.log').open('w') as log:
  odoo(['-i','l10n_lu','--without-demo=all','--stop-after-init'],stdout=log,stderr=subprocess.STDOUT)
  odoo(['shell'],input="env['account.chart.template'].try_loading('lu',env.company)\nenv.cr.commit()\n",text=True,stdout=log,stderr=subprocess.STDOUT)
  odoo(['-i','eisledger_bank_reconcile','--without-demo=all','--stop-after-init'],stdout=log,stderr=subprocess.STDOUT)
 state['installed']=True
 with (OUT/'probe.log').open('w') as log:
  odoo(['shell'],input=PROBE.read_text(),text=True,stdout=log,stderr=subprocess.STDOUT)
 if 'PROBE_PASSED' not in (OUT/'probe.log').read_text():raise RuntimeError('Probe did not confirm success')
 state['passed']=True
finally:
 subprocess.run(['docker','rm','-f','-v',name+'-odoo'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 state['postgresRemoved']=subprocess.run(['docker','rm','-f','-v',pg],stdout=subprocess.DEVNULL).returncode==0
 state['networkRemoved']=subprocess.run(['docker','network','rm',network],stdout=subprocess.DEVNULL).returncode==0
 (OUT/'lifecycle.json').write_text(json.dumps(state,indent=2)+'\n')
