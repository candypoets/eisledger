"""Host-side orchestrator maintenance entrypoint; no agent/job/image deployment.
Provisioning is delegated to the existing EisledgerService/OdooProvisioner.
Cleanup uses Odoo's database manager, never SQL or a client database template.
"""
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import urllib.request
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'src'))
MANIFEST=Path(__file__).resolve().parents[1]/'runs/branching-write-tenant.json'
def env_file(path):
    result={}
    for line in Path(path).read_text().splitlines():
        if line.strip() and not line.lstrip().startswith('#') and '=' in line:
            key,value=line.split('=',1);result[key.strip()]=value.strip().strip("\"'")
    return result

def create():
    if MANIFEST.exists():raise ValueError('A lab lifecycle already exists; do not replay provisioning')
    for key,value in env_file('/root/code/eisledger/.env').items():
        if key.startswith('EISLEDGER_ODOO_'):os.environ[key]=value
    root=Path('/srv')/('eisledger-jev-disposable-'+secrets.token_hex(8))
    root.mkdir(mode=0o700)
    os.environ.update(EISLEDGER_DATA_ROOT=str(root),EISLEDGER_HOST_DATA_ROOT=str(root),EISLEDGER_ODOO_PROVISIONER='live',EISLEDGER_ODOO_URL='http://127.0.0.1:8069',EISLEDGER_AGENT_RUNTIME='local',EISLEDGER_AGENT_ENGINE='deterministic',EISLEDGER_MAIL_MODE='mock',EISLEDGER_VAULT_ENABLED='false')
    from eisledger.config import Settings
    from eisledger.service import EisledgerService
    service=EisledgerService(Settings.from_env())
    intent={'root':str(root),'phase':'provisioning','createdBy':'jev-branching-lab','imageChanges':False,'paidJobs':0}
    MANIFEST.write_text(json.dumps(intent,indent=2)+'\n');MANIFEST.chmod(0o600)
    company_name=sys.argv[2] if len(sys.argv)>2 else 'Synthetic Focus Payroll Month SARL'
    tenant,created=service.create_client('jev-'+secrets.token_hex(8)+'@example.invalid',company_name)
    if not created:raise ValueError('Fresh tenant required')
    manifest={**intent,'phase':'ready','tenant':tenant['id'],'database':tenant['odoo_database'],'workspace':str(service.workspaces.workspace(tenant['id'])),'secret':str(service.odoo.secret_path(tenant['id'])),'companyId':1}
    MANIFEST.write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({k:manifest[k] for k in ['phase','tenant','database','workspace']}))

def cleanup():
    m=json.loads(MANIFEST.read_text());root=Path(m['root'])
    if m.get('phase')=='deleted':print('Already deleted');return
    if m.get('createdBy')!='jev-branching-lab' or root.parent!=Path('/srv') or not root.name.startswith('eisledger-jev-disposable-'):raise ValueError('Ownership mismatch')
    if m.get('allocatorConfiguredByExistingOrchestratorCommand') and not m.get('allocatorCredentialRevoked'):
        subprocess.run([sys.executable, str(Path(__file__).with_name('allocator_existing.py')), 'revoke'], check=True)
        m=json.loads(MANIFEST.read_text())
    from eisledger.odoo import OdooCredentials
    c=OdooCredentials.from_file(Path(m['secret']),expected_tenant_id=m['tenant'],expected_database=m['database'])
    if c.url!='http://127.0.0.1:8069' or Path(m['secret']).resolve().is_relative_to(root.resolve()) is False:raise ValueError('Cleanup scope mismatch')
    private=env_file('/root/odoo-docker/.env')
    payload={'jsonrpc':'2.0','method':'call','params':{'service':'db','method':'drop','args':[private['ODOO_MASTER_PASSWORD'],m['database']]},'id':1}
    req=urllib.request.Request(c.url+'/jsonrpc',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=60) as r:response=json.load(r)
    if response.get('error') or response.get('result') is not True:raise ValueError('Database cleanup not confirmed')
    # Odoo drop removes its filestore. Remove only this run's owned tenant/control/secret tree.
    shutil.rmtree(root)
    m.update(phase='deleted',databaseDropConfirmed=True,workspaceRemoved=not root.exists())
    MANIFEST.write_text(json.dumps(m,indent=2)+'\n');print(json.dumps({'phase':'deleted','database':m['database'],'workspaceRemoved':not root.exists()}))
if __name__=='__main__':
    try:
        {'create':create,'cleanup':cleanup}[sys.argv[1]]()
    except Exception as e:
        print(json.dumps({'status':'failed','type':type(e).__name__,'details':'suppressed to protect service credentials'}));sys.exit(1)
