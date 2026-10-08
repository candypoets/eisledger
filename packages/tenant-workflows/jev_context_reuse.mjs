import {createHash} from 'node:crypto';
import {mkdirSync,readFileSync,writeFileSync,renameSync} from 'node:fs';
import {join} from 'node:path';

// Deliberately limited to pure selection from the complete packet's source and
// company snapshot, including exact payroll source-fact selections. Native reads,
// accounting decisions and failures are not cached.
const reusableNodes=new Set(['retrieve_invoice_context','pos_context_roles','vault.filing_inputs.v2','vault.filing_inputs.v3','vault.annual_inputs.v2','bank_statement_source_balances']);
const payrollSourceNode=/^(company_identity|employer_notice|employee_identity|contract_terms|period_inputs|tax_card_inputs)(:part[12])*$/;
const reusable=(packet,node)=>reusableNodes.has(node)||(payrollSourceNode.test(node??'')&&packet?.state?.task?.kind==='source_input_selection');
// Decision inputs retain all values and printed quotations. Repeated extraction
// fingerprints and field-name metadata belong in the durable packet, not every
// classifier prompt. The cache continues hashing that original complete packet.
export function projectDecisionFacts(value){
 if(Array.isArray(value))return value.map(projectDecisionFacts);
 if(!value||typeof value!=='object')return value;
 return Object.fromEntries(Object.entries(value).map(([key,item])=>{
  if(key==='source'&&item&&typeof item==='object'&&item.evidenceKind==='model_structured_extraction')
   return [key,Object.fromEntries(Object.entries(item).filter(([name])=>!['imageSha256','sourceSha256','field','evidenceKind'].includes(name)))];
  return [key,projectDecisionFacts(item)];
 }));
}
function plainJson(value,ancestors=new Set()){
 if(value===null||typeof value==='string'||typeof value==='boolean')return true;
 if(typeof value==='number')return Number.isFinite(value);
 if(typeof value!=='object'||ancestors.has(value)||(!Array.isArray(value)&&Object.getPrototypeOf(value)!==Object.prototype)||Object.getOwnPropertySymbols(value).length)return false;
 ancestors.add(value);const valid=(Array.isArray(value)?Array.from(value):Object.values(value)).every(v=>plainJson(v,ancestors));ancestors.delete(value);return valid;
}
export function reuseJobContext(ask,{onReuse=()=>{},maxEntries=512,cacheDirectory=null}={}){
 if(!Number.isInteger(maxEntries)||maxEntries<1)throw Error('Positive context reuse bound required');
 const entries=new Map(),stats={hits:0,misses:0,evictions:0};
 if(cacheDirectory)mkdirSync(cacheDirectory,{recursive:true,mode:0o700});
 async function reused(packet,options={}){
  if(!reusable(packet,options.node)||Object.keys(options).some(key=>key!=='node')||!plainJson(packet))return ask(packet,options);
  const serialized=JSON.stringify(packet),packetSha256=createHash('sha256').update(serialized).digest('hex'),key=options.node+':'+packetSha256;
  let entry=entries.get(key);
  const path=cacheDirectory?join(cacheDirectory,createHash('sha256').update('pure-source-selection-v1:'+key).digest('hex')+'.json'):null;
  if(!entry&&path){
   try{
    const saved=JSON.parse(readFileSync(path,'utf8'));
    if(saved.key===key&&plainJson(saved.result)&&saved.result?.answers){
     entry={settled:true,promise:Promise.resolve(saved.result)};
    }
   }catch(error){if(!['ENOENT','SyntaxError'].includes(error.code??error.name))throw error;}
  }
  if(entry){
   stats.hits++;entries.delete(key);entries.set(key,entry);
   onReuse({node:options.node,packetSha256,inFlight:!entry.settled});
  }else{
   stats.misses++;
   while(entries.size>=maxEntries){entries.delete(entries.keys().next().value);stats.evictions++;}
   entry={settled:false};entries.set(key,entry);
   // Own a detached packet and answer: one handler cannot change another's view.
   entry.promise=Promise.resolve().then(()=>ask(JSON.parse(serialized),{...options})).then(result=>{
    if(path&&plainJson(result)&&result?.answers){
     const temporary=path+'.'+process.pid+'.tmp';
     writeFileSync(temporary,JSON.stringify({key,result}),{mode:0o600});renameSync(temporary,path);
    }
    entry.settled=true;return structuredClone(result);
   },error=>{if(entries.get(key)===entry)entries.delete(key);throw error;});
  }
  return structuredClone(await entry.promise);
 }
 return {ask:reused,stats};
}
