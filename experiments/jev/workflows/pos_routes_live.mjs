import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {hash} from '../mapping/packet.mjs';
import {jevEvaluator} from '../branching/jev.mjs';
import {classifyPosRoute} from './pos_routes.mjs';
const [fixturePath,outPath,priorPath]=process.argv.slice(2),root=resolve(fixturePath),out=resolve(outPath);
const read=p=>JSON.parse(readFileSync(p));const manifest=read(join(root,'manifest.json')),prior=read(priorPath).budget;
mkdirSync(out,{mode:0o700});const save=(n,v)=>writeFileSync(join(out,n),JSON.stringify(v,null,2)+'\n',{flag:'wx',mode:0o600});
const jev=await jevEvaluator({out,maxCalls:100,priorReserved:prior.reserved,priorCalls:prior.priorDispatchReservations+prior.calls,maxTotalCalls:50000,maxTotalReserved:15,retryPolicy:{maxRetries:6,baseDelayMs:1000,maxDelayMs:30000,baseTimeoutMs:30000,maxTimeoutMs:60000}});
const results=[];let failure;const start=performance.now();
save('scope.json',{scope:manifest.scope,fixtureManifestHash:hash(readFileSync(join(root,'manifest.json'))),codeHashes:Object.fromEntries(['pos_routes.mjs','pos_routes_live.mjs','../branching/jev.mjs','../branching/jev-typesafe.mjs','../branching/jev_core.mjs'].map(n=>[n,hash(readFileSync(new URL(n,import.meta.url)))])),odooWrites:0});
try{
 for(const c of manifest.cases){
  const d=c.document,raw=readFileSync(join(root,d.path)),text=raw.toString('utf8');if(hash(raw)!==d.sourceSha256||hash(text)!==d.textSha256)throw Error('Fixture hash mismatch');
  if(c.availableContext.length)throw Error('Context not loaded by this isolated suite');
  const route=await classifyPosRoute({document:{id:d.id,text,sourceSha256:d.sourceSha256,textSha256:d.textSha256},company:manifest.company,jev,save:(n,v)=>save(c.id+'-'+n,v)});
  results.push({id:c.id,route});save('checkpoint-'+results.length+'.json',{results,budget:jev.budget});
 }
}catch(e){failure=e.message;}finally{save('report.json',{results,failure,budget:jev.budget,elapsedMs:performance.now()-start});console.log(JSON.stringify({cases:results.length,failure,budget:jev.budget}));}
