import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {validateInvoiceStructure,structuralDate,createInvoiceStructureInterpreter} from './invoice_structure.mjs';
const q=(value,page=1)=>({value,quote:value,page});
const doc=()=>({pages:[1],kind:'invoice',relationship:'buyer',relationship_evidence:'Client requests bookkeeping.',fields:{partner:q('Supplier'),reference:q('A1'),date:q('2026-04-19'),due:null,currency:q('EUR'),net:null,tax:null,total:q('50.00')},date_iso:'2026-04-19',due_iso:null,date_reason:'Printed ISO date',lines:[{description:q('Subscription'),quantity:null,unit_price:null,printed_amount:q('50.00'),basis:'gross',amount_only:true}],discounts:[],complete:true,issues:[]});
const input={document:{id:'doc',sourceSha256:'source',pages:[{page:1,sha256:'image1'},{page:2,sha256:'image2'}]}};
test('amount-only gross source remains an amount, with no invented source quantity',()=>{
 const [d]=validateInvoiceStructure({documents:[doc()],other_document:true},input);
 assert.equal(d.lines[0].quantity,null);assert.equal(d.lines[0].quantityInput,1);assert.equal(d.lines[0].basis,'gross');assert.equal(d.lines[0].printed_amount.source.imageSha256,'image1');
});
test('a business invoice cannot borrow a fact from another invoice page',()=>{
 const d=doc();d.fields.total=q('50.00',2);
 assert.throws(()=>validateInvoiceStructure({documents:[d],other_document:true},input),/boundary/);
});
test('tax roles stay attached to their cited source page and leave an unstated venue empty',()=>{
 const d=doc();d.tax_context={issuer:q('Weezevent SAS'),organizer:q('Silicon Luxembourg'),buyer:q('Actino'),
  supply:q('Early Bird Ticket'),seller_vat:q('FR123'),buyer_vat:q('LU456'),printed_vat_rate:q('17%'),event_venue:null,
  supply_kind:'event_admission',legal_supplier_role:'unresolved'};
 const [invoice]=validateInvoiceStructure({documents:[d],other_document:true},input);
 assert.equal(invoice.taxContext.supplyKind,'event_admission');
 assert.equal(invoice.taxContext.event_venue,null);
 assert.equal(invoice.taxContext.organizer.source.imageSha256,'image1');
 d.tax_context.organizer=q('Silicon Luxembourg',2);
 assert.throws(()=>validateInvoiceStructure({documents:[d],other_document:true},input),/boundary/);
});
test('typed tax facts reject stitched quotations when source text is available',()=>{
 const d=doc();d.tax_context={issuer:{value:'Weezevent',quote:'SENDER Weezevent',page:1},organizer:null,buyer:null,
  supply:null,seller_vat:null,buyer_vat:null,printed_vat_rate:null,event_venue:null,
  supply_kind:'unresolved',legal_supplier_role:'issuer'};
 const source={document:{...input.document,extraction:{embedded:{text:'SENDER\nCLIENT\nWeezevent'}}}};
 assert.throws(()=>validateInvoiceStructure({documents:[d],other_document:true},source),/contiguous passage/);
 d.tax_context.issuer.quote='Weezevent';
 assert.equal(validateInvoiceStructure({documents:[d],other_document:true},source)[0].taxContext.issuer.value,'Weezevent');
});
test('date normalization retains the literal and rejects changed components',()=>{
 const evidence={value:'22/01/26',source:{page:1}};
 assert.equal(structuralDate(evidence,'2026-01-22','Client requested 2026; French date').source.printedValue,'22/01/26');
 assert.throws(()=>structuralDate(evidence,'2026-01-23','French date'),/components/);
});
test('partial quantity lines are not accepted as complete quantity-priced lines',()=>{
 const d=doc();d.lines[0].amount_only=false;
 assert.throws(()=>validateInvoiceStructure({documents:[d],other_document:true},input),/source inputs/);
});
test('printed final amount becomes the Odoo input for a discounted single-unit line',()=>{
 const d=doc();d.lines=[{description:q('Domain registration'),quantity:q('1.00'),unit_price:{value:'39.00',quote:'Unit Price Unit Discount Amount EUR\nDomain registration 1.00 39.00 15.01 23.99',page:1},printed_amount:{value:'23.99',quote:'Domain registration 1.00 39.00 15.01 23.99',page:1},basis:'net',amount_only:false}];
 assert.equal(validateInvoiceStructure({documents:[d],other_document:true},input)[0].lines[0].unitPriceInput,23.99);
 d.lines[0].unit_price.quote='Unit Price Amount EUR\nDomain registration 1.00 39.00 23.99';
 assert.equal(validateInvoiceStructure({documents:[d],other_document:true},input)[0].lines[0].unitPriceInput,23.99);
 d.lines[0].unit_price.quote='Unit Price Unit Discount Amount EUR\nDomain registration 1.00 39.00 15.01 23.99';
 d.discounts=[{description:q('Unit Discount'),amount:q('15.01'),basis:'net'}];
 assert.equal(validateInvoiceStructure({documents:[d],other_document:true},input)[0].lines[0].unitPriceInput,39);
});
test('discounts and multiple obligations retain independent evidence',()=>{
 const a=doc(),b=doc();a.discounts=[{description:q('Discount'),amount:q('-15.00'),basis:'gross'}];b.fields.reference=q('B2');
 const docs=validateInvoiceStructure({documents:[a,b],other_document:true},input);
 assert.equal(docs.length,2);assert.equal(docs[0].discounts[0].amount.value,'-15.00');
});

test('gross recording uses native inclusive tax and does not mutate immutable source lines',async()=>{
 const {invoiceRecord}=await import('./accounting/workflows/invoice.mjs');
 const line=Object.freeze({description:{value:'Service'},printed_amount:{value:'120.00'},quantityInput:1,unitPriceInput:120,basis:'gross',accountId:5,taxId:6});
 let values;
 const rpc=async(model,method,args)=>{
  if(model==='account.account')return [{id:5,account_type:'expense'}];
  if(model==='account.move'&&method==='search_read')return [];
  if(model==='account.tax'){assert.equal(method,'eisledger_price_included');assert.deepEqual(args,[[6]]);return 16;}
  if(model==='account.move'&&method==='create'){values=args[0];return 9;}
  if(model==='account.move'&&method==='read')return [{id:9,company_id:[1,'Company'],move_type:'in_invoice',partner_id:[3,'Supplier'],ref:'INV-9',invoice_date:'2026-04-19',currency_id:[1,'EUR'],amount_untaxed:100,amount_tax:20,amount_total:120,state:'draft',invoice_line_ids:[10]}];
  if(model==='account.move.line')return [{id:10,company_id:[1,'Company'],move_id:[9,'Invoice'],account_id:[5,'Expenses'],tax_ids:[16],name:'Service',quantity:1,price_unit:120,price_subtotal:100,price_total:120}];
  throw Error(model+'.'+method);
 };
 const result=await invoiceRecord({document:{},facts:{partner:{value:'Supplier'},reference:{value:'INV-9'},date:{value:'2026-04-19'},net:{value:'100.00'},tax:{value:'20.00'},total:{value:'120.00'}},moveType:'in_invoice',partnerId:3,newPartner:false,currencyId:1,lines:Object.freeze([line]),rpc,companyId:1});
 assert.equal(result.status,'draft_recorded');assert.equal(values.invoice_line_ids[0][2].price_unit,120);assert.deepEqual(values.invoice_line_ids[0][2].tax_ids,[[6,0,[16]]]);assert.equal(line.taxId,6);
});

test('gross expense without a VAT claim sends an empty native tax selection',async()=>{
 const {invoiceRecord}=await import('./accounting/workflows/invoice.mjs');
 const line={description:{value:'Rail fare'},printed_amount:{value:'97.00'},quantityInput:1,unitPriceInput:97,basis:'gross',accountId:5,taxId:null,taxDisposition:'gross_no_deduction'};
 let values;
 const rpc=async(model,method,args)=>{
  if(model==='account.account')return [{id:5,account_type:'expense'}];
  if(model==='account.move'&&method==='search_read')return [];
  if(model==='account.tax')throw Error('No tax should be selected');
  if(model==='account.move'&&method==='create'){values=args[0];return 9;}
  if(model==='account.move'&&method==='read')return [{id:9,company_id:[1,'Company'],move_type:'in_invoice',partner_id:[3,'Supplier'],ref:'FARE-9',invoice_date:'2026-04-19',currency_id:[1,'EUR'],amount_untaxed:97,amount_tax:0,amount_total:97,state:'draft',invoice_line_ids:[10]}];
  if(model==='account.move.line')return [{id:10,company_id:[1,'Company'],move_id:[9,'Invoice'],account_id:[5,'Travel'],tax_ids:[],name:'Rail fare',quantity:1,price_unit:97,price_subtotal:97,price_total:97}];
  throw Error(model+'.'+method);
 };
 const result=await invoiceRecord({document:{},facts:{partner:{value:'Supplier'},reference:{value:'FARE-9'},date:{value:'2026-04-19'},net:{value:'80.00'},tax:{value:'17.00'},total:{value:'97.00'}},moveType:'in_invoice',partnerId:3,newPartner:false,currencyId:1,lines:[line],rpc,companyId:1});
 assert.equal(result.status,'draft_recorded');assert.deepEqual(values.invoice_line_ids[0][2].tax_ids,[[6,0,[]]]);
});
test('linked unit discount verifies the source final amount through Odoo totals',async()=>{
 const {invoiceRecord}=await import('./accounting/workflows/invoice.mjs');
 const charge={description:{value:'Domain registration'},printed_amount:{value:'23.99'},quantityInput:1,unitPriceInput:39,basis:'net',accountId:5,taxId:51};
 const discount={description:{value:'Unit Discount'},printed_amount:{value:'-15.01'},quantityInput:1,unitPriceInput:-15.01,basis:'net',accountId:5,taxId:51,discountScope:'linked_charge',adjustsLineIndex:0};
 const rpc=async(model,method,args)=>{
  if(model==='account.account')return [{id:5,account_type:'expense'}];
  if(model==='account.tax')return 51;
  if(model==='account.move'&&method==='search_read')return [];
  if(model==='account.move'&&method==='create')return 1;
  if(model==='account.move'&&method==='read')return [{id:1,company_id:[1,'Company'],move_type:'in_invoice',partner_id:[3,'Supplier'],ref:'DISC-1',invoice_date:'2026-04-19',currency_id:[1,'EUR'],amount_untaxed:23.99,amount_tax:4.08,amount_total:28.07,state:'draft',invoice_line_ids:[10,11]}];
  if(model==='account.move.line')return [
   {id:10,company_id:[1,'Company'],move_id:[1,'Bill'],account_id:[5,'Expense'],tax_ids:[51],name:'Domain registration',quantity:1,price_unit:39,price_subtotal:39,price_total:45.63},
   {id:11,company_id:[1,'Company'],move_id:[1,'Bill'],account_id:[5,'Expense'],tax_ids:[51],name:'Unit Discount',quantity:1,price_unit:-15.01,price_subtotal:-15.01,price_total:-17.56}];
  throw Error(model+'.'+method);
 };
 const args={document:{},facts:{partner:{value:'Supplier'},reference:{value:'DISC-1'},date:{value:'2026-04-19'},net:{value:'23.99'},tax:{value:'4.08'},total:{value:'28.07'}},moveType:'in_invoice',partnerId:3,newPartner:false,currencyId:1,lines:[charge,discount],rpc,companyId:1};
 assert.equal((await invoiceRecord(args)).status,'draft_recorded');
 assert.equal((await invoiceRecord({...args,lines:[charge,{...discount,discountScope:null,adjustsLineIndex:null}]})).status,'needs_review');
});

test('a discount sign separated from its number by currency is still exact numeric evidence',async()=>{
 const {quotedNumberMatches}=await import('./invoice_structure.mjs');
 assert.equal(quotedNumberMatches('-12.50','Discount - €12.50'),true);
 assert.equal(quotedNumberMatches('-12,50','Remise - EUR 12,50'),true);
 assert.equal(quotedNumberMatches('-12.50','Charge €12.50'),false);
 assert.equal(quotedNumberMatches('-12.50','Discount - €125.00'),false);
});

test('invoice context retrieval excludes duplicated operational metadata',async()=>{
 const {selectInvoiceContext}=await import('./accounting/workflows/invoice_context.mjs');
 let called=0;
 const result=await selectInvoiceContext({document:{id:'invoice',text:'Subscription',classification:{trace:'x'.repeat(50000)},sourcePart:{text:'x'.repeat(50000)}},company:{name:'Company'},candidates:[{id:'policy',text:'Business use of software'}],jev:{ask:async packet=>{called++;assert.ok(JSON.stringify(packet).length<5000);return {answers:{policy:{choice:'include'}}};}}});
 assert.equal(called,1);assert.equal(result[0].id,'policy');
});
test('a timed-out Luna structure read retries once with Sol',async()=>{
 const out=mkdtempSync(join(tmpdir(),'invoice-structure-timeout-'));const calls=[];
 try{
  const interpret=createInvoiceStructureInterpreter({out,execute:async({model})=>{
   calls.push(model);
   if(model==='gpt-6-luna')throw Object.assign(Error('Timed out'),{code:'interpretation_timeout'});
   return {documents:[],other_document:true,notes:'No invoice in the source'};
  }});
  assert.deepEqual(await interpret({document:{id:'source',text:'Other document',sourceSha256:'source',extraction:{images:[]}},company:{},request:{currentMessage:''}}),[]);
  assert.deepEqual(calls,['gpt-6-luna','gpt-6-sol']);
 }finally{rmSync(out,{recursive:true,force:true});}
});
