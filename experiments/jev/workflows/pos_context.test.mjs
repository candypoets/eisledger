import test from 'node:test';import assert from 'node:assert/strict';import {selectPosContext} from './pos_context.mjs';
const doc=id=>({id,text:'Source '+id,sourceSha256:id,textSha256:id});
test('focused POS retrieval retains original sources and excludes unsupported candidates',async()=>{
 const a=doc('a'),b=doc('b');const result=await selectPosContext({document:doc('receipt'),company:{},candidates:[a,b],jev:{ask:async p=>({answers:Object.fromEntries(Object.keys(p.questions).map(k=>[k,{choice:k==='company'?'a':'NONE'}]))})}});assert.deepEqual(result,[a]);
});
test('conflicting context abstains instead of discarding contradictions',async()=>{
 await assert.rejects(selectPosContext({document:doc('receipt'),company:{},candidates:[doc('a')],jev:{ask:async p=>({answers:Object.fromEntries(Object.keys(p.questions).map(k=>[k,{choice:'AMBIGUOUS'}]))})}}),/conflict/);
});
test('optional advice ambiguity is retained as a warning without blocking supported sale evidence',async()=>{
 const warnings=[];const a=doc('a');const result=await selectPosContext({document:doc('receipt'),company:{},candidates:[a],onWarning:w=>warnings.push(w),jev:{ask:async p=>({answers:Object.fromEntries(Object.keys(p.questions).map(k=>[k,{choice:k==='advice'?'AMBIGUOUS':k==='company'?'a':'NONE'}]))})}});
 assert.deepEqual(result,[a]);assert.equal(warnings[0].reason,'optional_settlement_evidence_ambiguous');
});
