import test from 'node:test';
import assert from 'node:assert/strict';
import {invoiceJevFastPathCandidates,tryJevInvoiceFastPath} from './invoice_jev_fastpath.mjs';
import {recentInvoiceChoices} from './invoice_candidate_history.mjs';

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

test('tenant posted history supplies a bounded account shortlist when labels differ',()=>{
 const candidate=invoiceJevFastPathCandidates({...input,
  lines:[{...input.lines[0],description:{value:'Vehicle operating charge'}}],
  candidateHistory:{accounts:{5:8,6:2},taxes:{19:8,20:2}}});
 assert.deepEqual(candidate.accounts.map(account=>account.id),[5,6]);
 assert.deepEqual(candidate.taxes.map(tax=>tax.id),[19,20]);
});

test('posted choices count once per invoice and stay within the company and direction query',async()=>{
 let query;
 const result=await recentInvoiceChoices({companyId:7,direction:'purchase',accounts:[{id:5},{id:6}],taxes:[{id:19}],rpc:async(model,method,args,kwargs)=>{
  query={model,method,args,kwargs};
  return [
   {move_id:[10,'Bill A'],account_id:[5,'Fuel'],tax_ids:[19],display_type:'product'},
   {move_id:[10,'Bill A'],account_id:[5,'Fuel'],tax_ids:[19],display_type:'product'},
   {move_id:[11,'Bill B'],account_id:[6,'Travel'],tax_ids:[],display_type:'product'},
   {move_id:[11,'Bill B'],account_id:[999,'Payable'],tax_ids:[19],display_type:'payment_term'},
  ];
 }});
 assert.deepEqual(result.accounts,{5:1,6:1});
 assert.deepEqual(result.taxes,{19:1});
 assert.equal(result.invoiceCount,2);
 assert.equal(query.model,'account.move.line');
 assert.ok(JSON.stringify(query.args).includes('company_id'));
 assert.ok(JSON.stringify(query.args).includes('posted'));
 assert.ok(JSON.stringify(query.args).includes('in_invoice'));
});
