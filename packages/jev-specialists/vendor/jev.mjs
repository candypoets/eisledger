import {readFileSync,lstatSync} from 'node:fs';
import {TypeSafeClient} from '@typesafe-ai/sdk';
import {createJevEvaluator} from './jev_core.mjs';

export const MODEL='jev-1.13.0';
export const DEFAULT_KEY_FILE='/root/.config/eisledger-lab/typesafe.key';

function credentials(apiKey,keyFile){
 if(apiKey&&keyFile)throw Error('Choose TYPESAFE_API_KEY or EISLEDGER_TYPESAFE_KEY_FILE');
 if(keyFile){
  let stat;
  try{stat=lstatSync(keyFile);}catch(error){
   if(error.code==='ENOENT')throw Error(`TypeSafe key file missing: ${keyFile}. Store the API key there or configure TYPESAFE_API_KEY or EISLEDGER_TYPESAFE_KEY_FILE.`);
   throw error;
  }
  if(!stat.isFile()||stat.isSymbolicLink()||(stat.mode&0o077))throw Error('Private TypeSafe key file required');
  apiKey=readFileSync(keyFile,'utf8');
 }
 if(typeof apiKey!=='string'||!apiKey.trim())throw Error('Configure TYPESAFE_API_KEY or EISLEDGER_TYPESAFE_KEY_FILE');
 return apiKey.trim();
}

// Preserve the existing packet/answer contract; the SDK is confined here.
export async function jevEvaluator({apiKey=process.env.TYPESAFE_API_KEY,keyFile=process.env.EISLEDGER_TYPESAFE_KEY_FILE??(apiKey?undefined:DEFAULT_KEY_FILE),fetch,...options}={}){
 const client=new TypeSafeClient({apiKey:credentials(apiKey,keyFile),fetch,
  baseURL:'https://api.typesafe.ai',defaultModel:MODEL,retry:{maxRetries:0},logLevel:'off'});
 const evaluate=async({state,questions,abortSignal})=>{
  const nativeQuestions=Object.fromEntries(Object.entries(questions).map(([id,q])=>[id,q.type==='boolean'?{...q,type:'noul'}:q]));
  let result;
  try{
   result=await client.systemOne({model:MODEL,state,questions:nativeQuestions},{signal:abortSignal,timeout:300000,retry:{maxRetries:0}});
  }catch(error){
   // Normalize status and retry headers without propagating provider messages,
   // which can contain source text or credentials.
   const type=error?.body?.detail?.error_type;
   throw Object.assign(new Error('TypeSafe request failed'),{
    name:[400,422].includes(error?.status)?'AI_InvalidArgumentError':'TypeSafeError',
    statusCode:error?.status,responseHeaders:{'retry-after':error?.headers?.get('retry-after')},
    ...(type==='max_tokens_exceeded'?{responseBody:JSON.stringify({error:{type}})}:{}),
   });
  }
  const invalid=()=>{throw Object.assign(new Error('Invalid TypeSafe response'),{name:'AI_InvalidResponseDataError',statusCode:502});};
  if(result?.model!==MODEL||!result.answers||Object.keys(result.answers).length!==Object.keys(questions).length)invalid();
  const answers={},confidence={};
  for(const [id,q] of Object.entries(questions)){
   const a=result.answers[id],probability=n=>typeof n==='number'&&Number.isFinite(n)&&n>=0&&n<=1;
   if(!a||a.type!==nativeQuestions[id].type)invalid();
   if(q.type==='boolean'||q.type==='noul'){
    if(!probability(a.noul))invalid();
    answers[id]=q.type==='boolean'?{type:'boolean',probability:a.noul}:a;
   }else{
    const keys=q.type==='choice'?Object.keys(q.criteria):q.criteria.map((_,i)=>String(i));
    if(!probability(a.confidence)||!a.probabilities||Object.keys(a.probabilities).length!==keys.length||keys.some(k=>!Object.hasOwn(a.probabilities,k)||!probability(a.probabilities[k])))invalid();
    // Provider probabilities are rounded. Keep the one-percentage-point
    // tolerance inclusive despite binary floating-point representation (.99).
    if(Math.abs(Object.values(a.probabilities).reduce((sum,p)=>sum+p,0)-1)>.01+1e-12)invalid();
    if(q.type==='choice'&&(typeof a.choice!=='string'||!Object.hasOwn(q.criteria,a.choice)))invalid();
    if(q.type==='score'&&(!Number.isFinite(a.score)||a.score<0||a.score>keys.length-1))invalid();
    answers[id]=a;confidence[id]=a.confidence;
   }
  }
  if(!Number.isSafeInteger(result.usage?.input_tokens)||result.usage.input_tokens<0||!Number.isSafeInteger(result.usage.output_tokens)||result.usage.output_tokens<0)invalid();
  return {model:result.model,answers,usage:{inputTokens:result.usage.input_tokens,outputTokens:result.usage.output_tokens},providerMetadata:{typesafe:{confidence,model:result.model}}};
 };
 return createJevEvaluator({...options,evaluate,model:MODEL,costMode:'reserved'});
}
