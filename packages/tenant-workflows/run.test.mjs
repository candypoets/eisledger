import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,readdirSync,rmSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {createJobJev,jobLimitsForSources} from './run.mjs';
import {createJevEvaluator} from './jev_core.mjs';

test('document batches receive bounded classification capacity',()=>{
 assert.deepEqual(jobLimitsForSources(0),{maxCalls:300,maxSpend:1,retryPolicy:{maxRetries:3}});
 assert.equal(jobLimitsForSources(36).maxCalls,2160);
 assert.ok(Math.abs(jobLimitsForSources(36).maxSpend-5.4)<1e-9);
 assert.deepEqual(jobLimitsForSources(256),{maxCalls:3000,maxSpend:10,retryPolicy:{maxRetries:3}});
 assert.equal(jobLimitsForSources(36,{maxCalls:20}).maxCalls,20);
});

test('actual job wrapper shares first initialization, budget and files without serializing requests',async t=>{
 const root=mkdtempSync(join(tmpdir(),'job-jev-'));t.after(()=>rmSync(root,{recursive:true,force:true}));
 let initializations=0,active=0,peak=0,release;const gate=new Promise(resolve=>release=resolve);
 const initialize=async options=>{
  initializations++;await new Promise(resolve=>setImmediate(resolve));
  return createJevEvaluator({...options,costMode:'reserved',model:'fixture',evaluate:async()=>{
   active++;peak=Math.max(peak,active);if(active===2)release();await gate;active--;
   return {answers:{ok:{probability:1}},usage:{inputTokens:1}};
  }});
 };
 const first=createJobJev({out:root,limits:{maxCalls:2,maxSpend:1},initialize});
 const packet={state:{},questions:{ok:{type:'boolean',instructions:'Fixture'}}};
 await Promise.all([first.ask(packet,{node:'first'}),first.ask(packet,{node:'second'})]);
 assert.equal(initializations,1);assert.equal(peak,2);assert.equal(first.budget.calls,2);
 assert.deepEqual(readdirSync(root).sort(),['0-request.json','0-response.json','1-request.json','1-response.json']);
 await assert.rejects(first.ask(packet,{node:'over-budget'}),/Budget reached/);
 const next=join(root,'next');mkdirSync(next);
 const second=createJobJev({out:next,limits:{maxCalls:1,maxSpend:1},initialize});
 await second.ask(packet,{node:'another-job'});
 assert.equal(initializations,2);assert.equal(second.budget.calls,1);assert.notEqual(second.budget,first.budget);
});
test('concurrent initialization failure stays shared within its job',async()=>{
 let calls=0;const job=createJobJev({out:'unused',initialize:async()=>{calls++;throw Error('initialization failed');}});
 const results=await Promise.allSettled([job.ask({},{}),job.ask({},{}),job.ask({},{})]);
 assert.equal(calls,1);assert.ok(results.every(r=>r.status==='rejected'&&r.reason.message==='initialization failed'));assert.equal(job.budget,null);
});

test('job wrapper reuses exact context without another budget reservation and retains an audit reference',async t=>{
 const {readFileSync}=await import('node:fs');
 const root=mkdtempSync(join(tmpdir(),'job-context-'));t.after(()=>rmSync(root,{recursive:true,force:true}));
 let calls=0;const job=createJobJev({out:root,limits:{maxCalls:2,maxSpend:1},initialize:async options=>createJevEvaluator({...options,costMode:'reserved',model:'fixture',evaluate:async()=>{calls++;return {answers:{role:{choice:'include'}},usage:{inputTokens:1}};}})});
 const packet={state:{source:'original'},questions:{role:{type:'choice',criteria:{include:'Relevant'}}}};
 await Promise.all([job.ask(packet,{node:'retrieve_invoice_context'}),job.ask(packet,{node:'retrieve_invoice_context'})]);
 assert.equal(calls,1);assert.equal(job.budget.calls,1);assert.equal(job.contextReuse.hits,1);
 const audit=JSON.parse(readFileSync(join(root,'context-reuse.jsonl'),'utf8'));
 const original=JSON.parse(readFileSync(join(root,'0-request.json'),'utf8'));assert.equal(audit.packetSha256,original.sha256);
 await job.ask({...packet,state:{source:'corrected'}},{node:'retrieve_invoice_context'});assert.equal(calls,2);assert.equal(job.budget.calls,2);
});

test('follow-up budgets include retained documents when the email has no attachments',async()=>{
 const {retainedJobSourceCount,jobLimitsForSources}=await import('./run.mjs');
 const count=retainedJobSourceCount({get:()=>({count:36})},0);
 assert.equal(count,36);assert.equal(jobLimitsForSources(count).maxCalls,2160);
 assert.equal(jobLimitsForSources(count,{maxCalls:5}).maxCalls,5);
 assert.equal(retainedJobSourceCount({get:()=>({count:2})},6),6);
});
