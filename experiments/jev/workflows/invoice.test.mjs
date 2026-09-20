import test from 'node:test';import assert from 'node:assert/strict';import {identicalInvoice} from './invoice.mjs';
test('document resend requires matching business identity and exact retained source hash',()=>{
 const facts=Object.fromEntries(Object.entries({reference:'random-ref',date:'2024-04-09',total:'86.50'}).map(([k,value])=>[k,{value}]));
 const row={ref:'random-ref',partner_id:[47,'Someone'],currency_id:[9,'EUR'],invoice_date:'2024-04-09',amount_total:86.5,state:'draft'};
 const input={facts,partnerId:47,currencyId:9,sourceSha256:'original',attachmentHashes:['original']};
 assert.equal(identicalInvoice(row,input),true);assert.equal(identicalInvoice({...row,partner_id:[48,'Other']},input),false);assert.equal(identicalInvoice(row,{...input,attachmentHashes:['corrected']}),false);assert.equal(identicalInvoice({...row,state:'cancel'},input),false);
});
