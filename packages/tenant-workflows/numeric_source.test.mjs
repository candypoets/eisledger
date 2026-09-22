import test from 'node:test';
import assert from 'node:assert/strict';
import {extractSpans} from './accounting/workflows/extraction.mjs';
import {numericInput} from './accounting/workflows/values.mjs';
import {hash} from './accounting/mapping/packet.mjs';
for(const [literal,value] of [['50,000.00',50000],['1.750,00',1750],['1 750,00',1750],['1\u202f750,00',1750],['2,5',2.5],['1750.00',1750]])test(`whole source numeric span and exact transport: ${literal}`,()=>{
 const text=`Montant EUR ${literal}`,spans=extractSpans({id:'source',text,textSha256:hash(text)}).filter(s=>s.types.includes('number'));
 assert.deepEqual(spans.map(s=>s.text),[literal]);assert.equal(numericInput(spans[0].text),value);
 assert.equal(Buffer.from(text).subarray(spans[0].startByte,spans[0].endByte).toString(),literal);
});
test('ambiguous grouping and lossy values cannot become numeric inputs',()=>{
 for(const literal of ['1,000','12,34,56','9007199254740993'])assert.throws(()=>numericInput(literal));
});

test('invoice native read-back compares formatted source literals without changing precision',async()=>{
 const {identicalInvoice}=await import('./accounting/workflows/invoice.mjs');
 const row={ref:'INV-1',partner_id:[2,'Supplier'],currency_id:[1,'EUR'],invoice_date:'2025-01-01',amount_total:1750,state:'posted'};
 const facts={reference:{value:'INV-1'},date:{value:'2025-01-01'},total:{value:'1.750,00'}};
 const args={facts,partnerId:2,currencyId:1,sourceSha256:'source',attachmentHashes:['source']};
 assert.equal(identicalInvoice(row,args),true);
 assert.equal(identicalInvoice({...row,amount_total:1.75},args),false);
 assert.equal(identicalInvoice(row,{...args,facts:{...facts,total:{value:'1,750'}}}),false);
});
