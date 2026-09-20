import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {Registry,defineWorkflow,runWorkflow,BusyError,resolveBankIdentities} from '../index.mjs';
function fixture(t){const dir=mkdtempSync(join(tmpdir(),'job-bank-'));const opts={path:join(dir,'r.sqlite'),tenantId:'t',ledgerId:'l',companyId:1};const r=new Registry(opts);t.after(()=>{r.close();rmSync(dir,{recursive:true,force:true});});return {r,opts};}
test('32 independent cases overlap in one job; other jobs and duplicate cases excluded',async t=>{
 const {r,opts}=fixture(t);let active=0,peak=0,release;const gate=new Promise(resolve=>release=resolve);
 const w=defineWorkflow({name:'parallel',version:'1',nodes:[{id:'work',branch:'work',run:async()=>{peak=Math.max(peak,++active);await gate;active--;return {ok:true};}}]});
 for(let i=0;i<40;i++)r.createCase({caseId:String(i),workflow:w.name,version:w.version});
 await r.withJob(async()=>{
  const tasks=Array.from({length:40},(_,i)=>runWorkflow(r,w,{caseId:String(i),actor:'test',expectedRevision:r.case(String(i)).revision}));
  await new Promise(resolve=>setImmediate(resolve));assert.equal(peak,32);
  await assert.rejects(runWorkflow(r,w,{caseId:'0',actor:'test',expectedRevision:r.case('0').revision}),BusyError);
  const other=new Registry(opts);try{await assert.rejects(other.withJob(async()=>{}),BusyError);}finally{other.close();}
  release();await Promise.all(tasks);
 });
 assert.equal(r.query({status:'completed'}).length,40);
 for(let i=0;i<40;i++)assert.equal(r.inspect(String(i)).executions.length,1);
});
test('job retains ownership until admitted work drains after coordinator failure',async t=>{
 const {r}=fixture(t);let release;const gate=new Promise(resolve=>release=resolve);let task;
 const w=defineWorkflow({name:'drain',version:'1',nodes:[{id:'x',branch:'x',run:()=>gate}]});r.createCase({caseId:'x',workflow:w.name,version:w.version});
 const job=r.withJob(async()=>{task=runWorkflow(r,w,{caseId:'x',actor:'test',expectedRevision:r.case('x').revision});throw Error('coordinator');});
 const rejection=assert.rejects(job,/coordinator/);await new Promise(resolve=>setImmediate(resolve));assert.equal(r.held,true);release({done:true});await task;await rejection;assert.equal(r.held,false);
});
const row=(ref,amount='10.00')=>({date:'2026-01-01',reference:ref,amount,currency:'EUR'});
test('bank identity survives reordering, OCR versions and reopen; changed values block',t=>{
 const {r,opts}=fixture(t);const input={accountId:'journal1',documentId:'statement1',sourceHash:'source',textHash:'text1',rows:[row('A'),row('B')]};
 const first=resolveBankIdentities(r,input);const other=new Registry(opts);
 try{
 const reordered=resolveBankIdentities(other,{...input,textHash:'text2',rows:[row('B'),row('A')]});assert.equal(first[0].operationKey,reordered[1].operationKey);assert.equal(first[1].transactionId,reordered[0].transactionId);
 const changed=resolveBankIdentities(other,{...input,textHash:'text3',rows:[row('A','11.00'),row('B')]});assert.equal(changed[0].status,'needs_review');assert.equal(changed[1].transactionId,first[1].transactionId);
 }finally{other.close();}
});
test('duplicate occurrences and cross-document lookalikes never silently collapse',t=>{
 const {r}=fixture(t);const base={accountId:'a',documentId:'d',sourceHash:'s',textHash:'t'};
 assert.ok(resolveBankIdentities(r,{...base,rows:[row('A'),row('A')]}).every(x=>x.status==='needs_review'));
 const first=resolveBankIdentities(r,{...base,documentId:'e',rows:[row('B')]});
 assert.equal(resolveBankIdentities(r,{...base,documentId:'f',rows:[row('B')]})[0].status,'needs_review');
 const native={...row('C'),bankTransactionId:'bank-42'};
 const known=resolveBankIdentities(r,{...base,documentId:'g',rows:[native]})[0];
 assert.equal(resolveBankIdentities(r,{...base,documentId:'h',rows:[native]})[0].transactionId,known.transactionId);
 assert.equal(resolveBankIdentities(r,{...base,documentId:'i',rows:[{...native,amount:'99.00'}]})[0].status,'needs_review');
 assert.equal(first[0].status,'resolved');
});
test('active consumers exclude producer replay and case nesting fails instead of deadlocking',async t=>{
 const {r}=fixture(t);let release;const gate=new Promise(resolve=>release=resolve);
 const producer=defineWorkflow({name:'producer',version:'1',nodes:[{id:'p',branch:'p',run:()=>({fact:1})}]});
 r.createCase({caseId:'p',workflow:producer.name,version:producer.version});
 await runWorkflow(r,producer,{caseId:'p',actor:'test',expectedRevision:r.case('p').revision});
 const consumer=defineWorkflow({name:'consumer',version:'1',nodes:[{id:'c',branch:'c',run:async ctx=>{ctx.consume('p','p');await gate;return {done:true};}}]});
 r.createCase({caseId:'c',workflow:consumer.name,version:consumer.version});
 await r.withJob(async()=>{
 const task=runWorkflow(r,consumer,{caseId:'c',actor:'test',expectedRevision:r.case('c').revision});
 await new Promise(resolve=>setImmediate(resolve));
 try{await assert.rejects(runWorkflow(r,producer,{caseId:'p',actor:'test',expectedRevision:r.case('p').revision}),BusyError);}finally{release();}
 await task;
 });
 const nested=defineWorkflow({name:'nested',version:'1',nodes:[{id:'n',branch:'n',run:()=>runWorkflow(r,producer,{caseId:'p',actor:'test',expectedRevision:r.case('p').revision})}]});
 r.createCase({caseId:'n',workflow:nested.name,version:nested.version});
 await r.withJob(async()=>{const result=await runWorkflow(r,nested,{caseId:'n',actor:'test',expectedRevision:r.case('n').revision});assert.equal(result.nodes[0].status,'failed');},{concurrency:1});
});
