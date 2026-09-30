import {spawn} from 'node:child_process';import {fileURLToPath} from 'node:url';
export function odooTransport({python='python3',secret,tenant,database,companyId,audit,timeoutSeconds=60}){
 if(!secret||!tenant||!database||!Number.isInteger(companyId)||!audit)throw Error('Explicit database binding and audit required');
 if(!Number.isFinite(timeoutSeconds)||timeoutSeconds<=0||timeoutSeconds>300)throw Error('Invalid Odoo RPC timeout');
 const bridge=fileURLToPath(new URL('./odoo_rpc.py',import.meta.url));
 const rpc=(model,method,args=[],kwargs={})=>new Promise((resolve,reject)=>{
  const request={model,method,args,kwargs:{...kwargs,context:{...kwargs.context,allowed_company_ids:[companyId]}}};audit.append({event:'rpc_intent',database,tenant,request});
  const child=spawn(python,[bridge,'--secret',secret,'--tenant',tenant,'--database',database,'--timeout',String(timeoutSeconds)],{stdio:['pipe','pipe','pipe']});let output='',settled=false;
  function fail(diagnostic=null){if(settled)return;settled=true;audit.append({event:'rpc_failed',model,method,retry:false});const error=Error('RPC failed; reconciliation required');
   if(diagnostic?.remoteException==='odoo.exceptions.ValidationError'){error.code='ODOO_VALIDATION_REJECTED';error.odooReason=diagnostic.message;error.odooException=diagnostic.remoteException;}
   reject(error);}
  child.stdout.on('data',chunk=>{output+=chunk;if(output.length>4_000_000){child.kill();fail();}});child.stderr.on('data',()=>{});child.on('error',fail);
  child.on('close',code=>{if(settled)return;if(code!==0)return fail();try{const r=JSON.parse(output);if(!r.ok){audit.append({event:'rpc_diagnostic',model,method,error:r.error});return fail(r.error);}settled=true;audit.append({event:'rpc_result',model,method,result:r.result});resolve(r.result);}catch{fail();}});
  child.stdin.on('error',fail);child.stdin.end(JSON.stringify(request));
 });
 const context=async query=>{const records=await rpc(query.model,query.method,query.args,query.kwargs);return {records,complete:records.length<=query.limit,origin:'fresh Odoo query in pinned lab database'};};
 return {rpc,context};
}

