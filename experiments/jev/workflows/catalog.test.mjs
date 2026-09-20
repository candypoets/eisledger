import test from 'node:test';
import assert from 'node:assert/strict';
import {workflows,validateWorkflow,bindWorkflow} from './catalog.mjs';
import {schedule} from '../branching/scheduler.mjs';

test('every family has an acyclic single-producer dependency graph and explicit write effects',()=>{
 for(const flow of workflows)assert.ok(validateWorkflow(flow).externalFacts.length);
});
test('unimplemented write adapters cannot silently become executable',()=>{
 assert.throws(()=>bindWorkflow(workflows.find(f=>f.id==='invoice'),{}),/Missing adapter/);
});
test('missing invoice treatment blocks its creation while unrelated evidence continues',async()=>{
 const flow=workflows.find(f=>f.id==='invoice');let writes=0;
 const adapters=Object.fromEntries(flow.nodes.map(n=>[n.id,{run:async()=>{if(n.kind==='write')writes++;if(n.id==='line_treatment')throw Error('missing VAT basis');return Object.fromEntries(n.produces.map(f=>[f,{verified:true}]));},verify:async()=>true}]));
 const result=await schedule([...bindWorkflow(flow,adapters),{id:'unrelated',kind:'read',requires:[],produces:['unaffected.complete'],run:async()=>({'unaffected.complete':true})}],{initial:{document:{},'tenant.identity':{}}});
 assert.equal(writes,0);assert.equal(result.facts['unaffected.complete'],true);
 assert.equal(result.status.draft_invoice,'pending');assert.equal(result.status.line_treatment,'needs_sol');
});
test('draft-only mandate cannot reach posting without its explicit supported fact',async()=>{
 const flow=workflows.find(f=>f.id==='invoice');const writes=[];
 const adapters=Object.fromEntries(flow.nodes.map(n=>[n.id,{run:async()=>{if(n.kind==='write')writes.push(n.id);return Object.fromEntries(n.produces.map(f=>[f,true]));},verify:async()=>true}]));
 const result=await schedule(bindWorkflow(flow,adapters),{initial:{document:{},'tenant.identity':{}}});
 assert.deepEqual(writes,['draft_invoice']);assert.equal(result.status.post_invoice,'pending');
});
