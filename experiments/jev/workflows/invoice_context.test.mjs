import test from 'node:test';import assert from 'node:assert/strict';
import {selectInvoiceContext} from './invoice_context.mjs';
test('bounded retrieval considers every supplied source and preserves selected text',async()=>{
 const candidates=Array.from({length:53},(_,i)=>({id:'d'+i,text:'source '+i,kind:'support'})),seen=[];
 const result=await selectInvoiceContext({document:{id:'invoice'},company:{},candidates,jev:{ask:async packet=>{
  const batch=packet.state.candidates;assert.ok(batch.length<=24);seen.push(...batch.map(d=>d.id));
  return {answers:Object.fromEntries(batch.map(d=>[d.id,{choice:d.id==='d52'?'include':'exclude'}]))};
 }}});
 assert.deepEqual(seen,candidates.map(d=>d.id));assert.deepEqual(result,[{id:'d52',text:'source 52',kind:'support'}]);
});
