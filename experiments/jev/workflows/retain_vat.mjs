// Read-only artifact retention before deleting a disposable tenant.
import {readFileSync,writeFileSync} from 'node:fs';
import {odooTransport} from '../branching/transport.mjs';
import {journal} from '../branching/scheduler.mjs';
import {hash} from '../mapping/packet.mjs';
const read=p=>JSON.parse(readFileSync(p)),config=read(process.argv[2]),m=read(config.manifest),report=read(config.out+'/report.json');
if(m.phase!=='ready'||!report.result?.declarationId)throw Error('Ready tenant and declaration required');
const audit=journal(config.out+'/artifact-read-events.jsonl');
const {rpc}=odooTransport({python:'/root/code/eisledger/.venv/bin/python',secret:m.secret,tenant:m.tenant,database:m.database,companyId:m.companyId,audit});
try{
 const row=(await rpc('lu.vat.declaration','read',[[report.result.declarationId],['company_id','state','xml_file','xml_sha256','pdf_file','pdf_sha256','validation_errors']]))[0];
 if(row.company_id[0]!==m.companyId)throw Error('Artifact company mismatch');
 const artifacts={};for(const kind of ['xml','pdf']){
  if(!row[kind+'_file'])throw Error('Missing native artifact');
  const bytes=Buffer.from(row[kind+'_file'],'base64'),sha256=hash(bytes);
  if(sha256!==row[kind+'_sha256'])throw Error('Artifact digest mismatch');
  writeFileSync(config.out+'/declaration.'+kind,bytes,{flag:'wx',mode:0o600});artifacts[kind]={sha256,bytes:bytes.length};
 }
 writeFileSync(config.out+'/artifact-verification.json',JSON.stringify({state:row.state,validationErrors:row.validation_errors,artifacts},null,2),{flag:'wx'});
 console.log(JSON.stringify({state:row.state,artifacts}));
}finally{audit.close();}
