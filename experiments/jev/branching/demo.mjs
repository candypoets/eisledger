import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';import {fileURLToPath} from 'node:url';import {dirname,resolve,join} from 'node:path';
import {PayrollMachine} from './machine.mjs';import {ReadOnlyContext,retainedTransport} from './context.mjs';import {planBuilder} from './plan.mjs';
const lab=resolve(dirname(fileURLToPath(import.meta.url)),'..');const read=p=>JSON.parse(readFileSync(p));
export function loadFixtures(){return {fixtures:read(join(lab,'runs/mapping-frozen-v5/fixtures.json')),metadata:read(join(lab,'runs/mapping-frozen-v5/metadata.json')),gold:read(join(lab,'runs/mapping-label-audit/gold.corrected.private.json'))};}
// Test driver only. The machine and context loader never import expected labels.
export function scripted(fixture,gold,override){return async(packet,{node})=>{
 const answers={};for(const [key,q] of Object.entries(packet.questions)){
  let choice;if(key==='kind')choice=fixture.sources.find(d=>d.id===packet.state.document.id).role;
  else if(key==='evidence_status')choice='sufficient';
  else if(key==='configuration_status')choice='missing';
  else if(key==='record'){
   const kind=node.slice(6),label=gold['record_'+kind],old=fixture.records.find(r=>r.key===label);choice=old?`${kind}_${old.id}`:label;
  }else choice=gold[key];
  if(!Object.hasOwn(q.criteria,choice))choice=key==='kind'?'other':'NONE';
  answers[key]={type:'choice',choice,probabilities:{[choice]:1},origin:'SCRIPTED OFFLINE TEST — NOT JEV'};
 }
 override?.(answers,packet,node);return {answers};
};}
export async function demo(fixture,metadata,gold,override){const context=new ReadOnlyContext({tenant:fixture.tenant,transport:retainedTransport(fixture)});
 const documents=fixture.sources.filter(d=>d.primary).map(({role,...doc})=>doc);
 const machine=new PayrollMachine({tenant:fixture.tenant,companyId:fixture.recordScope.company,documents,metadata,context,omitCandidate:fixture.omitCandidate,evaluate:scripted(fixture,gold,override),planBuilder:planBuilder(fixture,metadata)});
 return machine.run();}
async function main(){const {fixtures,metadata,gold}=loadFixtures();const out=resolve(process.argv[2]??join(lab,'runs/branching-offline-v1'));mkdirSync(out,{mode:0o700});
 const summary=[];for(const fixture of fixtures){const result=await demo(fixture,metadata,gold[fixture.id]);writeFileSync(join(out,fixture.id+'.json'),JSON.stringify({driver:'SCRIPTED OFFLINE TEST, NO JEV OR SOL CALLS',...result},null,2)+'\n',{flag:'wx',mode:0o600});if(result.plan.compiled?.rpcPlan.steps.length)writeFileSync(join(out,fixture.id+'.rpc-plan.json'),JSON.stringify(result.plan.compiled.rpcPlan,null,2)+'\n',{flag:'wx',mode:0o600});summary.push({case:fixture.id,nodes:result.trace.length,contextQueries:result.contextAudit.length,maxPacketBytes:Math.max(0,...result.trace.map(t=>t.bytes)),facts:Object.keys(result.facts).length,handoffs:result.handoffs.map(h=>({node:h.node,reason:h.reason})),rpcSteps:result.plan.compiled?.rpcPlan.steps.length??0});}
 writeFileSync(join(out,'summary.json'),JSON.stringify({driver:'scripted offline only',paidCalls:0,odooWrites:0,summary},null,2)+'\n',{flag:'wx',mode:0o600});console.log(JSON.stringify({out,summary},null,2));}
if(process.argv[1]===fileURLToPath(import.meta.url))main().catch(e=>{console.error(e.message);process.exitCode=1;});
