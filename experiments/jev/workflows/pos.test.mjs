import test from 'node:test';import assert from 'node:assert/strict';
import {posFlow} from './pos.mjs';import {invoiceFlow} from './invoice.mjs';
const document={id:'receipt',text:'Receipt original',sourceSha256:'source',textSha256:'text'};
test('settlement and summary evidence cannot create a second sale',async()=>{
 for(const form of ['settlement','summary','refund','NONE','AMBIGUOUS']){
  const calls=[];const result=await posFlow({documents:[document],contextDocuments:[],companyId:7,
   rpc:async(model,method)=>{calls.push(method);assert.equal(method,'read');return [{name:'Company'}];},
   jev:{ask:async p=>{if(p.questions.branch)return {answers:{branch:{choice:'sale'},evidence:{choice:'receipt'}}};assert.deepEqual(p.state.document,document);return {answers:{form:{choice:form},economicOrigin:{choice:'NONE'},tender:{choice:'NONE'},tenderEvidence:{choice:'NONE'}}};}},save:()=>{}});
  assert.equal(result.status,'unresolved');assert.deepEqual(calls,['read']);
 }
});
test('invented tender evidence IDs are rejected before writes',async()=>{
 await assert.rejects(posFlow({documents:[document],companyId:7,rpc:async()=>[{}],save:()=>{},jev:{ask:async p=>p.questions.branch?{answers:{branch:{choice:'sale'},evidence:{choice:'receipt'}}}:({answers:{form:{choice:'sale'},economicOrigin:{choice:'resale'},tender:{choice:'card'},tenderEvidence:{choice:'invented'}}})}}),e=>e.name==='JevDecisionError');
});
test('POS cannot bypass branch through ordinary invoice entrypoint',async()=>{
 const result=await invoiceFlow({documents:[document],companyId:7,rpc:async()=>[{}],jev:{ask:async(p,{node})=>({answers:node==='document_classification'?{receipt:{choice:'pos_receipt'}}:{role:{choice:'seller'}}})}});
 assert.deepEqual(result.unresolved,['receipt_scope_requires_pos_branch']);
});
test('native receipt capability is checked before creating any Odoo record',async()=>{
 const calls=[];
 const result=await invoiceFlow({documents:[document],receiptMode:true,companyId:7,rpc:async(m,method)=>{calls.push(method);return method==='read'?[{}]:{move_type:{selection:[['out_invoice','Invoice']]}};},jev:{ask:async(p,{node})=>({answers:node==='document_classification'?{receipt:{choice:'pos_receipt'}}:{role:{choice:'seller'}}})}});
 assert.deepEqual(result.unresolved,['native_sale_receipt_unavailable']);assert.deepEqual(calls,['read','fields_get']);
});
test('unestablished production versus resale cannot silently choose a revenue account',async()=>{
 const calls=[];
 const result=await posFlow({documents:[document],companyId:7,rpc:async(m,method)=>{calls.push(method);return [{}];},save:()=>{},jev:{ask:async p=>p.questions.branch?{answers:{branch:{choice:'sale'},evidence:{choice:'receipt'}}}:({answers:{form:{choice:'sale'},economicOrigin:{choice:'NONE'},tender:{choice:'cash'},tenderEvidence:{choice:'receipt'}}})}});
 assert.deepEqual(result.unresolved,['pos_economic_origin']);assert.deepEqual(calls,['read']);
});
