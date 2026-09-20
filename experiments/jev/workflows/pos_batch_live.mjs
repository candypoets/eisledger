import {cashSettlementFlow} from './cash_settlement.mjs';
import {selectCashSources} from './cash_sources.mjs';
import {EvidenceDependencies} from './evidence_dependencies.mjs';
import {supportedTender,posContextCandidates,resumePosTender} from './pos_resume.mjs';
import {readFileSync,mkdirSync,writeFileSync} from 'node:fs';
import {join,extname} from 'node:path';
import {execFileSync} from 'node:child_process';
import {posFlow} from './pos.mjs';
import {documentForm} from './document_form.mjs';
import {selectPosContext} from './pos_context.mjs';
import {settlementFlow} from './settlement.mjs';
import {referenceAnchor} from './source_table.mjs';
import {jevEvaluator} from '../branching/jev.mjs';
import {JevDecisionError} from '../branching/jev_core.mjs';
import {odooTransport} from '../branching/transport.mjs';
import {journal} from '../branching/scheduler.mjs';
import {hash} from '../mapping/packet.mjs';
const read=p=>JSON.parse(readFileSync(p));const config=read(process.argv[2]),m=read(config.manifest),prior=read(config.priorReport).budget;
if(m.phase!=='ready')throw Error('Ready disposable tenant required');
mkdirSync(config.out,{mode:0o700});
const save=(name,value)=>writeFileSync(join(config.out,name),JSON.stringify(value,null,2)+'\n',{flag:'wx',mode:0o600});
const retain=directory=>{mkdirSync(directory);return (name,value)=>writeFileSync(join(directory,name),JSON.stringify(value,null,2)+'\n',{flag:'wx',mode:0o600});};
const audit=journal(join(config.out,'odoo-events.jsonl'));
const {rpc}=odooTransport({python:'/root/code/eisledger/.venv/bin/python',secret:m.secret,tenant:m.tenant,database:m.database,companyId:m.companyId,audit});
const jev=await jevEvaluator({out:config.out,maxCalls:5000,priorReserved:prior.reserved,priorCalls:prior.priorDispatchReservations+prior.calls,maxTotalCalls:50000,maxTotalReserved:15,retryPolicy:config.retryPolicy});
const known=new Map(),receipts=new Map(),results=[],history=[],settled=new Set(),attempts=new Set();let failure;const start=performance.now();
const dependencies=new EvidenceDependencies({tenant:m.tenant}),reviewRequired=new Set();
const dependencyEvidence=docs=>docs.map(d=>({...d,tenant:m.tenant}));
const plain=({sourcePath,kind,stage,...d})=>d;
const codeNames=['pos_routes.mjs','cash_settlement.mjs','cash_sources.mjs','evidence_dependencies.mjs','pos_resume.mjs','pos_batch_live.mjs','ocr_source.py','pos_context.mjs','pos_classification.mjs','pos.mjs','invoice.mjs','document_form.mjs','settlement.mjs','account_selection.mjs','reconcile.mjs','bank_identity.mjs','source_table.mjs','extraction.mjs','values.mjs','tax_context.mjs','../branching/jev.mjs','../branching/jev-typesafe.mjs','../branching/jev_core.mjs'];
save('code-hashes.json',Object.fromEntries(codeNames.map(n=>[n,hash(readFileSync(new URL(n,import.meta.url)))])));
async function attach(document,model,id){
 const raw=readFileSync(document.sourcePath);if(hash(raw)!==document.sourceSha256)throw Error('Source hash changed');
 const attachment=await rpc('ir.attachment','create',[{name:document.id+extname(document.sourcePath),res_model:model,res_id:id,type:'binary',datas:raw.toString('base64'),mimetype:extname(document.sourcePath)==='.pdf'?'application/pdf':'text/csv'}]);
 const saved=(await rpc('ir.attachment','read',[[attachment],['datas','res_model','res_id']]))[0];
 if(saved.res_model!==model||saved.res_id!==id||hash(Buffer.from(saved.datas,'base64'))!==document.sourceSha256)throw Error('Source attachment verification failed');
}
const recoverable=e=>e instanceof JevDecisionError||['POS context source requires segmentation','POS supporting evidence conflict','POS context selection needs further decomposition','Focused context budget exceeded','Evidence retrieval requires source segmentation','Focused settlement context requires segmentation'].includes(e.message);
async function selectSettlement(receipt,company){
 const ref=receipt.result.facts?.reference?.value??receipt.result.readback?.ref;
 if(!ref)return {reason:'sale_source_reference_unavailable'};
 const advice=[...known.values()].filter(d=>d.kind==='card_settlement'&&referenceAnchor(d.text,ref));
 const banks=[...known.values()].filter(d=>d.kind==='bank_statement'&&referenceAnchor(d.text,ref));
 if(!advice.length||!banks.length)return {reason:!advice.length?'awaiting_acquirer_advice':'awaiting_matching_bank_source'};
 const packet={state:{company,receipt:plain(receipt.source),advice:advice.map(plain),banks:banks.map(plain),instructions:'Select source documents explicitly settling this sale. Source facts only, no arithmetic. Detect contradictory versions; do not choose on amount alone.'},questions:Object.fromEntries([['advice',advice],['bank',banks]].map(([key,docs])=>[key,{type:'choice',instructions:`Select the ${key} document supporting this settlement, or abstain if versions conflict or several are required.`,criteria:{NONE:'Not established',AMBIGUOUS:'Conflicting or multiple required sources',...Object.fromEntries(docs.map(d=>[d.id,d.text.split('\n')[0]]))}}]))};
 if(Buffer.byteLength(JSON.stringify(packet))>40000)return {reason:'settlement_candidate_context_requires_segmentation'};
 const answer=await jev.ask(packet,{node:'pos_settlement_dependencies'});
 for(const k of ['advice','bank'])if(!Object.hasOwn(packet.questions[k].criteria,answer.answers[k]?.choice))throw Error('Invalid settlement dependency decision');
 const a=advice.find(d=>d.id===answer.answers.advice.choice),b=banks.find(d=>d.id===answer.answers.bank.choice);
 return a&&b?{documents:[a,b]}:{reason:'settlement_sources_unresolved',decisions:answer.answers};
}
try{
 const company=(await rpc('res.company','read',[[m.companyId],['name','currency_id']]))[0];
 const expectedCompany=read(join(config.intakeDirectory,'stage-0','0-request.json')).packet.state.tenantCompany;
 if(company.name!==expectedCompany.name)throw Error('Tenant/source company mismatch');
 for(let stageIndex=0;stageIndex<config.stageCount;stageIndex++){
  const stage=read(join(config.intakeDirectory,`stage-${stageIndex}-inputs.json`)),intake=read(join(config.intakeDirectory,`stage-${stageIndex}`,'report.json'));history.push({stage:stageIndex,text:stage.message});
  const newly=[];
  for(const original of stage.documents){
   const d={...original};
   if(hash(d.text)!==d.textSha256||hash(readFileSync(d.path))!==d.sha256)throw Error('Frozen source integrity mismatch');
   if(known.has(d.sha256))continue;
   let decision=intake.sourceDecisions[d.sha256];
   if(!d.text.trim()){
    const extraction=JSON.parse(execFileSync('python3',[new URL('./ocr_source.py',import.meta.url).pathname,d.path,join(config.out,`ocr-${stageIndex}-${d.sha256}`)],{maxBuffer:16*1024*1024,timeout:180000}).toString());
    if(extraction.sourceSha256!==d.sha256||hash(extraction.text)!==extraction.textSha256)throw Error('OCR source integrity mismatch');
    d.text=extraction.text;d.textSha256=extraction.textSha256;
   }
   if(!decision||decision.textSha256!==d.textSha256){
    const kind=await documentForm({document:{id:'d_'+d.sha256.slice(0,20),text:d.text,sourceSha256:d.sha256,textSha256:d.textSha256},company,jev});
    decision={kind,textSha256:d.textSha256};
   }
   const source={id:'d_'+d.sha256.slice(0,20),text:d.text,sourceSha256:d.sha256,textSha256:d.textSha256,sourcePath:d.path,kind:decision.kind,stage:stageIndex};
   known.set(d.sha256,source);newly.push(source);
  }
  save(`stage-${stageIndex}-sources.json`,{message:stage.message,documents:newly,allAvailableHashes:[...known.keys()]});
  for(const source of newly.filter(d=>['pos_sales','pos_receipt'].includes(d.kind))){
   const out=join(config.out,`sale-${source.id}`),saveDoc=retain(out);let result;
   try{
    const form=await documentForm({document:plain(source),company,jev});saveDoc('form.json',{form});
    if(form!=='pos_receipt'){results.push({stage:stageIndex,sourceSha256:source.sourceSha256,phase:'routing',form,status:'not_individual_pos_receipt',evidence:out});continue;}
    receipts.set(source.sourceSha256,{source,result:{status:'unresolved',unresolved:['sale_not_completed']}});
    const candidates=posContextCandidates(known.values(),source);
    // Operating registers share the intake POS topic; include sources already
    // proven not to be individual receipts as supporting evidence.
    for(const entry of results.filter(r=>r.phase==='routing'&&r.form==='supporting')){const d=known.get(entry.sourceSha256);if(d&&!candidates.includes(d))candidates.push(d);}
    const warnings=[];const contextDocuments=await selectPosContext({document:plain(source),company,candidates,jev,onWarning:w=>warnings.push(w)});saveDoc('context.json',contextDocuments);saveDoc('context-warnings.json',warnings);
    result=await posFlow({documents:[plain(source)],contextDocuments,request:{currentMessage:stage.message,receivedHistory:history},rpc,jev,companyId:m.companyId,decisionDirectory:join(m.workspace,'archive','pos-decisions'),audit,save:saveDoc});
    if(result.id&&result.mutationPerformed!==false)await attach(source,'account.move',result.id);
    if(result.pos?.form?.choice==='summary'||result.route?.branch==='supporting'){
     source.kind='supporting';receipts.delete(source.sourceSha256);saveDoc('result.json',result);
     results.push({stage:stageIndex,sourceSha256:source.sourceSha256,phase:'routing',form:'supporting',status:'pos_summary_retained_as_context',evidence:out});continue;
    }
    receipts.set(source.sourceSha256,{source,result});saveDoc('result.json',result);
    if(['posted_verified','existing_source_verified'].includes(result.status)&&!supportedTender(result))dependencies.watch(source.sourceSha256,dependencyEvidence(candidates));
    results.push({stage:stageIndex,sourceSha256:source.sourceSha256,phase:'sale',status:result.status,unresolved:result.unresolved,reference:result.facts?.reference?.value??result.readback?.ref??null,recordId:result.id??null,tender:result.pos?.tender?.choice??null,evidence:out});
   }catch(e){if(jev.budget.stopped||!recoverable(e))throw e;results.push({stage:stageIndex,sourceSha256:source.sourceSha256,phase:'sale',status:'unresolved',reason:e.message,evidence:out});saveDoc('failure.json',{reason:e.message});}
   save(`checkpoint-${results.length}.json`,{results,dependencies:dependencies.snapshot(),budget:jev.budget});console.log(JSON.stringify({stage:stageIndex,phase:'sale',receipts:receipts.size,status:result?.status??'unresolved',calls:jev.budget.calls,cost:jev.budget.reportedCost}));
  }
  // Changed tenant evidence wakes unresolved facts, even when no particular
  // future document was known when the sale was posted.
  for(const [key,receipt] of receipts){
   if(settled.has(key)||reviewRequired.has(key)||!['posted_verified','existing_source_verified'].includes(receipt.result.status)||supportedTender(receipt.result))continue;
   const candidates=posContextCandidates(known.values(),receipt.source);
   if(!dependencies.claim(key,dependencyEvidence(candidates)))continue;
   const out=join(config.out,`resume-tender-${stageIndex}-${receipt.source.id}`),saveDoc=retain(out);
   saveDoc('dependency-claimed.json',dependencies.snapshot());
   try{
    const result=await resumePosTender({receipt,candidates:candidates.map(plain),company,jev,save:saveDoc});
    if(result.review)reviewRequired.add(key);
    dependencies.finish(key,result.resolved,result.review);saveDoc('result.json',result);
    results.push({stage:stageIndex,phase:'tender_resume',sourceSha256:key,status:result.review?'needs_review':result.resolved?'resolved':'unresolved',reason:result.reason,tender:result.tender,evidence:out});
   }catch(e){
    if(jev.budget.stopped||!recoverable(e))throw e;
    dependencies.finish(key,false);saveDoc('failure.json',{reason:e.message});
    results.push({stage:stageIndex,phase:'tender_resume',sourceSha256:key,status:'unresolved',reason:e.message,evidence:out});
   }
   saveDoc('dependencies.json',dependencies.snapshot());
  }
  // Dependencies: only existing verified sale records can enter settlement.
  for(const [key,receipt] of receipts){
   if(settled.has(key)||reviewRequired.has(key)||!['posted_verified','existing_source_verified'].includes(receipt.result.status))continue;
   if(!['card','cash'].includes(receipt.result.pos?.tender?.choice)||!supportedTender(receipt.result))continue;
   const cash=receipt.result.pos.tender.choice==='cash';
   try{
    const selected=cash?await selectCashSources({receipt,known:known.values(),company,jev}):await selectSettlement(receipt,company);
    if(!selected.documents){results.push({stage:stageIndex,phase:'settlement_pending',sourceSha256:key,status:'unresolved',reason:selected.reason});continue;}
    const signature=hash([key,...selected.documents.map(d=>d.sourceSha256)]);if(attempts.has(signature))continue;attempts.add(signature);
    const out=join(config.out,`settlement-${stageIndex}-${receipt.source.id}`),saveDoc=retain(out);
    const result=await (cash?cashSettlementFlow:settlementFlow)({documents:selected.documents.map(plain),saleId:receipt.result.id,rpc,jev,companyId:m.companyId,save:saveDoc});
    if(result.complete){settled.add(key);if(result.mutationPerformed)for(const movement of (cash?result.finalMovements:[result.finalBank]))for(const document of selected.documents)await attach(document,'account.move',movement.move_id[0]);}
    saveDoc('result.json',result);results.push({stage:stageIndex,phase:'settlement',sourceSha256:key,status:result.status,reason:result.reason??null,recordId:result.id??null,evidence:out});
    save(`checkpoint-${results.length}.json`,{results,dependencies:dependencies.snapshot(),budget:jev.budget});console.log(JSON.stringify({stage:stageIndex,phase:'settlement',settled:settled.size,status:result.status,calls:jev.budget.calls,cost:jev.budget.reportedCost}));
   }catch(e){if(jev.budget.stopped||!recoverable(e))throw e;results.push({stage:stageIndex,phase:'settlement',sourceSha256:key,status:'unresolved',reason:e.message});}
  }
  save(`stage-${stageIndex}-result.json`,{results,dependencies:dependencies.snapshot(),budget:jev.budget});
 }
}catch(e){failure=e.message;}finally{
 save('report.json',{scope:'stage-ordered POS sale and supported card/cash settlement subset',complete:false,results,dependencies:dependencies.snapshot(),reviewRequired:[...reviewRequired],receipts:[...receipts].map(([sha,r])=>({sourceSha256:sha,sourceId:r.source.id,status:r.result.status,tender:r.result.pos?.tender?.choice??null,settled:settled.has(sha)})),budget:jev.budget,failure,elapsedMs:performance.now()-start});audit.close();console.log(JSON.stringify({receipts:receipts.size,settled:settled.size,failure,calls:jev.budget.calls,cost:jev.budget.reportedCost}));
}
