import test from 'node:test';import assert from 'node:assert/strict';
import {mkdtempSync,readFileSync,rmSync} from 'node:fs';import {tmpdir} from 'node:os';import {join} from 'node:path';
import {createJevEvaluator,retryDelay} from './jev_core.mjs';
const packet={state:{synthetic:true},questions:{decision:{type:'choice',criteria:{yes:'Yes',no:'No'}}}};
const success={answers:{decision:{choice:'yes'}},providerMetadata:{gateway:{cost:'0.000001',routing:{totalProviderAttemptCount:1}}}};
const policy={maxRetries:3,baseDelayMs:1000,maxDelayMs:30000};
test('transient retries retain identical inputs, separate reservations, backoff and no SDK retries',async()=>{
 const out=mkdtempSync(join(tmpdir(),'jev-retry-')),waits=[],calls=[];let count=0;
 try{
  const jev=createJevEvaluator({out,maxCalls:5,maxTotalCalls:5,maxTotalReserved:1,retryPolicy:policy,sleep:async ms=>waits.push(ms),evaluate:async request=>{calls.push(request);if(count++<2)throw Object.assign(new Error('private raw diagnostic'),{statusCode:529});return success;}});
  await jev.ask(packet,{node:'unit'});
  assert.equal(jev.budget.calls,3);assert.equal(jev.budget.retries,2);assert.equal(jev.budget.stopped,false);assert.deepEqual(waits,[1000,2000]);assert.ok(calls.every(c=>c.maxRetries===0));
  const records=[0,1,2].map(i=>JSON.parse(readFileSync(join(out,`${i}-request.json`))));
  assert.equal(new Set(records.map(r=>r.sha256)).size,1);assert.equal(jev.budget.newReserved,records.reduce((n,r)=>n+r.estimate,0));
  assert.ok(!readFileSync(join(out,'0-error.json'),'utf8').includes('private raw diagnostic'));
 }finally{rmSync(out,{recursive:true,force:true});}
});
test('budget includes failed dispatch and prevents a retry exceeding request cap',async()=>{
 const out=mkdtempSync(join(tmpdir(),'jev-budget-'));let calls=0;
 try{const jev=createJevEvaluator({out,maxCalls:1,maxTotalCalls:1,maxTotalReserved:1,retryPolicy:policy,sleep:async()=>{},evaluate:async()=>{calls++;throw {statusCode:500};}});
  await assert.rejects(jev.ask(packet,{node:'unit'}),/Budget/);assert.equal(calls,1);assert.equal(jev.budget.stopped,true);
 }finally{rmSync(out,{recursive:true,force:true});}
});
test('permanent errors are not retried; retry-after and maximum retries respected',()=>{
 assert.equal(retryDelay({statusCode:403,isRetryable:true},0,policy),null);
 assert.equal(retryDelay({statusCode:400},0,policy),null);
 assert.equal(retryDelay({statusCode:429,responseHeaders:{'retry-after':'7'}},0,policy),7000);
 assert.equal(retryDelay({statusCode:529},3,policy),null);
 assert.equal(retryDelay({name:'TimeoutError'},1,policy),2000);
});
test('exhausted decision preserves reservations but does not prevent unrelated decisions',async()=>{
 const out=mkdtempSync(join(tmpdir(),'jev-exhausted-'));let fail=true;
 try{
  const jev=createJevEvaluator({out,maxCalls:10,maxTotalCalls:10,maxTotalReserved:1,retryPolicy:{maxRetries:1},sleep:async()=>{},evaluate:async()=>{if(fail)throw new TypeError('SDK validation failure');return success;}});
  await assert.rejects(jev.ask(packet,{node:'first'}),e=>e.name==='JevDecisionError');
  assert.equal(jev.budget.stopped,false);assert.equal(jev.budget.calls,2);
  const reserved=jev.budget.reserved;fail=false;await jev.ask(packet,{node:'unaffected'});
  assert.ok(Math.abs(jev.budget.reserved-(reserved+0.000001))<1e-12);
 }finally{rmSync(out,{recursive:true,force:true});}
});
test('null provider cost cannot be settled as a free request',async()=>{
 const out=mkdtempSync(join(tmpdir(),'jev-null-cost-'));
 try{
  const jev=createJevEvaluator({out,maxTotalReserved:1,retryPolicy:{maxRetries:2},evaluate:async()=>({...success,providerMetadata:{gateway:{cost:null}}})});
  await assert.rejects(jev.ask(packet,{node:'unit'}),/Jev stopped/);
  assert.equal(jev.budget.stopped,true);assert.equal(jev.budget.calls,1);assert.equal(jev.budget.retries,0);
  assert.ok(jev.budget.reserved>0);
 }finally{rmSync(out,{recursive:true,force:true});}
});
test('undefined state is rejected locally before reservation or provider dispatch',async()=>{
 const out=mkdtempSync(join(tmpdir(),'jev-invalid-packet-'));let calls=0;
 try{
  const jev=createJevEvaluator({out,evaluate:async()=>{calls++;return success;}});
  await assert.rejects(jev.ask({...packet,state:{parent:undefined}},{node:'unit'}),/JSON-compatible/);
  assert.equal(calls,0);assert.equal(jev.budget.calls,0);assert.equal(jev.budget.reserved,0);
  assert.equal(retryDelay({name:'AI_InvalidArgumentError'},0,policy),null);
 }finally{rmSync(out,{recursive:true,force:true});}
});
