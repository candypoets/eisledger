import {writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
const hash = value => createHash('sha256').update(typeof value === 'string' ? value : JSON.stringify(value)).digest('hex');
export class JevDecisionError extends Error { constructor(message,node){super(message);this.name='JevDecisionError';this.node=node;} }
class JevInvariantError extends Error {constructor(message){super(message);this.name='JevInvariantError';}}

export function retryDelay(error,attempt,policy){
 if(['JevInvariantError','AI_InvalidArgumentError'].includes(error?.name))return null;
 if(attempt>=policy.maxRetries)return null;
 const status=error?.statusCode;
 const transient=[408,429,500,502,503,504,529].includes(status)||
  !Number.isInteger(status);
 if(!transient)return null;
 const header=error?.responseHeaders?.['retry-after'];
 let serverDelay=0;
 if(/^\d+$/.test(String(header)))serverDelay=Number(header)*1000;
 else if(typeof header==='string'&&Number.isFinite(Date.parse(header)))serverDelay=Math.max(0,Date.parse(header)-Date.now());
 if(serverDelay>300000)return null;
 return Math.max(serverDelay,Math.min(policy.maxDelayMs,policy.baseDelayMs*2**attempt));
}

export function createJevEvaluator({out,evaluate,model,costMode='reported',priorReserved=0,priorCalls=0,maxCalls=32,maxTotalCalls=100,maxTotalReserved=.25,retryPolicy={},sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms))}){
 if(!['reported','reserved'].includes(costMode))throw Error('Invalid cost mode');
 const policy={maxRetries:0,baseDelayMs:1000,maxDelayMs:30000,baseTimeoutMs:30000,maxTimeoutMs:60000,...retryPolicy};
 if(!Number.isInteger(maxTotalCalls)||maxTotalCalls<priorCalls||!Number.isFinite(maxTotalReserved)||maxTotalReserved<priorReserved)throw Error('Invalid cumulative budget');
 if(!Number.isInteger(policy.maxRetries)||policy.maxRetries<0||policy.maxRetries>10||![policy.baseDelayMs,policy.maxDelayMs,policy.baseTimeoutMs,policy.maxTimeoutMs].every(v=>Number.isFinite(v)&&v>0))throw Error('Invalid retry policy');
 const budget={calls:0,reserved:priorReserved,newReserved:0,reportedCost:costMode==='reported'?0:null,costMode,stopped:false,priorDispatchReservations:priorCalls,maxTotalCalls,maxTotalReserved,maxCalls,retries:0};
 const save=(file,data)=>writeFileSync(join(out,file),JSON.stringify(data,null,2)+'\n',{flag:'wx',mode:0o600,flush:true});
 function jsonCompatible(value,ancestors=new Set()){
  if(value===null||typeof value==='string'||typeof value==='boolean')return true;
  if(typeof value==='number')return Number.isFinite(value);
  if(typeof value!=='object'||ancestors.has(value)||(!Array.isArray(value)&&Object.getPrototypeOf(value)!==Object.prototype))return false;
  if(Object.getOwnPropertySymbols(value).length)return false;
  ancestors.add(value);const valid=(Array.isArray(value)?Array.from(value):Object.values(value)).every(v=>jsonCompatible(v,ancestors));ancestors.delete(value);return valid;
 }
 async function ask(packet,{node}){
  if(!jsonCompatible(packet))throw new JevInvariantError('Evaluation packet must contain only finite JSON-compatible values');
  const packetHash=hash(packet);
  for(let attempt=0;;attempt++){
   if(budget.stopped)throw Error('Provider stopped');
   if(hash(packet)!==packetHash)throw Error('Packet changed during retry');
   const estimate=(Buffer.byteLength(JSON.stringify(packet))*2+4096)*.042/1e6;
   if(budget.calls>=maxCalls||budget.calls+priorCalls>=maxTotalCalls||Math.max(budget.reserved,priorReserved+(budget.reportedCost??0))+estimate>maxTotalReserved){budget.stopped=true;throw Error('Budget reached');}
   const i=budget.calls++,timeoutMs=Math.min(policy.maxTimeoutMs,policy.baseTimeoutMs*(1+attempt/2));
   budget.reserved+=estimate;budget.newReserved+=estimate;
   save(`${i}-request.json`,{node,model:typeof model==='string'?model:undefined,packet,sha256:packetHash,estimate,attempt,timeoutMs,budget:{...budget}});
   const signal=AbortSignal.timeout(timeoutMs),start=performance.now();
   try{
    const result=await evaluate({model,...packet,maxRetries:0,abortSignal:signal});
    const rawCost=result.providerMetadata?.gateway?.cost,cost=Number(rawCost);
    save(`${i}-response.json`,{node,attempt,model:result.model,answers:result.answers,usage:result.usage,providerMetadata:result.providerMetadata,elapsedMs:performance.now()-start});
    // Direct providers do not report billed cost. Retain the entire dispatch
    // reservation, even on success; never present estimated spend as billing.
    if(costMode==='reserved'){
     const tokens=result.usage?.inputTokens;
     if(!Number.isSafeInteger(tokens)||tokens<0||tokens*.042/1e6>estimate)throw new JevInvariantError('Invalid usage or reservation exceeded');
     console.error(JSON.stringify({node,call:budget.calls,attempt,cost:null,reserved:budget.reserved}));
     return {answers:result.answers};
    }
    if(!['number','string'].includes(typeof rawCost)||(typeof rawCost==='string'&&!rawCost.trim())||!Number.isFinite(cost)||cost<0)throw new JevInvariantError('Missing cost');
    budget.reportedCost+=cost;
    if(budget.reportedCost>budget.newReserved||(result.providerMetadata?.gateway?.routing?.totalProviderAttemptCount??1)!==1)throw new JevInvariantError('Unexpected cost or provider attempts');
    // Settle a confirmed response at its actual reported cost. Failed/unknown
    // attempts keep their reservation. Historical prior reservations are retained.
    budget.reserved+=cost-estimate;
    if(budget.reserved>maxTotalReserved)throw new JevInvariantError('Actual cost exceeded budget');
    console.error(JSON.stringify({node,call:budget.calls,attempt,cost}));return {answers:result.answers};
   }catch(error){
    let errorType=null;
    try{const body=typeof error?.responseBody==='string'?JSON.parse(error.responseBody):null;const type=body?.error?.type??body?.error?.code;
     if(['overloaded_error','rate_limit_error','api_error','provider_error','gateway_error','insufficient_credits','customer_verification_required','max_tokens_exceeded'].includes(type))errorType=type;
    }catch{}
    const delayMs=retryDelay(error,attempt,policy),retryAfter=error?.responseHeaders?.['retry-after'];
    const errorName=/^(?:AI_)?[A-Za-z]*Error$/.test(error?.name??'')?error.name:null;
    save(`${i}-error.json`,{node,attempt,statusCode:Number.isInteger(error?.statusCode)?error.statusCode:null,errorName,errorType,isRetryable:typeof error?.isRetryable==='boolean'?error.isRetryable:null,deadlineReached:signal.aborted,retryAfterSeconds:/^\d+$/.test(String(retryAfter))?Number(retryAfter):null,retryScheduled:delayMs!==null,delayMs,reason:'provider_error_or_ambiguous_dispatch',elapsedMs:performance.now()-start});
    if(delayMs===null){
     if(error instanceof JevInvariantError||[401,402,403,404].includes(error?.statusCode)){budget.stopped=true;throw Error('Jev stopped');}
     throw new JevDecisionError('Jev decision unresolved after bounded attempts',node);
    }
    budget.retries++;
    console.error(JSON.stringify({node,event:'jev_retry',attempt:attempt+1,delayMs,statusCode:error?.statusCode??null}));
    // Only the decision request is repeated. No Odoo operation is inside this loop.
    // Failed/unknown charges retain their full reservation; the next attempt also
    // reserves its own maximum before dispatch.
    await sleep(delayMs);
   }
  }
 }
 return {ask,budget};
}
