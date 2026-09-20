import {selectCashSources} from './cash_sources.mjs';
import {cashSettlementFlow} from './cash_settlement.mjs';
import {EvidenceDependencies} from './evidence_dependencies.mjs';
import {resumePosTender,supportedTender} from './pos_resume.mjs';
import {readFileSync,writeFileSync,mkdirSync,copyFileSync} from 'node:fs';
import {resolve,join} from 'node:path';
import {settlementFlow} from './settlement.mjs';
import {posFlow} from './pos.mjs';
import {invoiceFlow} from './invoice.mjs';
import {documentForm} from './document_form.mjs';
import {selectPosContext} from './pos_context.mjs';
import {selectInvoiceContext} from './invoice_context.mjs';
import {jevEvaluator as defaultJevEvaluator} from '../branching/jev.mjs';
import {odooTransport} from '../branching/transport.mjs';
import {journal} from '../branching/scheduler.mjs';
import {hash} from '../mapping/packet.mjs';
const read=p=>JSON.parse(readFileSync(p));
const config=read(resolve(process.argv[2])),m=read(config.manifest),sources=read(config.sources),prior=read(config.priorReport).budget;
if(m.phase!=='ready')throw Error('Ready disposable tenant required');
mkdirSync(config.out,{mode:0o700});const audit=journal(join(config.out,'odoo-events.jsonl'));
const save=(name,value)=>writeFileSync(join(config.out,name),JSON.stringify(value,null,2)+'\n',{flag:'wx',mode:0o600});
const {rpc:transportRpc}=odooTransport({python:'/root/code/eisledger/.venv/bin/python',secret:m.secret,tenant:m.tenant,database:m.database,companyId:m.companyId,audit});
const mutationMethods=new Set(['create','write','unlink','action_post','reconcile']);const mutations=[];
const rpc=async(...args)=>{if(mutationMethods.has(args[1]))mutations.push({model:args[0],method:args[1]});return transportRpc(...args);};
const jevEvaluator=config.provider==='vercel'?(await import('../branching/jev-vercel.mjs')).jevEvaluator:defaultJevEvaluator;
const jev=await jevEvaluator({out:config.out,maxCalls:100,priorReserved:prior.reserved,priorCalls:prior.priorDispatchReservations+prior.calls,maxTotalCalls:config.maxTotalCalls,maxTotalReserved:config.maxTotalReserved,retryPolicy:config.retryPolicy});
const start=performance.now();let result,failure;
try{
 const archive=join(m.workspace,'archive','jev-source');mkdirSync(archive,{recursive:true});
 const allSources=[...sources.documents,...(sources.contextDocuments??[]),...(sources.settlementDocuments??[]),...(sources.lateContextDocuments??[]),...(sources.cashCandidateDocuments??[])];
 for(const d of allSources){if(hash(readFileSync(d.sourcePath))!==d.sourceSha256||hash(d.text)!==d.textSha256)throw Error('Source hash mismatch');copyFileSync(d.sourcePath,join(archive,d.sourceSha256));}
 save('source-manifest.json',{messageId:sources.messageId,documents:allSources.map(({text,...d})=>d),codeHashes:Object.fromEntries(['pos_routes.mjs','cash_sources.mjs','cash_settlement.mjs','evidence_dependencies.mjs','pos_resume.mjs','../branching/jev-typesafe.mjs','invoice.mjs','settlement.mjs','account_selection.mjs','reconcile.mjs','bank_identity.mjs','source_table.mjs','pos_classification.mjs','pos.mjs','invoice_live.mjs','invoice_context.mjs','pos_context.mjs','document_form.mjs','extraction.mjs','values.mjs','tax_context.mjs','../branching/jev_core.mjs'].map(n=>[n,hash(readFileSync(new URL(n,import.meta.url)))]))});
 let forms={};let documents=sources.documents,contextDocuments=(sources.contextDocuments??[]).map(({sourcePath,...d})=>d);
 const company=(await rpc('res.company','read',[[m.companyId],['name','currency_id']]))[0];
 if(config.classifyForms){
  for(const {sourcePath,...document} of documents)forms[document.id]=await documentForm({document,company,jev});
  save('document-forms.json',forms);documents=documents.filter(d=>['invoice','credit_note','pos_receipt'].includes(forms[d.id])).map(({kind,...d})=>d);
 }
 if(documents.length===1&&contextDocuments.length){const {sourcePath,...document}=documents[0];const warnings=[];contextDocuments=await (config.posContext?selectPosContext:selectInvoiceContext)({document,company,candidates:contextDocuments,jev,onWarning:w=>warnings.push(w)});if(config.posContext)save('context-warnings.json',warnings);}
 result=documents.length?await (forms[documents[0]?.id]==='pos_receipt'?posFlow:invoiceFlow)({documents,contextDocuments,request:sources.request,rpc,jev,companyId:m.companyId,decisionDirectory:join(m.workspace,'archive','pos-decisions'),audit,save}):{status:'unresolved',unresolved:['no_supported_invoice_form']};
 if(result.id&&result.mutationPerformed!==false){const document=sources.documents.find(d=>['invoice','credit_note','pos_receipt'].includes(result.classification[d.id]?.choice));
  const id=await rpc('ir.attachment','create',[{name:document.id+'.pdf',res_model:'account.move',res_id:result.id,type:'binary',datas:readFileSync(document.sourcePath).toString('base64'),mimetype:'application/pdf'}]);
  const a=(await rpc('ir.attachment','read',[[id],['res_model','res_id','datas']]))[0];if(a.res_model!=='account.move'||a.res_id!==result.id||hash(Buffer.from(a.datas,'base64'))!==document.sourceSha256)throw Error('Invoice source attachment read-back mismatch');result.sourceAttachment={id,sha256:document.sourceSha256};
 }
 if(config.contextReplay){
  if(!['posted_verified','existing_source_verified'].includes(result.status)||supportedTender(result))throw Error('Replay precondition: posted sale with unresolved tender required');
  const initial=(sources.contextDocuments??[]).map(({sourcePath,...d})=>d),late=(sources.lateContextDocuments??[]).map(({sourcePath,...d})=>d);
  const q=new EvidenceDependencies({tenant:m.tenant}),key=String(result.id),tag=docs=>docs.map(d=>({...d,tenant:m.tenant}));
  q.watch(key,tag(initial));
  const before=mutations.length,callsBefore=jev.budget.calls;
  if(q.claim(key,tag(initial)))throw Error('Unchanged evidence unexpectedly woke dependency');
  const replayOut=join(config.out,'context-replay');mkdirSync(replayOut);
  const retain=(name,value)=>writeFileSync(join(replayOut,name),JSON.stringify(value,null,2)+'\n',{flag:'wx',mode:0o600});
  retain('initial.json',{result,dependencies:q.snapshot(),calls:jev.budget.calls});
  if(!q.claim(key,tag([...initial,...late])))throw Error('New evidence did not wake dependency');
  retain('claimed.json',q.snapshot());
  const resumed=await resumePosTender({receipt:{source:documents[0],result},candidates:[...initial,...late],company,jev,save:retain});
  q.finish(key,resumed.resolved,resumed.review);
  if(!resumed.resolved||resumed.review||!supportedTender(result))throw Error('New context did not resolve tender');
  const afterCalls=jev.budget.calls;
  if(q.claim(key,tag([...late,...initial,...late])))throw Error('Duplicate/reordered evidence woke resolved dependency');
  result.contextReplay={resumed,dependencies:q.snapshot(),mutationCount:mutations.length-before,calls:afterCalls-callsBefore,duplicateCalls:jev.budget.calls-afterCalls};
  if(result.contextReplay.mutationCount!==0)throw Error('Context replay mutated Odoo');
  retain('result.json',result.contextReplay);
 }
 if(config.cashSettlement&&['posted_verified','existing_source_verified'].includes(result.status)){
  if(result.pos?.tender?.choice!=='cash'||!supportedTender(result))throw Error('Cash tender evidence required');
  const dir=join(config.out,'cash');mkdirSync(dir);
  const retain=(name,value)=>writeFileSync(join(dir,name),JSON.stringify(value,null,2)+'\n',{flag:'wx',mode:0o600});
  if(sources.cashCandidateDocuments){
   const selected=await selectCashSources({receipt:{source:documents[0],result},known:sources.cashCandidateDocuments.map(d=>({...d,kind:'bank_statement'})),company,jev});
   retain('source-selection.json',selected);
   if(!selected.documents)throw Error(selected.reason);
   sources.settlementDocuments=selected.documents;
  }
  result.cash=await cashSettlementFlow({documents:sources.settlementDocuments,saleId:result.id,rpc,jev,companyId:m.companyId,save:retain});
  if(result.cash.complete){
   for(const movement of result.cash.finalMovements)for(const d of sources.settlementDocuments){
    const id=await rpc('ir.attachment','create',[{name:d.id+'.pdf',res_model:'account.move',res_id:movement.move_id[0],type:'binary',datas:readFileSync(d.sourcePath).toString('base64'),mimetype:'application/pdf'}]);
    const a=(await rpc('ir.attachment','read',[[id],['res_model','res_id','datas']]))[0];
    if(a.res_model!=='account.move'||a.res_id!==movement.move_id[0]||hash(Buffer.from(a.datas,'base64'))!==d.sourceSha256)throw Error('Cash evidence read-back mismatch');
   }
   const before=mutations.length,replayDir=join(config.out,'cash-replay');mkdirSync(replayDir);
   result.cashReplay=await cashSettlementFlow({documents:sources.settlementDocuments,saleId:result.id,rpc,jev,companyId:m.companyId,save:(n,v)=>writeFileSync(join(replayDir,n),JSON.stringify(v,null,2)+'\n',{flag:'wx',mode:0o600})});
   result.replayMutationCount=mutations.length-before;
   if(!result.cashReplay.complete||result.replayMutationCount!==0||JSON.stringify(result.cash.movements.map(m=>m.id))!==JSON.stringify(result.cashReplay.movements.map(m=>m.id)))throw Error('Cash replay did not preserve native state');
   result.paymentStatus='cash_and_deposit_verified';
  }
 }
 if(config.settlement&&['posted_verified','existing_source_verified'].includes(result.status)){
  const settlementOut=join(config.out,'settlement');mkdirSync(settlementOut);
  const retain=(name,value)=>writeFileSync(join(settlementOut,name),JSON.stringify(value,null,2)+'\n',{flag:'wx',mode:0o600});
  result.settlement=await settlementFlow({documents:sources.settlementDocuments,rpc,jev,companyId:m.companyId,save:retain});
  if(result.settlement.complete){
   for(const d of sources.settlementDocuments){
    const attachment=await rpc('ir.attachment','create',[{name:d.id+'.pdf',res_model:'account.move',res_id:result.settlement.finalBank.move_id[0],type:'binary',datas:readFileSync(d.sourcePath).toString('base64'),mimetype:'application/pdf'}]);
    const a=(await rpc('ir.attachment','read',[[attachment],['res_model','res_id','datas']]))[0];
    if(a.res_model!=='account.move'||a.res_id!==result.settlement.finalBank.move_id[0]||hash(Buffer.from(a.datas,'base64'))!==d.sourceSha256)throw Error('Settlement evidence read-back mismatch');
   }
   const before=mutations.length,replayOut=join(config.out,'settlement-replay');mkdirSync(replayOut);
   result.settlementReplay=await settlementFlow({documents:sources.settlementDocuments,rpc,jev,companyId:m.companyId,save:(name,value)=>writeFileSync(join(replayOut,name),JSON.stringify(value,null,2)+'\n',{flag:'wx',mode:0o600})});
   result.replayMutationCount=mutations.length-before;
   if(result.replayMutationCount!==0||!result.settlementReplay.complete||result.settlementReplay.id!==result.settlement.id)throw Error('Settlement replay did not preserve existing native state');
   result.paymentStatus='settled_verified';result.saleAndSettlementComplete=true;
  }
 }
}catch(e){failure=e.message;}finally{save('report.json',{budget:jev.budget,elapsedMs:performance.now()-start,result,failure});audit.close();console.log(JSON.stringify({out:config.out,status:result?.status,unresolved:result?.unresolved,calls:jev.budget.calls,cost:jev.budget.reportedCost,failure}));}
