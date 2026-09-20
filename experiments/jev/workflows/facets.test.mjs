import test from 'node:test';import assert from 'node:assert/strict';import {facetPacket,resolveFacets,FACETS} from './facets.mjs';import {hash} from '../mapping/packet.mjs';
test('one source can support several branches without losing exact occurrences',()=>{
 const text='Asset policy: use the supplied in-service date.\nClosing: no subsequent events.\n';const d={id:'source',text,sha256:'a'.repeat(64),textSha256:hash(text)};
 const {packet,spans}=facetPacket(d,{name:'Unrelated synthetic test'});const answers=Object.fromEntries(Object.keys(FACETS).map(k=>[k,{choice:'NONE'}]));
 answers.assets={choice:spans.find(s=>s.text.startsWith('Asset policy:')).id};answers.closing={choice:spans.find(s=>s.text.startsWith('Closing:')).id};
 const r=resolveFacets(d,spans,answers);assert.deepEqual(Object.keys(r.routes),['assets','closing']);assert.equal(r.routes.closing.literal,'Closing: no subsequent events.');assert.equal(Object.keys(packet.questions).length,Object.keys(FACETS).length);
});

test('candidate slices preserve complete text and partition all exact occurrences',async()=>{
 const {facetSlices}=await import('./facets.mjs');
 const text=Array.from({length:40},(_,i)=>`Evidence ${i}: café entry ${i}.`).join('\n');
 const d={id:'source',text,sha256:'b'.repeat(64),textSha256:hash(text)};
 const full=facetPacket(d,{}),slices=facetSlices(d,{},7);
 assert.deepEqual(slices.flatMap(s=>s.spans.map(x=>x.id)),full.spans.map(x=>x.id));
 assert.ok(slices.every(s=>s.packet.state.document.text===text&&s.spans.length<=7));
 assert.match(slices[0].packet.questions.company.criteria.NONE,/other slices/);
 assert.throws(()=>facetSlices(d,{},254));
});
