import test from 'node:test';
import assert from 'node:assert/strict';
import {assessInvoicePageBoundaries} from './invoice_page_boundaries.mjs';
import {interpretStructuredInvoicePages} from './invoice_structure_events.mjs';

const extraction={pageCount:4,ocr:[
 {text:'FIHCO invoice A, page 1 of 2'},
 {text:'FIHCO invoice A, page 2 of 2, total'},
 {text:'Amazon EU invoice B, page 1 of 2'},
 {text:'Amazon EU invoice B, page 2 of 2, total'},
]};
function answer(choice,confidence=.99,probability=.99){return {choice,confidence,probabilities:{[choice]:probability}};}
function fakeJev(override={}){return {ask:async packet=>({answers:Object.fromEntries(Object.keys(packet.questions).map(id=>[id,override[id]??answer(id.startsWith('page_')?'one_or_none':id==='boundary_2_3'?'new':'same')]))})};}

test('Jev groups distinct invoices without losing continuation pages',async()=>{
 const result=await assessInvoicePageBoundaries(extraction,fakeJev());
 assert.deepEqual(result.groups,[[1,2],[3,4]]);
});

test('uncertain or same-page multiplicity keeps the full visual assessment',async()=>{
 for(const override of [{boundary_2_3:answer('new',.5,.55)},{page_2:answer('multiple')}]){
  const calls=[];
  const jev=fakeJev(override);
  const ctx={services:{interpretInvoiceStructure:async input=>{calls.push(input);return [{pages:[1,2,3,4]}];}},ask:jev.ask,enqueue(){}};
  const result=await interpretStructuredInvoicePages(ctx,{id:'source',sourceSha256:'hash',text:'whole file',extraction},{},{});
  assert.deepEqual(result,[{pages:[1,2,3,4]}]);
  assert.equal(calls.length,1);
  assert.equal(calls[0].pageGroup,undefined);
 }
});

test('Gemini groups and extracts the complete file before any Jev accounting decision',async()=>{
 const order=[];
 const ctx={services:{interpretInvoiceStructure:async input=>{order.push(`gemini:${input.pageGroup??'all'}`);return [{pages:[1,2],complete:true},{pages:[3,4],complete:true}];}},ask:async()=>{order.push('jev');throw Error('Jev must not group pages');},enqueue(){}};
 const result=await interpretStructuredInvoicePages(ctx,{id:'source',sourceSha256:'hash',text:'whole file',extraction},{},{});
 assert.equal(result.length,2);
 assert.deepEqual(order,['gemini:all']);
});
