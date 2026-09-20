import test from 'node:test';import assert from 'node:assert/strict';import {extractSpans} from './extraction.mjs';import {hash} from '../mapping/packet.mjs';
test('mixed-case references and labelled party values preserve exact spans',()=>{
 const text='Supplier: Example MixedCase Ltd; tax reference AB0123\nInvoice ref inv-8aZ-2024';const d={id:'arbitrary',text,textSha256:hash(text)};
 const s=extractSpans(d);for(const value of ['Example MixedCase Ltd','inv-8aZ-2024']){const c=s.find(c=>c.text===value);assert.ok(c);assert.equal(Buffer.from(text).subarray(c.startByte,c.endByte).toString(),value);}
 assert.deepEqual(extractSpans(d),s);
});
test('unpadded date occurrence remains exact source evidence',()=>{
 const d={id:'date-doc',text:'Issued 2024-2-29. Due 2024-03-15.',textSha256:'date-test'};
 const spans=extractSpans(d);const value=spans.find(s=>s.text==='2024-2-29'&&s.types.includes('date'));
 assert.ok(value);assert.equal(Buffer.from(d.text).subarray(value.startByte,value.endByte).toString(),value.text);
});
test('currency literals are not EUR-only and party phrases cannot stop inside a word',()=>{
 const text='Supplier: Example Gestaltung GmbH (DE)\nCurrency: USD\nOther account: GBP';
 const spans=extractSpans({id:'d',text,textSha256:hash(text)});
 for(const code of ['USD','GBP'])assert.ok(spans.some(s=>s.text===code&&s.types.includes('identifier')));
 assert.ok(spans.some(s=>s.text==='Example Gestaltung GmbH (DE)'&&s.types.includes('phrase')));
 assert.ok(!spans.some(s=>s.text==='Example Gestaltung Gmb'&&s.types.includes('phrase')));
});
test('opaque labelled identifiers can contain only letters, spaces or punctuation',()=>{
 const text='Reference: Summer Order/Q\nNumber: ALPHABETIC Date: 2025-03-02';
 const spans=extractSpans({id:'d',text,textSha256:hash(text)});
 for(const literal of ['Summer Order/Q','ALPHABETIC'])assert.ok(spans.some(s=>s.text===literal&&s.types.includes('identifier')));
});
