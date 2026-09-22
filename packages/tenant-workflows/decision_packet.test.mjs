import test from 'node:test';
import assert from 'node:assert/strict';
import {compactEvidence,askDecision} from './accounting/workflows/decision_packet.mjs';
import {makeAsk} from './accounting/workflows/invoice.mjs';
const decode=v=>Array.isArray(v)?v.map(decode):v&&typeof v==='object'?v.$columns&&v.$rows?v.$rows.map(row=>Object.fromEntries(v.$columns.map((key,i)=>[key,decode(row[i])]))):Object.fromEntries(Object.entries(v).map(([k,x])=>[k,decode(x)])):v;
test('invoice fact selection preserves primary evidence without unrelated supporting text',async()=>{
 const spans=Array.from({length:500},(_,i)=>({id:`s_${i}`,startByte:i*10,endByte:i*10+9,text:`EUR ${i}`,context:'Original source context',types:['number']}));
 const sources=[{id:'invoice',text:'Original invoice text'}],contextDocuments=[{id:'contract',text:'Contract evidence '.repeat(3000)}];
 let calls=0;
 const ask=makeAsk({company:{name:'Test'},sources,contextDocuments,jev:{ask:async packet=>{
  calls++;const state=decode(packet.state.evidence);assert.deepEqual(state.context.spans,spans);assert.deepEqual(state.documents,sources);assert.deepEqual(state.supportingEvidence,[]);
  return {answers:{total:{choice:'s_499'}}};
 }}});
 assert.equal((await ask('invoice_source_inputs',{spans},{total:{type:'choice',criteria:Object.fromEntries(spans.map(s=>[s.id,s.text]))}})).total.choice,'s_499');
 assert.equal(calls,1);
});
test('lossless tables retain Unicode, nested records, null and heterogeneous arrays',()=>{
 const value=[{name:'é',rows:[{a:1,b:null},{a:2,b:false}]},{name:'à',rows:[1,{other:true}]}];
 assert.deepEqual(decode(compactEvidence(value)),value);
});
test('oversized single decision reports segmentation without calling provider',async()=>{
 await assert.rejects(askDecision({ask:()=>assert.fail('provider called')},{state:{text:'x'.repeat(300000)},questions:{one:{criteria:{yes:'yes'}}}},{node:'bank_source_columns'}),e=>e.code==='decision_evidence_requires_segmentation'&&e.message.includes('bank_source_columns'));
});
test('missing answers are rejected rather than treated as negative evidence',async()=>{
 await assert.rejects(askDecision({ask:async()=>({answers:{}})},{state:{},questions:{one:{criteria:{yes:'yes'}}}},{node:'x'}),/Invalid model choice/);
});

test('interpretation stages retain supporting evidence',async()=>{
 const sources=[{id:'invoice',text:'Invoice'}],contextDocuments=[{id:'agreement',text:'Agreement'}];
 const ask=makeAsk({company:{name:'Test'},sources,contextDocuments,jev:{ask:async packet=>{
  assert.deepEqual(packet.state.supportingEvidence,contextDocuments);
  return {answers:{coverage:{choice:'covered'}}};
 }}});
 await ask('invoice_line_scope',{}, {coverage:{type:'choice',criteria:{covered:'covered'}}});
});
