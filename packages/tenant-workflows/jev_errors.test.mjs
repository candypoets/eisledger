import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync,readFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {jevEvaluator} from './jev.mjs';
for(const type of ['max_tokens_exceeded','private-provider-text'])test(`provider error retains only recognized diagnostic code: ${type}`,async t=>{
 const out=mkdtempSync(join(tmpdir(),'jev-errors-'));t.after(()=>rmSync(out,{recursive:true,force:true}));let calls=0;
 const evaluator=await jevEvaluator({out,apiKey:'offline-secret',keyFile:null,fetch:async()=>{calls++;return new Response(JSON.stringify({detail:{error_type:type,message:'private-document-content offline-secret'}}),{status:400,headers:{'content-type':'application/json'}});}});
 await assert.rejects(evaluator.ask({state:{},questions:{kind:{type:'choice',instructions:'Classify',criteria:{yes:'Yes',no:'No'}}}},{node:'diagnostic'}),{name:'JevDecisionError'});
 const raw=readFileSync(join(out,'0-error.json'),'utf8'),error=JSON.parse(raw);
 assert.equal(error.errorType,type==='max_tokens_exceeded'?type:null);
 assert.equal(error.retryScheduled,false);assert.equal(calls,1);
 assert.ok(!raw.includes('offline-secret'));assert.ok(!raw.includes('private-document-content'));assert.ok(!raw.includes('private-provider-text'));
});
