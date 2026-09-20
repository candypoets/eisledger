// Historical Gateway adapter, retained for explicit comparison/rollback.
import {readFileSync,lstatSync} from 'node:fs';
import {createJevEvaluator} from './jev_core.mjs';
export async function jevEvaluator({out,maxCalls=32,priorReserved=.05875522800000001,priorCalls=4,maxTotalCalls=100,maxTotalReserved=.25,retryPolicy}){
 const path='/root/.config/eisledger-lab/jev-gateway.key',stat=lstatSync(path);
 if(!stat.isFile()||stat.isSymbolicLink()||(stat.mode&0o077))throw Error('Private key file required');
 const {experimental_evaluate:evaluate}=await import('ai'),{createGateway}=await import('@ai-sdk/gateway');
 const model=createGateway({apiKey:readFileSync(path,'utf8').trim()}).evaluationModel('typesafe-ai/jev');
 return createJevEvaluator({out,evaluate,model,maxCalls,priorReserved,priorCalls,maxTotalCalls,maxTotalReserved,retryPolicy});
}
