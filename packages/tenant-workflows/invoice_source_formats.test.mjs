import test from 'node:test';
import assert from 'node:assert/strict';
import {extractSpans} from './accounting/workflows/extraction.mjs';
import {dateInput,currencyLookup} from './accounting/workflows/values.mjs';

test('source spans retain the dates and invoice number printed by the replay invoices',()=>{
 const text='Invoice #20\nIssued on: November 28, 2023\nPayment due by December 28, 2023\n'+
  'Invoice Date 25 Apr 2023\nDue Date 30 Apr 2023\nTotal €389,76';
 const spans=extractSpans({id:'invoice',text,sourceSha256:'source',textSha256:'text'});
 const ofType=type=>spans.filter(span=>span.types.includes(type)).map(span=>span.text);
 assert.ok(ofType('identifier').includes('20'));
 assert.deepEqual(ofType('date').sort(),['November 28, 2023','December 28, 2023','25 Apr 2023','30 Apr 2023'].sort());
 assert.ok(ofType('currency_symbol').includes('€'));
 assert.equal(dateInput('November 28, 2023'),'2023-11-28');
 assert.equal(dateInput('25 Apr 2023'),'2023-04-25');
 assert.equal(dateInput('30 Feb 2023'),null);
});


test('slash date conversion preserves ambiguity without rejecting unambiguous dates',()=>{
 assert.equal(dateInput('03/03/2026'),'2026-03-03');
 assert.equal(dateInput('25/04/2026'),'2026-04-25');
 assert.equal(dateInput('04/25/2026'),'2026-04-25');
 assert.equal(dateInput('02/04/2026'),null);
 assert.equal(dateInput('31/02/2026'),null);
});

test('explicit printed currency designators map to native codes without guessing bare dollars',()=>{
 assert.deepEqual(currencyLookup('$US'),{field:'name',value:'USD'});
 assert.deepEqual(currencyLookup('US$'),{field:'name',value:'USD'});
 assert.deepEqual(currencyLookup('CA$'),{field:'name',value:'CAD'});
 assert.deepEqual(currencyLookup('$'),{field:'symbol',value:'$'});
 assert.deepEqual(currencyLookup('€'),{field:'symbol',value:'€'});
});
