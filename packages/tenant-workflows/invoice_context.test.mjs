import test from 'node:test';
import assert from 'node:assert/strict';
import {selectInvoiceContext} from './accounting/workflows/invoice_context.mjs';

test('production invoice context preserves provenance and kind without promoting supporting evidence to primary',async()=>{
 const candidates=Array.from({length:53},(_,i)=>({id:'d'+i,text:'source '+i,kind:'supporting_document',sourceSha256:'hash-'+i,primary:true}));
 const seen=[];
 const result=await selectInvoiceContext({document:{id:'invoice',text:'Original invoice'},company:{},candidates,jev:{ask:async packet=>{
  assert.equal(packet.state.invoice.id,'invoice');
  assert.match(packet.state.task,/Payment candidates are handled separately/);
  for(const d of packet.state.candidates){assert.equal(d.primary,undefined);assert.equal(d.kind,'supporting_document');assert.equal(d.role,'supporting candidate');}
  assert.ok(packet.state.candidates.length<=24);
  seen.push(...packet.state.candidates.map(d=>d.id));
  return {answers:Object.fromEntries(packet.state.candidates.map(d=>[d.id,{choice:d.id==='d52'?'include':'exclude'}]))};
 }}});
 assert.deepEqual(seen,candidates.map(d=>d.id));
 assert.deepEqual(result,[{id:'d52',text:'source 52',kind:'supporting_document',sourceSha256:'hash-52'}]);
 assert.equal(candidates[52].primary,true,'input envelopes are not edited');
});

test('item-use evidence reaches treatment with exact source provenance and unchanged primary',async()=>{
 const document={id:'purchase',text:'Four units bicycle accessory SKU ACCESS-1',sourceSha256:'invoice-hash'};
 const register={id:'register',kind:'supporting_document',text:'Opening stock nil. Deliveries: four units SKU ACCESS-1 on each dated stock invoice. POS receipts sell SKU ACCESS-1.',sourceSha256:'register-hash'};
 const unrelated={id:'other',kind:'invoice',text:'Office services in the same year',sourceSha256:'other-hash'};
 const original=structuredClone({document,register,unrelated});
 const selected=await selectInvoiceContext({document,company:{},candidates:[register,unrelated],jev:{ask:async packet=>{
  assert.match(packet.state.task,/inventory\/stock register/);
  assert.match(packet.state.task,/specific item\/SKU link/);
  assert.match(packet.state.task,/sharing a tenant, date range or counterparty alone does not/);
  assert.deepEqual(packet.state.invoice,document);
  return {answers:{register:{choice:'include'},other:{choice:'exclude'}}};
 }}});
 assert.deepEqual(selected,[register]);assert.deepEqual({document,register,unrelated},original);
});
