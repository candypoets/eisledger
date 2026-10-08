import test from 'node:test';
import assert from 'node:assert/strict';
import {selectInvoiceContext} from './accounting/workflows/invoice_context.mjs';
import {selectStageContext} from './accounting_services.mjs';

test('structured invoice decisions do not scan unrelated tenant evidence or call relevance models',async()=>{
 const ctx={event:{kind:'invoice.extracted',content:{facts:{partner:{value:'Seller'}},lines:[{description:{value:'Services'}}]}},
  services:{interpretInvoiceStructure:()=>{}},registry:{all:()=>{throw Error('Unexpected whole-tenant evidence scan');}}};
 const result=await selectStageContext(ctx,{rpc:()=>{throw Error('Unexpected context RPC');},jev:{ask:()=>{throw Error('Unexpected relevance model');}}},{id:'invoice'});
 assert.deepEqual(result,[]);
});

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

test('Gemini structures replace large PDF text in relevance packets without losing downstream evidence',async()=>{
 const facts={partner:{value:'Contractor',source:{page:1,quote:'Contractor'}}};
 const document={id:'primary',sourceSha256:'primary-hash',text:'x'.repeat(19800),structuredInvoices:[{pages:[1],facts,lines:[{description:{value:'Consulting',source:{page:1,quote:'Consulting'}}}]}]};
 const candidate={id:'amazon',kind:'invoice',sourceSha256:'amazon-hash',text:'y'.repeat(11500),structuredInvoices:[{pages:[1],facts:{reference:{value:'A-1',source:{page:1,quote:'A-1'}}}},{pages:[2],facts:{reference:{value:'A-2',source:{page:2,quote:'A-2'}}}}]};
 let calls=0;
 const result=await selectInvoiceContext({document,company:{name:'Company'},candidates:[candidate],jev:{ask:async packet=>{
  calls++;
  assert.ok(Buffer.byteLength(JSON.stringify(packet))<30000);
  assert.equal(packet.state.invoice.text,undefined);
  assert.deepEqual(packet.state.invoice.structuredInvoices,document.structuredInvoices);
  assert.equal(packet.state.candidates[0].text,undefined);
  assert.deepEqual(packet.state.candidates[0].structuredInvoices.map(d=>d.pages),[[1],[2]]);
  assert.equal(packet.state.candidates[0].sourceSha256,'amazon-hash');
  return {answers:{amazon:{choice:'include'}}};
 }}});
 assert.equal(calls,1);
 assert.deepEqual(result,[{id:'amazon',kind:'invoice',sourceSha256:'amazon-hash',text:candidate.text}]);
 assert.equal(document.text.length,19800);
});

test('large Gemini rows compact without another extraction or oversized relevance request',async()=>{
 const source={page:1,quote:'Consulting',sourceSha256:'a'.repeat(64),textSha256:'b'.repeat(64)};
 const candidate={id:'large',text:'Original source',sourceSha256:'hash',structuredInvoices:[{pages:[1],facts:{reference:{value:'REF',source}},lines:Array.from({length:250},()=>({description:{value:'Consulting',source},quantity:{value:'1',source},unit_price:{value:'10',source},printed_amount:{value:'10',source}}))}]};
 const before=structuredClone(candidate);let calls=0;
 const selected=await selectInvoiceContext({document:{id:'primary',text:'Services invoice'},company:{},candidates:[candidate],jev:{ask:async packet=>{
  calls++;assert.ok(Buffer.byteLength(JSON.stringify(packet))<=30000);
  assert.ok(!JSON.stringify(packet).includes('printed_amount'));
  return {answers:{large:{choice:'include'}}};
 }}});
 assert.equal(calls,1);assert.equal(selected[0].text,'Original source');assert.deepEqual(candidate,before);
});

test('oversized primary, company and candidate segment without losing a late source fact',async()=>{
 const candidate={id:'large',text:'🧾"\\\n'.repeat(3000)+' LINK-SKU',sourceSha256:'hash'};
 const seen=[];
 const result=await selectInvoiceContext({document:{id:'primary',text:'z'.repeat(32000)},company:{name:'Example',activity:'x'.repeat(32000)},candidates:[candidate],jev:{ask:async packet=>{
  assert.ok(Buffer.byteLength(JSON.stringify(packet))<=30000);
  const text=JSON.stringify(packet.state.candidates);seen.push(text);
  return {answers:{large:{choice:text.includes('LINK-SKU')?'include':'exclude'}}};
 }}});
 assert.ok(seen.length>1);assert.ok(seen.some(text=>text.includes('LINK-SKU')));
 assert.equal(result[0].text,candidate.text);
});

test('all excluded fragments cover the entire source including escaped Unicode text',async()=>{
 const {invoiceContextFragments}=await import('./accounting/workflows/invoice_context.mjs');
 const text='🧾"\\\n'.repeat(5000)+' END';
 const fragments=invoiceContextFragments({text});
 const chunks=fragments.flatMap(fragment=>fragment.fields).filter(field=>field.path.join('.')==='text');
 assert.equal(chunks.map(chunk=>chunk.text).join(''),text);
 for(const fragment of fragments)assert.ok(Buffer.byteLength(JSON.stringify(fragment))<=6000);
 for(let i=1;i<chunks.length;i++)assert.equal(chunks[i].offset,chunks[i-1].offset+chunks[i-1].text.length);
 let calls=0;
 const result=await selectInvoiceContext({document:{id:'primary',text:'Invoice'},company:{},candidates:[{id:'large',text}],jev:{ask:async packet=>{
  calls++;assert.ok(Buffer.byteLength(JSON.stringify(packet))<=30000);return {answers:{large:{choice:'exclude'}}};
 }}});
 assert.ok(calls>1);assert.deepEqual(result,[]);
});
