"""Publish through production vault code and exercise its download reader. No delivery."""
import dataclasses,hashlib,json
from pathlib import Path
from eisledger.store import Store
from eisledger.util import utcnow
from eisledger.vault import VaultProjectionBuilder
from eisledger.vault_gateway import VaultGatewaySettings,_read_reference,create_vault_app,SESSION_COOKIE
from fastapi.testclient import TestClient
from vault_assertions import verify_generated_downloads, verify_ledger_projection

def verify_vault(env,manifest,result,out):
 settings=dataclasses.replace(env.settings(),vault_public_root=env.root/'vault-public',vault_control_socket=env.root/'vault.sock')
 store=Store(settings.database_path);tid=manifest['tenant'];workspace=Path(manifest['workspace'])
 assert workspace==settings.data_root/'tenants'/tid/'workspace'
 tenant=store.get_tenant(tid) or store.create_tenant({'id':tid,'email':tid+'@synthetic.invalid','legal_name':env.client(tid).company_context()['company'],'odoo_database':manifest['database'],'workspace':str(workspace),'status':'active','created_at':utcnow()})
 subject=store.ensure_vault_subject('vsub_'+hashlib.sha256(tid.encode()).hexdigest()[:20],tid,utcnow())
 builder=VaultProjectionBuilder(settings,store);publication=builder.publish(tenant,subject)
 root=settings.resolved_vault_public_root/'subjects'/subject['id']/'current';published=json.loads((root/'manifest.json').read_text())
 gateway=VaultGatewaySettings(settings.resolved_vault_public_root,settings.resolved_vault_control_socket,settings.data_root/'tenants')
 class TestSession:
  def call(self,operation,**values):
   assert operation=='session'
   return {'ok':values.get('session')=='isolated-vault-test','subject_id':subject['id'],'tenant_id':tid}
 http=TestClient(create_vault_app(gateway,TestSession()));http.cookies.set(SESSION_COOKIE,'isolated-vault-test')
 downloads=[];reply_available=False
 for handle,ref in published['downloads'].items():
  raw,digest=_read_reference(gateway,root,tid,ref)
  response=http.get('/vault/downloads/'+handle)
  assert response.status_code==200 and response.content==raw, 'Vault HTTP download failed: '+handle
  assert not ref.get('sha256') or ref['sha256']==digest
  if '/draft-' in ref['path'] and (result.get('reply') or {}).get('body','').strip() and result['reply']['body'] in raw.decode('utf-8','replace'):reply_available=True
  downloads.append({'handle':handle,'path':ref['path'],'bytes':len(raw),'sha256':digest})
 views={key:json.loads(_read_reference(gateway,root,tid,ref)[0]) for key,ref in published['views'].items()}
 posted=env.client(tid).execute_kw('account.move.line','search_count',[[['parent_state','=','posted']]])
 assert len(views['grand_livre']['entries'])==posted, 'Vault ledger projection is stale or incomplete'
 client=env.client(tid)
 native=[]
 while True:
  batch=client.execute_kw('account.move.line','search_read',[[['company_id','=',manifest['companyId']],['parent_state','=','posted']]],{'fields':['date','move_name','account_id','partner_id','name','debit','credit','balance','currency_id'],'limit':200,'offset':len(native),'order':'id'})
  native.extend(batch)
  if len(batch)<200:break
 account_ids=sorted({row['account_id'][0] for row in native})
 accounts=client.execute_kw('account.account','read',[account_ids,['code','name']]) if account_ids else []
 verify_ledger_projection(views['grand_livre']['entries'],native,accounts)
 artifacts_verified=verify_generated_downloads(result['snapshot']['events'],downloads)
 http.close()
 expected={d['sha256'] for d in json.loads((out/'released-sources.json').read_text())['documents']}
 available={d['sha256'] for d in downloads};missing=sorted(expected-available)
 report={'publication':publication,'httpDownloadsVerified':len(downloads),'postedLedgerLinesVerified':posted,'generatedArtifactDownloadsVerified':artifacts_verified,'ledgerValuesVerified':True,'authentication':'isolated simulated session; production HTTP routes and download bytes','downloads':downloads,'missingOriginalHashes':missing,'views':views,'correspondenceAvailable':reply_available}
 (out/'vault-verification.json').write_text(json.dumps(report,indent=2))
 return {'publication':publication,'downloadCount':len(downloads),'generatedArtifactDownloadsVerified':artifacts_verified,'ledgerValuesVerified':True,'missingOriginals':len(missing),'correspondenceAvailable':report['correspondenceAvailable']}
