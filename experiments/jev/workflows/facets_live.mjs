import {readFileSync,readdirSync,mkdirSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {facetPacket,resolveFacets} from './facets.mjs';
import {jevEvaluator} from '../branching/jev.mjs';
import {hash} from '../mapping/packet.mjs';
const read=p=>JSON.parse(readFileSync(p)),config=read(process.argv[2]),prior=read(config.priorReport).budget;
mkdirSync(config.out);const save=(n,v)=>writeFileSync(join(config.out,n),JSON.stringify(v,null,2)+'\n',{flag:'wx'});
const jev=await jevEvaluator({out:config.out,priorReserved:prior.reserved,priorCalls:prior.priorDispatchReservations+prior.calls,maxTotalCalls:config.maxTotalCalls,maxTotalReserved:config.maxTotalReserved,maxCalls:3000});
const results=[];let failure;
try{
 for(const scenario of config.scenarios){
  const directory=join(config.intakeRoot,scenario),seen=new Set();
  const first=read(join(directory,'stage-0','0-request.json')).packet.state.tenantCompany;
  const stages=readdirSync(directory).filter(n=>/^stage-\d+-inputs\.json$/.test(n)).sort((a,b)=>Number(a.match(/\d+/)[0])-Number(b.match(/\d+/)[0]));
  for(const filename of stages){
   const stage=read(join(directory,filename));
   for(const document of stage.documents){
    if(seen.has(document.sha256))continue;seen.add(document.sha256);
    if(hash(document.text)!==document.textSha256||hash(readFileSync(document.path))!==document.sha256)throw Error('Source integrity mismatch');
    document.id='d_'+document.sha256.slice(0,20);
    let spec;try{spec=facetPacket(document,first);}catch{results.push({scenario,stage:stage.stage_index,sourceSha256:document.sha256,status:'needs_source_segmentation'});continue;}
    async function ask(questions,suffix=''){
     const packet={...spec.packet,questions};
     if(Buffer.byteLength(JSON.stringify(packet))>40000){const entries=Object.entries(questions);if(entries.length<2)throw Error('Single facet needs narrower context');const middle=Math.ceil(entries.length/2);return {...await ask(Object.fromEntries(entries.slice(0,middle)),suffix+'a'),...await ask(Object.fromEntries(entries.slice(middle)),suffix+'b')};}
     return (await jev.ask(packet,{node:`${scenario}/stage${stage.stage_index}/${document.id}/facets${suffix}`})).answers;
    }
    const answers=await ask(spec.packet.questions),selection=resolveFacets(document,spec.spans,answers);
    results.push({scenario,stage:stage.stage_index,sourceSha256:document.sha256,primaryKind:read(join(directory,`stage-${stage.stage_index}`,'report.json')).sourceDecisions[document.sha256]?.kind,...selection});
   }
   save(`${scenario}-stage-${stage.stage_index}.json`,{budget:jev.budget,results:results.filter(r=>r.scenario===scenario&&r.stage===stage.stage_index)});
   console.log(JSON.stringify({scenario,stage:stage.stage_index,documentsProcessed:results.length,cost:jev.budget.reportedCost}));
  }
 }
}catch(e){failure=e.message;}finally{save('report.json',{budget:jev.budget,results,failure});console.log(JSON.stringify({documents:results.length,calls:jev.budget.calls,cost:jev.budget.reportedCost,failure}));}
