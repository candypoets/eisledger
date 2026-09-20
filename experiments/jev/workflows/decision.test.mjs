import test from 'node:test';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';
import {decisionPacket,resolveDecision} from './decision.mjs';
const text='Référence: INV-001';
const doc={id:'d',sourceSha256:'a'.repeat(64),text,textSha256:createHash('sha256').update(text).digest('hex')};
const make=()=>decisionPacket({task:'Select the invoice reference',documents:[doc],context:{},options:[{key:'s1',kind:'source',meaning:'Reference span',documentId:'d',start:13,end:20}]});
test('selection copies original UTF-8 byte span and source hashes without model rewriting',()=>{
 const r=resolveDecision(make(),{answers:{selection:{choice:'s1'}}});assert.equal(r.value.literal,'INV-001');assert.equal(r.value.sourceSha256,doc.sourceSha256);assert.equal(r.status,'selected_requires_validation');
});
test('none remains unresolved and fabricated IDs cannot be selected',()=>{
 assert.equal(resolveDecision(make(),{answers:{selection:{choice:'NONE'}}}).status,'unresolved');
 assert.throws(()=>resolveDecision(make(),{answers:{selection:{choice:'account/999'}}}),/Invalid model selection/);
});
test('corrupt extraction and oversized context stop before dispatch',()=>{
 assert.throws(()=>decisionPacket({task:'x',documents:[{...doc,text:'altered'}],context:{},options:make().state.options}),/source identity/);
 assert.throws(()=>decisionPacket({task:'x',documents:[doc],context:{},options:make().state.options,maxBytes:10}),/focused branch/);
});
