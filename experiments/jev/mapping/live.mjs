// Synthetic-only, one campaign, no retries/resume. Does not read evaluator labels.
import { readFileSync,writeFileSync,mkdirSync,statSync,lstatSync,readdirSync } from 'node:fs';
import { dirname,resolve,join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { hash } from './packet.mjs';
const here=dirname(fileURLToPath(import.meta.url)),lab=resolve(here,'..');
const frozen=resolve(lab,'runs/mapping-frozen-v5'),out=resolve(lab,'runs/mapping-live-v1');
export function estimate(request){return (Buffer.byteLength(JSON.stringify(request))*2+4096)*.042/1e6;}
export function budgetAllows(count,reserved,next){return count<100&&reserved+next<=.25;}
async function main(){
 const cases=JSON.parse(readFileSync(join(frozen,'fixtures.json'))).map(c=>c.id);
 const packets=cases.map(id=>JSON.parse(readFileSync(join(frozen,id+'.packet.json'))));
 const estimates=packets.map(p=>estimate(p.request));
 const preflight={calls:packets.length,estimatedUpperSpend:estimates.reduce((a,b)=>a+b,0),rateUsdPerMillionInput:.042,priceSource:'https://typesafe.ai/blog/introducing-system-one-models-and-jev',rateChecked:'2026-09-17',estimateMethod:'2 tokens per UTF-8 byte plus 4096 overhead; budget bound, not a tokenizer measurement',maxRequestBytes:Math.max(...packets.map(p=>Buffer.byteLength(JSON.stringify(p.request)))),maxStateBytes:Math.max(...packets.map(p=>Buffer.byteLength(p.request.state))),goldSent:false,retention:'Gateway standard retention, synthetic-only, same convention as existing lab',maxCalls:100,maxSpend:.25};
 if(packets.length>100||preflight.estimatedUpperSpend>.25)throw Error('preflight budget exceeded');
 for(const p of packets){for(const q of Object.values(p.request.questions))if(q.type!=='choice'||!q.instructions||Object.keys(q.criteria).length>255)throw Error('invalid question');if(/"expected"|"gold"|successful Sol|final accounting state/.test(JSON.stringify(p.request)))throw Error('packet label leak');}
 if(process.argv[2]!=='run'){console.log(JSON.stringify(preflight,null,2));return;}
 const keyPath=process.env.EISLEDGER_JEV_KEY_FILE??'/root/.config/eisledger-lab/jev-gateway.key';
 if(process.env.AI_GATEWAY_API_KEY)throw Error('Use the existing private key file only');
 if(lstatSync(keyPath).isSymbolicLink()||!statSync(keyPath).isFile()||(statSync(keyPath).mode&0o077))throw Error('invalid key file permissions');
 const apiKey=readFileSync(keyPath,'utf8').trim();if(!apiKey)throw Error('empty key');
 const {experimental_evaluate:evaluate}=await import('ai');const {createGateway}=await import('@ai-sdk/gateway');const model=createGateway({apiKey}).evaluationModel('typesafe-ai/jev');
 mkdirSync(out,{mode:0o700});const save=(f,v)=>writeFileSync(join(out,f),JSON.stringify(v,null,2)+'\n',{mode:0o600,flag:'wx',flush:true});
 save('manifest.json',{...preflight,startedAt:new Date().toISOString(),frozenManifest:JSON.parse(readFileSync(join(frozen,'manifest.json'))),requestHashes:packets.map(p=>hash(p.request)),codeHashes:Object.fromEntries(readdirSync(here).filter(f=>f.endsWith('.mjs')).map(f=>[f,hash(readFileSync(join(here,f)))])),paidRunsBeforeThisCampaign:0});
 let reserved=0,actual=0,count=0,stop=null;
 for(let i=0;i<packets.length;i++){
  if(!budgetAllows(count,Math.max(reserved,actual),estimates[i])){stop='budget';break;}
  reserved+=estimates[i];count++;
  save(`${i}-request.json`,{id:cases[i],sha256:hash(packets[i].request),request:packets[i].request,reservedThisCall:estimates[i],reservedTotal:reserved,dispatchIntentAt:new Date().toISOString()});
  const start=performance.now();let result;
  try{const r=await evaluate({model,...packets[i].request,maxRetries:0,abortSignal:AbortSignal.timeout(30000)});result={status:'ok',id:cases[i],latencyMs:performance.now()-start,answers:r.answers,usage:r.usage??null,providerMetadata:r.providerMetadata??null,warnings:r.warnings??[],rounding:r.rounding??null};}
  catch(e){result={status:'error',id:cases[i],latencyMs:performance.now()-start,error:{name:['AI_APICallError','AI_InvalidResponseDataError','AbortError','TimeoutError'].includes(e?.name)?e.name:'provider_error',statusCode:Number.isInteger(e?.statusCode)?e.statusCode:null},dispatchAmbiguous:true};}
  save(`${i}-response.json`,result);
  if(result.status!=='ok'){stop='provider_error_or_ambiguous_dispatch';console.log(JSON.stringify({id:cases[i],stop}));break;}
  const cost=Number(result.providerMetadata?.gateway?.cost);
  if(result.providerMetadata?.gateway?.cost===undefined||!Number.isFinite(cost)||cost<0){stop='missing_or_invalid_reported_cost';break;}
  actual+=cost;
  const attempts=result.providerMetadata?.gateway?.routing?.totalProviderAttemptCount;
  if(attempts!==undefined&&attempts!==1){stop='unexpected_provider_attempt_count';break;}
  console.log(JSON.stringify({id:cases[i],latencyMs:result.latencyMs,cost,actual}));
  if(actual>.25){stop='reported_cost_exceeded_estimate';break;}
 }
 save('accounting.json',{dispatched:count,reservedUpperSpend:reserved,reportedCost:actual,stop,finished:count===packets.length&&!stop,finishedAt:new Date().toISOString(),ambiguousDispatchMayHaveAdditionalCost:stop==='provider_error_or_ambiguous_dispatch'});
 console.log(JSON.stringify({out,dispatched:count,reportedCost:actual,stop}));
}
if(process.argv[1]===fileURLToPath(import.meta.url))main().catch(e=>{console.error(e.message);process.exitCode=1;});
