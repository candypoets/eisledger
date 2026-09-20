import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {facetSlices,resolveFacets} from './facets.mjs';
import {jevEvaluator} from '../branching/jev.mjs';
import {hash} from '../mapping/packet.mjs';
const read=p=>JSON.parse(readFileSync(p)),config=read(process.argv[2]),prior=read(config.priorReport).budget;
mkdirSync(config.out);const save=(n,v)=>writeFileSync(join(config.out,n),JSON.stringify(v,null,2)+'\n',{flag:'wx'});
const jev=await jevEvaluator({out:config.out,priorReserved:prior.reserved,priorCalls:prior.priorDispatchReservations+prior.calls,maxTotalCalls:config.maxTotalCalls,maxTotalReserved:config.maxTotalReserved,maxCalls:100});
const results=[];let failure;
try{
 for(const pending of read(config.facetsReport).results.filter(r=>r.status==='needs_source_segmentation')){
  const dir=join(config.intakeRoot,pending.scenario),stage=read(join(dir,`stage-${pending.stage}-inputs.json`));
  const document=stage.documents.find(d=>d.sha256===pending.sourceSha256);
  if(!document||hash(document.text)!==document.textSha256||hash(readFileSync(document.path))!==document.sha256)throw Error('Source integrity mismatch');
  document.id='d_'+document.sha256.slice(0,20);
  const company=read(join(dir,'stage-0','0-request.json')).packet.state.tenantCompany;
  const slices=facetSlices(document,company),routes={},unresolved=new Set();
  for(const [index,spec] of slices.entries()){
   async function ask(questions,suffix=''){
    const packet={...spec.packet,questions};
    if(Buffer.byteLength(JSON.stringify(packet))>40000){const entries=Object.entries(questions);if(entries.length<2)throw Error('Full source requires contextual segmentation');const middle=Math.ceil(entries.length/2);return {...await ask(Object.fromEntries(entries.slice(0,middle)),suffix+'a'),...await ask(Object.fromEntries(entries.slice(middle)),suffix+'b')};}
    return (await jev.ask(packet,{node:`${document.id}/slice${index}${suffix}`})).answers;
   }
   const selected=resolveFacets(document,spec.spans,await ask(spec.packet.questions));
   for(const [domain,span] of Object.entries(selected.routes))(routes[domain]??=[]).push(span);
   for(const domain of selected.unresolved)unresolved.add(domain);
  }
  results.push({...pending,status:'routed',slices:slices.length,routes,unresolved:[...unresolved]});
 }
}catch(e){failure=e.message;}finally{save('report.json',{budget:jev.budget,results,failure});console.log(JSON.stringify({documents:results.length,calls:jev.budget.calls,cost:jev.budget.reportedCost,failure}));}
