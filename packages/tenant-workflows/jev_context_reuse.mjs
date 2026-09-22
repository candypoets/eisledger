import {createHash} from 'node:crypto';

// Deliberately limited to pure selection from the complete packet's source and
// company snapshot, including exact payroll source-fact selections. Native reads,
// accounting decisions and failures are not cached.
const reusableNodes=new Set(['retrieve_invoice_context','pos_context_roles','vault.filing_inputs.v2','vault.filing_inputs.v3','vault.annual_inputs.v2']);
const payrollSourceNode=/^(company_identity|employer_notice|employee_identity|contract_terms|period_inputs|tax_card_inputs)(:part[12])*$/;
const reusable=(packet,node)=>reusableNodes.has(node)||(payrollSourceNode.test(node??'')&&packet?.state?.task?.kind==='source_input_selection');
function plainJson(value,ancestors=new Set()){
 if(value===null||typeof value==='string'||typeof value==='boolean')return true;
 if(typeof value==='number')return Number.isFinite(value);
 if(typeof value!=='object'||ancestors.has(value)||(!Array.isArray(value)&&Object.getPrototypeOf(value)!==Object.prototype)||Object.getOwnPropertySymbols(value).length)return false;
 ancestors.add(value);const valid=(Array.isArray(value)?Array.from(value):Object.values(value)).every(v=>plainJson(v,ancestors));ancestors.delete(value);return valid;
}
export function reuseJobContext(ask,{onReuse=()=>{},maxEntries=512}={}){
 if(!Number.isInteger(maxEntries)||maxEntries<1)throw Error('Positive context reuse bound required');
 const entries=new Map(),stats={hits:0,misses:0,evictions:0};
 async function reused(packet,options={}){
  if(!reusable(packet,options.node)||Object.keys(options).some(key=>key!=='node')||!plainJson(packet))return ask(packet,options);
  const serialized=JSON.stringify(packet),packetSha256=createHash('sha256').update(serialized).digest('hex'),key=options.node+':'+packetSha256;
  let entry=entries.get(key);
  if(entry){
   stats.hits++;entries.delete(key);entries.set(key,entry);
   onReuse({node:options.node,packetSha256,inFlight:!entry.settled});
  }else{
   stats.misses++;
   while(entries.size>=maxEntries){entries.delete(entries.keys().next().value);stats.evictions++;}
   entry={settled:false};entries.set(key,entry);
   // Own a detached packet and answer: one handler cannot change another's view.
   entry.promise=Promise.resolve().then(()=>ask(JSON.parse(serialized),{...options})).then(result=>{
    entry.settled=true;return structuredClone(result);
   },error=>{if(entries.get(key)===entry)entries.delete(key);throw error;});
  }
  return structuredClone(await entry.promise);
 }
 return {ask:reused,stats};
}
