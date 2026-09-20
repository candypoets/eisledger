import test from 'node:test';import assert from 'node:assert/strict';
import {EvidenceDependencies} from './evidence_dependencies.mjs';
import {resumePosTender,supportedTender} from './pos_resume.mjs';
const evidence=(id,kind='supporting')=>({id,tenant:'tenant-a',sourceSha256:id,textSha256:id,kind,text:'Original '+id});
test('new evidence wakes pending facts once; reordering and redelivery do not',()=>{
 const q=new EvidenceDependencies({tenant:'tenant-a'}),a=evidence('a'),b=evidence('b');q.watch('sale',[a]);
 assert.equal(q.claim('sale',[a]),false);assert.equal(q.claim('sale',[a,b]),true);assert.equal(q.claim('sale',[a,b]),false);
 q.finish('sale',false);assert.equal(q.claim('sale',[b,a,a]),false);
 const restored=new EvidenceDependencies({tenant:'tenant-a',entries:q.snapshot()});
 assert.equal(restored.claim('sale',[a,b]),false);assert.equal(restored.claim('sale',[a,{...b,textSha256:'new-ocr'}]),true);
 restored.finish('sale',true);assert.equal(restored.claim('sale',[a,b,evidence('c')]),false);
});
test('routing revisions wake dependencies and foreign tenant evidence fails closed',()=>{
 const q=new EvidenceDependencies({tenant:'tenant-a'}),a=evidence('a','unknown');q.watch('sale',[a]);
 assert.equal(q.claim('sale',[{...a,kind:'supporting'}]),true);
 assert.throws(()=>q.signature([{...a,tenant:'tenant-b'}]),/tenant mismatch/);
 assert.throws(()=>new EvidenceDependencies({tenant:'tenant-b',entries:q.snapshot()}),/tenant mismatch/);
});
const receipt=()=>({source:evidence('receipt'),result:{id:72,status:'posted_verified',pos:{tender:{choice:'NONE'},economicOrigin:{choice:'resale'}},remaining:['tender_evidence_unresolved']}});
const evaluator=({tender='card',origin='resale',proof='register'}={})=>({ask:async(p)=>({answers:p.questions.form?Object.fromEntries(Object.entries({form:'sale',tender,economicOrigin:origin,tenderEvidence:proof}).map(([k,choice])=>[k,{choice}])):Object.fromEntries(Object.keys(p.questions).map(k=>[k,{choice:k==='operating'?'register':'NONE'}]))})});
test('late operating evidence resolves tender without sale or payment writes',async()=>{
 const r=receipt(),q=new EvidenceDependencies({tenant:'tenant-a'});q.watch('sale',[]);
 const candidates=[evidence('register')];assert.equal(q.claim('sale',candidates),true);
 const result=await resumePosTender({receipt:r,candidates,company:{},jev:evaluator(),save:()=>{}});
 q.finish('sale',result.resolved);assert.equal(result.resolved,true);assert.equal(r.result.id,72);assert.equal(r.result.status,'posted_verified');assert.equal(supportedTender(r.result),true);assert.equal(r.result.pos.tender.choice,'card');assert.equal(q.claim('sale',candidates),false);
});
test('missing tender evidence remains pending and conflicting sale facts go to review',async()=>{
 const r=receipt();let result=await resumePosTender({receipt:r,candidates:[evidence('register')],company:{},jev:evaluator({proof:'NONE'}),save:()=>{}});
 assert.equal(result.resolved,false);assert.equal(supportedTender(r.result),false);
 result=await resumePosTender({receipt:r,candidates:[evidence('register')],company:{},jev:evaluator({origin:'production'}),save:()=>{}});
 assert.equal(result.review,true);assert.equal(r.result.pos.tender.choice,'NONE');assert.equal(r.result.id,72);
});
