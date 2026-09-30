import test from 'node:test';
import assert from 'node:assert/strict';
import {validateBankPdf,bankStatementDates} from './bank_pdf.mjs';
import {bankMapping} from './accounting/workflows/bank_rows.mjs';

function fixture(){
 const quote='18 October 2023 Supplier BILL-19 82.00 100.00';
 const document={text:'Currency: EUR\n'+quote+'\n',sourceSha256:'source',textSha256:'text',sourcePath:'inbox/bank.pdf'};
 const result={sourceSha256:'source',profile:'dated-amount-table-v1',currency:'EUR',pages:1,
  rows:[{date:'18 October 2023',description:'Supplier BILL-19',amount:'-82.00',amount_literal:'82.00',direction_column:'debit',balance:'100.00',quote,page:1,bbox:[0,0,100,10]}]};
 return {document,result};
}
test('PDF row provenance preserves unsigned debit literal and typed signed value',()=>{
 const {document,result}=fixture(),r=validateBankPdf(document,result).rows[0];
 assert.equal(r.source.amount.value,'-82.00');assert.equal(r.source.amount.raw,'82.00');
 const s=r.source.amount;
 assert.equal(Buffer.from(document.text).subarray(s.startByte,s.endByte).toString(),s.quote);
});
test('PDF extraction rejects changed source, invented values and invalid dates',()=>{
 for(const mutate of [r=>r.sourceSha256='other',r=>r.rows[0].amount='-99.00',r=>r.rows[0].date='30 February 2023',r=>r.rows[0].quote='invented']){
  const {document,result}=fixture();mutate(result);assert.throws(()=>validateBankPdf(document,result));
 }
});
test('PDF extraction accepts whitespace layout changes but rejects ambiguous row matches',()=>{
 const {document,result}=fixture();document.text=document.text.replaceAll(' ','   ');
 assert.equal(validateBankPdf(document,result).rows.length,1);
 document.text+='\n'+result.rows[0].quote;
 assert.throws(()=>validateBankPdf(document,result),/source_ambiguous/);
});
test('bank mapping invokes PDF fallback and preserves unbound rows without native mutations',async()=>{
 const {document,result}=fixture();let calls=0;
 const mapped=await bankMapping({document,companyId:1,resolveIdentity:false,save(){},
  rpc:async(model,method)=>{assert.equal(model,'res.company');assert.equal(method,'read');return [{currency_id:[1,'EUR']}];},
  jev:{ask(){throw Error('No model needed for supported PDF rows');}},
  extractBankPdf:async d=>{calls++;return validateBankPdf(d,result);}});
 assert.equal(calls,1);assert.equal(mapped.status,'mapped_unbound');assert.equal(mapped.rows.length,1);
});

test('statement-wide DMY evidence normalizes ambiguous dates and preserves exact quotes',()=>{
 const {document,result}=fixture();
 result.rows=[['16/03/2026','A'],['09/04/2026','B']].map(([date,label])=>({...result.rows[0],date,description:label,quote:`${date} ${label} 82.00 100.00`}));
 document.text='Currency: EUR\n'+result.rows.map(r=>r.quote).join('\n');
 const mapped=validateBankPdf(document,result);
 assert.equal(mapped.dateConvention,'DMY');assert.equal(mapped.rows[1].source.date.value,'2026-04-09');
 assert.equal(mapped.rows[1].source.date.raw,'09/04/2026');assert.equal(mapped.rows[1].source.date.quote,result.rows[1].quote);
});
test('MDY conventions also work; unsupported or contradictory conventions remain unresolved',()=>{
 assert.deepEqual(bankStatementDates([{date:'03/16/2026'},{date:'04/09/2026'}]).dates,['2026-03-16','2026-04-09']);
 assert.equal(bankStatementDates([{date:'09/04/2026'}]).reason,'bank_statement_date_convention_missing');
 assert.equal(bankStatementDates([{date:'16/03/2026'},{date:'03/16/2026'}]).reason,'bank_statement_date_convention_conflicting');
 assert.throws(()=>bankStatementDates([{date:'31/02/2026'}]),/date_or_quote_invalid/);
 assert.deepEqual(bankStatementDates([{date:'05/05/2026'}]).dates,['2026-05-05']);
});
