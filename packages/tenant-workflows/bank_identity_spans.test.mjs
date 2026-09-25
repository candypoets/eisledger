import test from 'node:test';
import assert from 'node:assert/strict';
import {extractSpans} from './accounting/workflows/extraction.mjs';
test('printed spaced IBAN remains one identifier, without selectable fragments or adjacent BIC',()=>{
 const text='Account Holder           IBAN                         Swift/BIC\nExample SA               BE40 9673 4725 0363           TRWIBEB1XXX\n';
 const spans=extractSpans({id:'bank',text,textSha256:'source'});
 assert.ok(spans.some(s=>s.text==='BE40 9673 4725 0363'&&s.types.includes('identifier')));
 assert.ok(!spans.some(s=>s.text==='BE40'||s.text==='9673'));
 assert.ok(spans.some(s=>s.text==='TRWIBEB1XXX'));
});
