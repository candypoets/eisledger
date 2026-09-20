import test from 'node:test';import assert from 'node:assert/strict';
import {documentForm} from './document_form.mjs';
test('economic topic does not prevent a source from routing as an invoice',async()=>{
 const document={text:'Invoice for capital equipment',sourceSha256:'source',textSha256:'text'};
 const form=await documentForm({document,company:{name:'Example'},jev:{ask:async packet=>{
  assert.deepEqual(packet.state.document,document);return {answers:{form:{choice:'invoice'}}};
 }}});
 assert.equal(form,'invoice');
});
test('unknown form or oversized unsplit evidence never authorizes a branch',async()=>{
 await assert.rejects(documentForm({document:{text:'x'},company:{},jev:{ask:async()=>({answers:{form:{choice:'invented'}}})}}),e=>e.name==='JevDecisionError');
 let calls=0;
 await assert.rejects(documentForm({document:{text:'x'.repeat(31000)},company:{},jev:{ask:async()=>{calls++;}}}),/segmentation/);
 assert.equal(calls,0);
});
