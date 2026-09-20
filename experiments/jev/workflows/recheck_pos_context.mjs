// Classification-only follow-up over retained sources. No Odoo transport or writes.
import {readFileSync,writeFileSync,mkdirSync,readdirSync} from 'node:fs';
import {join} from 'node:path';
import {classifyPos} from './pos_classification.mjs';
import {jevEvaluator} from '../branching/jev.mjs';
import {JevDecisionError} from '../branching/jev_core.mjs';
import {hash} from '../mapping/packet.mjs';
const read=p=>JSON.parse(readFileSync(p)),root=process.argv[2],out=process.argv[3],report=read(join(root,'execution/report.json'));
mkdirSync(out,{mode:0o700});const save=(n,v)=>writeFileSync(join(out,n),JSON.stringify(v,null,2)+'\n',{flag:'wx',mode:0o600});
const company=read(join(root,'execution/0-request.json')).packet.state.company;
const available=new Map();for(const name of readdirSync(join(root,'execution')).filter(n=>/^stage-\d+-sources\.json$/.test(n))){const p=join(root,'execution',name);let s;try{s=read(p);}catch{continue;}for(const d of s.documents)available.set(d.sourceSha256,d);}
const summaries=report.results.filter(r=>r.phase==='sale'&&r.evidence).filter(r=>{try{return read(join(r.evidence,'result.json')).pos?.form?.choice==='summary';}catch{return false;}}).map(r=>available.get(r.sourceSha256));
const jev=await jevEvaluator({out,maxCalls:200,priorReserved:report.budget.reserved,priorCalls:report.budget.priorDispatchReservations+report.budget.calls,maxTotalCalls:50000,maxTotalReserved:15,retryPolicy:{maxRetries:6,baseDelayMs:1000,maxDelayMs:30000,baseTimeoutMs:30000,maxTimeoutMs:60000}});
const results=[];let failure;
save('scope.json',{scope:'classification-only; no Odoo write, no private expectations',companyOrigin:'retained native company read in original run',codeHashes:Object.fromEntries(['pos_classification.mjs','../branching/jev_core.mjs'].map(n=>[n,hash(readFileSync(new URL(n,import.meta.url)))]))});
try{
 for(const entry of report.results.filter(r=>r.phase==='sale'&&r.evidence)){
  let prior;try{prior=read(join(entry.evidence,'result.json'));}catch{continue;}
  if(prior.pos?.form?.choice!=='sale')continue;
  const d=available.get(entry.sourceSha256);
  if(hash(readFileSync(d.sourcePath))!==d.sourceSha256||hash(d.text)!==d.textSha256)throw Error('Source hash mismatch');
  const {sourcePath,kind,stage,...document}=d;
  const context=read(join(entry.evidence,'context.json'));
  for(const summary of summaries.filter(s=>s&&s.stage<=entry.stage))if(!context.some(c=>c.id===summary.id)){const {sourcePath,kind,stage,...source}=summary;context.push(source);}
  try{
   const decisions=await classifyPos({documents:[document],contextDocuments:context,company,jev,save:(n,v)=>save(d.id+'-'+n,v)});
   results.push({sourceSha256:d.sourceSha256,reference:entry.reference,before:prior.pos,after:decisions});
  }catch(e){if(jev.budget.stopped||!(e instanceof JevDecisionError))throw e;results.push({sourceSha256:d.sourceSha256,status:'unresolved',reason:e.message});}
 }
}catch(e){failure=e.message;}finally{save('report.json',{scope:'classification-only',results,budget:jev.budget,failure});console.log(JSON.stringify({cases:results.length,calls:jev.budget.calls,cost:jev.budget.reportedCost,failure}));}
