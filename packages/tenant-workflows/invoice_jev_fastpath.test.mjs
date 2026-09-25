import test from 'node:test';
import assert from 'node:assert/strict';
import {invoiceJevFastPathCandidates,tryJevInvoiceFastPath} from './invoice_jev_fastpath.mjs';

const input={company:{name:'Actino',vat:'LU12345678'},transaction:{direction:'purchase',moveType:'in_invoice'},facts:{partner:{value:'Fuel SARL'}},primaryInvoice:{id:'invoice',text:'Fuel SARL. Diesel fuel. TVA 17%. Actino LU12345678.'},supportingEvidence:[],partners:[],accounts:[{id:5,code:'605100',name:'Diesel fuel',account_type:'expense'},{id:6,code:'605200',name:'Travel expenses',account_type:'expense'}],taxes:[{id:19,name:'17% G',amount:17,amount_type:'percent',type_tax_use:'purchase',templateMeaning:'Domestic purchase of goods',active:true},{id:20,name:'17% S',amount:17,amount_type:'percent',type_tax_use:'purchase',templateMeaning:'Domestic purchase of services',active:true}],lines:[{line_index:0,description:{value:'Diesel fuel'},printed_amount:{value:'10.00'},basis:'gross'}]};
const jev=(confidence=1)=>({ask:async(packet)=>({answers:Object.fromEntries(Object.keys(packet.questions).map(key=>{const answer=key==='domestic'?'yes':key==='account'?'id_5':'id_19';return [key,{choice:answer,confidence,probabilities:{[answer]:confidence}}];}))})});

test('small Jev fast path accepts only confident source-backed native choices',async()=>{
 const candidates=invoiceJevFastPathCandidates(input);assert.deepEqual(candidates.accounts.map(a=>a.id),[5]);assert.deepEqual(candidates.taxes.map(t=>t.id),[19,20]);
 const result=await tryJevInvoiceFastPath(input,jev());assert.equal(result.method,'jev_fast_path');assert.equal(result.lines[0].account_id,5);assert.equal(result.lines[0].tax_id,19);
 assert.equal(await tryJevInvoiceFastPath(input,jev(.6)),null);
});
test('unsupported chart match or VAT regime falls through to whole-invoice Luna',async()=>{
 assert.equal(invoiceJevFastPathCandidates({...input,lines:[{...input.lines[0],description:{value:'A project-specific capital allocation'}}]}),null);
 assert.equal(invoiceJevFastPathCandidates({...input,primaryInvoice:{...input.primaryInvoice,text:'Fuel SARL. Diesel fuel. Foreign VAT amount not stated.'}}),null);
 assert.equal(invoiceJevFastPathCandidates({...input,company:{...input.company,vat:null}}),null);
});
