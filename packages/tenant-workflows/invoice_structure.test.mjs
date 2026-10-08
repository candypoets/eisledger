import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync,writeFileSync,readFileSync,readdirSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {createInvoiceStructureInterpreter,materializeInvoiceStructure,DEFAULT_INVOICE_STRUCTURE_MODEL,preserveInvoiceCorrectionIdentity} from './invoice_structure.mjs';
import {mergeStructuredDiscountLines} from './invoice_structure_events.mjs';
const q=(value,page=1)=>({value,quote:value,page});
const doc=()=>({pages:[1],kind:'invoice',relationship:'buyer',relationship_evidence:'Client requests bookkeeping.',fields:{partner:q('Supplier'),reference:q('A1'),date:q('2026-04-19'),due:null,currency:q('EUR'),net:null,tax:null,total:q('50.00')},date_iso:'2026-04-19',due_iso:null,date_reason:'Printed ISO date',lines:[{description:q('Subscription'),quantity:null,unit_price:null,printed_amount:q('50.00'),basis:'gross',amount_only:true}],discounts:[],context_quotes:[],tax_context:null,complete:true,issues:[]});
const input={document:{id:'doc',sourceSha256:'source',pages:[{page:1,sha256:'image1'},{page:2,sha256:'image2'}]},structureModel:DEFAULT_INVOICE_STRUCTURE_MODEL};
const materialize=(documents,inputValue=input)=>materializeInvoiceStructure({documents,other_document:false,notes:''},inputValue);

test('amount-only gross source remains an amount, with no invented source quantity',()=>{
 const [d]=materialize([doc()]);
 assert.equal(d.lines[0].quantity,null);assert.equal(d.lines[0].quantityInput,1);assert.equal(d.lines[0].basis,'gross');assert.equal(d.lines[0].printed_amount.source.imageSha256,'image1');
});

test('Gemini inference is retained instead of rejected by a quotation gate',()=>{
 const d=doc();d.fields.currency={value:'PHP',quote:'Sean V. Marasigan, Philippines',page:1};
 const [invoice]=materialize([d]);
 assert.equal(invoice.facts.currency.value,'PHP');assert.equal(invoice.facts.currency.source.evidenceKind,'model_inference');
});

test('unprinted monetary inference is left to Odoo instead of becoming a verification fact',()=>{
 const d=doc();d.fields.net={value:'8.55',quote:'Total Inc VAT PAID 10.00',page:1};
 const [invoice]=materialize([d]);
 assert.equal(invoice.facts.net,undefined);assert.equal(invoice.facts.total.value,'50.00');
});

test('materialization preserves separate discounts and uses the printed final amount for a discounted single unit',()=>{
 const d=doc();d.lines=[{description:q('Domain registration'),quantity:q('1.00'),unit_price:q('39.00'),printed_amount:q('23.99'),basis:'net',amount_only:false}];
 assert.equal(materialize([d])[0].lines[0].unitPriceInput,23.99);
 d.discounts=[{description:q('Unit Discount'),amount:q('15.01'),basis:'net'}];
 const [invoice]=materialize([d]);assert.equal(invoice.lines[0].unitPriceInput,39);assert.equal(invoice.discounts[0].amount.value,'15.01');
});

test('an explicitly duplicated structured discount is admitted to Odoo exactly once',()=>{
 const source={page:1,quote:'Remise',sourceSha256:'source'};
 const lines=mergeStructuredDiscountLines([
  {description:{value:'Service',source},printed_amount:{value:'39.00',source},quantityInput:1,unitPriceInput:39,basis:'net'},
  {description:{value:'Remise',source},printed_amount:{value:'-15.01',source},quantityInput:1,unitPriceInput:-15.01,basis:'net'},
 ],[{description:{value:'Remise',source},amount:{value:'15.01',source},basis:'net'}]);
 assert.equal(lines.length,2);assert.equal(lines[1].discount,true);assert.equal(lines[1].unitPriceInput,-15.01);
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
  if(model==='account.move'&&method==='unlink')return true;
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

test('Odoo mismatch deterministically retries a printed extended amount without reclassifying treatment',async()=>{
 const {invoiceRecord}=await import('./accounting/workflows/invoice.mjs');
 const line={description:{value:'Two items'},printed_amount:{value:'50.00'},quantityInput:2,unitPriceInput:30,basis:'net',accountId:5,taxId:null,taxDisposition:'gross_no_deduction'};
 let sequence=0,current=null,currentLine=null,creates=0,unlinks=0;
 const rpc=async(model,method,args)=>{
  if(model==='account.account')return [{id:5,account_type:'expense'}];
  if(model==='account.tax')throw Error('Treatment must not be selected again');
  if(model==='account.move'&&method==='search_read')return [];
  if(model==='account.move'&&method==='create'){
   creates++;const values=args[0],input=values.invoice_line_ids[0][2],id=++sequence,total=input.quantity*input.price_unit;
   current={id,...values,company_id:[1,'Company'],partner_id:[3,'Supplier'],currency_id:[1,'EUR'],state:'draft',amount_untaxed:total,amount_tax:0,amount_total:total,invoice_line_ids:[id+100]};
   currentLine={id:id+100,company_id:[1,'Company'],move_id:[id,'Bill'],account_id:[input.account_id,'Expense'],tax_ids:input.tax_ids[0][2],name:input.name,quantity:input.quantity,price_unit:input.price_unit,price_subtotal:total,price_total:total};return id;
  }
  if(model==='account.move'&&method==='read')return current?[current]:[];
  if(model==='account.move'&&method==='unlink'){unlinks++;current=null;currentLine=null;return true;}
  if(model==='account.move.line'&&method==='read')return currentLine?[currentLine]:[];
  throw Error(model+'.'+method);
 };
 const result=await invoiceRecord({document:{},facts:{partner:{value:'Supplier'},reference:{value:'EXT-1'},date:{value:'2026-04-19'},total:{value:'50.00'}},moveType:'in_invoice',partnerId:3,newPartner:false,currencyId:1,lines:[line],rpc,companyId:1});
 assert.equal(result.status,'draft_recorded');assert.equal(result.deterministicRepair.kind,'printed_line_amount');
 assert.equal(result.values.invoice_line_ids[0][2].account_id,5);assert.deepEqual(result.values.invoice_line_ids[0][2].tax_ids,[[6,0,[]]]);
 assert.equal(result.values.invoice_line_ids[0][2].quantity,1);assert.equal(result.values.invoice_line_ids[0][2].price_unit,50);
 assert.equal(creates,3);assert.equal(unlinks,2);
});

test('Odoo mismatch can switch the native tax price basis while retaining the selected tax',async()=>{
 const {invoiceRecord}=await import('./accounting/workflows/invoice.mjs');
 const line={description:{value:'Subscription'},printed_amount:{value:'117.00'},quantityInput:1,unitPriceInput:117,basis:'net',accountId:5,taxId:6,taxDisposition:'native'};
 let sequence=0,current=null,currentLine=null;
 const rpc=async(model,method,args)=>{
  if(model==='account.account')return [{id:5,account_type:'expense'}];
  if(model==='account.tax')return method==='eisledger_price_included'?16:6;
  if(model==='account.move'&&method==='search_read')return [];
  if(model==='account.move'&&method==='create'){
   const values=args[0],input=values.invoice_line_ids[0][2],included=input.tax_ids[0][2][0]===16,id=++sequence;
   current={id,...values,company_id:[1,'Company'],partner_id:[3,'Supplier'],currency_id:[1,'EUR'],state:'draft',amount_untaxed:included?100:117,amount_tax:included?17:19.89,amount_total:included?117:136.89,invoice_line_ids:[id+100]};
   currentLine={id:id+100,company_id:[1,'Company'],move_id:[id,'Bill'],account_id:[5,'Expense'],tax_ids:input.tax_ids[0][2],name:input.name,quantity:1,price_unit:117,price_subtotal:included?100:117,price_total:included?117:136.89};return id;
  }
  if(model==='account.move'&&method==='read')return current?[current]:[];
  if(model==='account.move'&&method==='unlink'){current=null;currentLine=null;return true;}
  if(model==='account.move.line'&&method==='read')return currentLine?[currentLine]:[];
  throw Error(model+'.'+method);
 };
 const result=await invoiceRecord({document:{},facts:{partner:{value:'Supplier'},reference:{value:'VAT-1'},date:{value:'2026-04-19'},net:{value:'100'},tax:{value:'17'},total:{value:'117'}},moveType:'in_invoice',partnerId:3,newPartner:false,currencyId:1,lines:[line],rpc,companyId:1});
 assert.equal(result.status,'draft_recorded');assert.equal(result.deterministicRepair.kind,'price_basis');
 assert.equal(result.effectiveLines[0].taxId,6);assert.equal(result.effectiveLines[0].basis,'gross');
 assert.deepEqual(result.values.invoice_line_ids[0][2].tax_ids,[[6,0,[16]]]);
});

test('deterministic repair removes exhausted candidates before visual fallback',async()=>{
 const {invoiceRecord}=await import('./accounting/workflows/invoice.mjs');
 const line={description:{value:'Items'},printed_amount:{value:'50'},quantityInput:2,unitPriceInput:30,basis:'net',accountId:5,taxId:null,taxDisposition:'gross_no_deduction'};
 let sequence=0,current=null,currentLine=null,creates=0,unlinks=0;
 const rpc=async(model,method,args)=>{
  if(model==='account.account')return [{id:5,account_type:'expense'}];
  if(model==='account.move'&&method==='search_read')return [];
  if(model==='account.move'&&method==='create'){
   creates++;const values=args[0],input=values.invoice_line_ids[0][2],id=++sequence,total=input.quantity*input.price_unit;
   current={id,...values,company_id:[1,'Company'],partner_id:[3,'Supplier'],currency_id:[1,'EUR'],state:'draft',amount_untaxed:total,amount_tax:0,amount_total:total,invoice_line_ids:[id+100]};
   currentLine={id:id+100,company_id:[1,'Company'],move_id:[id,'Bill'],account_id:[5,'Expense'],tax_ids:[],name:input.name,quantity:input.quantity,price_unit:input.price_unit,price_subtotal:total,price_total:total};return id;
  }
  if(model==='account.move'&&method==='read')return current?[current]:[];
  if(model==='account.move'&&method==='unlink'){unlinks++;current=null;currentLine=null;return true;}
  if(model==='account.move.line'&&method==='read')return currentLine?[currentLine]:[];
  throw Error(model+'.'+method);
 };
 const result=await invoiceRecord({document:{},facts:{partner:{value:'Supplier'},reference:{value:'NO-MATCH'},date:{value:'2026-04-19'},total:{value:'40'}},moveType:'in_invoice',partnerId:3,newPartner:false,currencyId:1,lines:[line],rpc,companyId:1});
 assert.equal(result.status,'needs_review');assert.equal(result.candidateDiscarded,true);
 assert.equal(result.deterministicRepair.reason,'no_exact_match');assert.equal(current,null);
 assert.equal(creates,2);assert.equal(unlinks,2);
});

test('a source-total mismatch discards only its exact newly-created draft before structure correction',async()=>{
 const {discardMismatchedInvoiceCandidate}=await import('./accounting/workflows/invoice.mjs');
 let removed=false;
 const result={status:'needs_review',unresolved:['source_to_odoo_verification_failed'],id:9,
  values:{company_id:1,move_type:'in_invoice',partner_id:3,ref:'INV-9',invoice_date:'2026-04-19',currency_id:1},
  readback:{id:9,company_id:[1,'Company'],move_type:'in_invoice',partner_id:[3,'Supplier'],ref:'INV-9',invoice_date:'2026-04-19',currency_id:[1,'EUR'],state:'draft'},
  lineReadback:[],verification:{identity:true,lineCount:true,exactLineInputs:true,total:false}};
 const rpc=async(model,method,args)=>{
  assert.equal(model,'account.move');
  if(method==='read')return [result.readback];
  if(method==='unlink'){assert.deepEqual(args,[[9]]);removed=true;return true;}
  if(method==='search_read'){assert.equal(removed,true);return [];}
  throw Error(method);
 };
 assert.equal((await discardMismatchedInvoiceCandidate({result,rpc,companyId:1})).status,'discarded');
 assert.equal((await discardMismatchedInvoiceCandidate({result:{...result,readback:{...result.readback,state:'posted'}},rpc,companyId:1})).status,'not_discarded');
});

test('invoice context retrieval excludes duplicated operational metadata',async()=>{
 const {selectInvoiceContext}=await import('./accounting/workflows/invoice_context.mjs');
 let called=0;
 const result=await selectInvoiceContext({document:{id:'invoice',text:'Subscription',classification:{trace:'x'.repeat(50000)},sourcePart:{text:'x'.repeat(50000)}},company:{name:'Company'},candidates:[{id:'policy',text:'Business use of software'}],jev:{ask:async packet=>{called++;assert.ok(JSON.stringify(packet).length<5000);return {answers:{policy:{choice:'include'}}};}}});
 assert.equal(called,1);assert.equal(result[0].id,'policy');
});
test('Gemini structure adapter accepts a supported inferred currency before Jev',async()=>{
 const out=mkdtempSync(join(tmpdir(),'invoice-structure-gemini-'));const calls=[];
 try{
  const interpret=createInvoiceStructureInterpreter({out,execute:async({model,request})=>{
   calls.push(model);
   assert.match(request.messages[0].content[0].text,/printed column headings and totals summary/);
   assert.match(request.messages[0].content[0].text,/never in both lines and discounts/);
   assert.match(request.messages[0].content[0].text,/FINAL post-discount invoice net and VAT amounts/);
   assert.match(request.messages[0].content[0].text,/line-level discount printed in columns/);
   const value=doc();value.fields.currency={value:'PHP',quote:'Sean V. Marasigan, Philippines',page:1};
   return {documents:[value],other_document:false,notes:'One invoice'};
  }});
  const [invoice]=await interpret({document:{id:'source',text:'Invoice',sourceSha256:'source',extraction:{pageCount:0,images:[]}},company:{},request:{currentMessage:''}});
  assert.equal(invoice.facts.currency.value,'PHP');
  assert.equal(invoice.facts.currency.source.evidenceKind,'model_inference');
  assert.deepEqual(calls,[DEFAULT_INVOICE_STRUCTURE_MODEL]);
 }finally{rmSync(out,{recursive:true,force:true});}
});

test('Gemini structure correction receives the native discrepancy with focused pages',async()=>{
 const out=mkdtempSync(join(tmpdir(),'invoice-structure-correction-'));
 try{
  const images=[1,2].map(page=>{const path=`page-${page}.jpg`,bytes=Buffer.from(`page ${page}`);writeFileSync(join(out,path),bytes);return {path,page,size:bytes.length,sha256:createHash('sha256').update(bytes).digest('hex')};});
  const correction={reference:'INV-9',odoo:{verification:{total:false},readback:{amount_total:58.5}}};
  const interpret=createInvoiceStructureInterpreter({out,execute:async({input,request})=>{
   assert.deepEqual(input.correction,correction);assert.deepEqual(input.pageGroup,[2]);
   assert.match(request.messages[0].content[1].text,/Odoo structure-correction context/);
   const value=doc();value.pages=[2];value.fields.reference=q('INV-9',2);return {documents:[value],other_document:false,notes:'Corrected'};
  }});
  const [invoice]=await interpret({document:{id:'source',text:'Invoice',sourceSha256:'source',extraction:{pageCount:2,imageRoot:out,images}},company:{},request:{currentMessage:''},pageGroup:[2],correction});
  assert.equal(invoice.facts.reference.value,'INV-9');assert.deepEqual(invoice.pages,[2]);
 }finally{rmSync(out,{recursive:true,force:true});}
});


for(const recover of [true,false])test(`malformed Gemini JSON ${recover?'recovers on one identical replay':'stops after the bounded replay'}`,async t=>{
 const out=mkdtempSync(join(tmpdir(),'gemini-json-retry-'));
 t.after(()=>rmSync(out,{recursive:true,force:true}));
 const requests=[];
 const interpret=createInvoiceStructureInterpreter({out,apiKey:'synthetic-test-key',fetchImpl:async(_url,options)=>{
  requests.push(options.body);
  const content=recover&&requests.length===2?JSON.stringify({documents:[doc()],other_document:false,notes:''}):'{"documents":[';
  return {ok:true,status:200,json:async()=>({model:DEFAULT_INVOICE_STRUCTURE_MODEL,choices:[{finish_reason:recover&&requests.length===2?'stop':'length',message:{content}}],usage:{prompt_tokens:10,completion_tokens:20}})};
 }});
 const execute=()=>interpret({document:{id:'invoice',text:'Invoice A1'},company:{name:'Tenant'},request:{currentMessage:'Book this invoice'}});
 if(recover){const [invoice]=await execute();assert.equal(invoice.facts.reference.value,'A1');}
 else await assert.rejects(execute(),/invalid JSON/);
 assert.equal(requests.length,2);assert.equal(requests[0],requests[1]);
 const directory=join(out,readdirSync(out)[0]);
 assert.equal(JSON.parse(readFileSync(join(directory,'provider-response-1.json'))).choices[0].message.content,'{"documents":[');
 const invocation=JSON.parse(readFileSync(join(directory,'invocation.json')));
 assert.equal(invocation.attempts.length,2);assert.equal(invocation.attempts[0].status,'failed');
 assert.equal(invocation.attempts[1].status,recover?'parsed':'failed');
});

test('Permanent Gemini HTTP errors do not retry',async t=>{
 const out=mkdtempSync(join(tmpdir(),'gemini-http-failure-'));t.after(()=>rmSync(out,{recursive:true,force:true}));let calls=0;
 const interpret=createInvoiceStructureInterpreter({out,apiKey:'synthetic-test-key',fetchImpl:async()=>{calls++;return {ok:false,status:401,json:async()=>({error:{message:'Unauthorized'}})};}});
 await assert.rejects(interpret({document:{id:'invoice',text:'Invoice'}}),/failed \(401\)/);assert.equal(calls,1);
});

test('quoted party addresses and interpreted countries survive Gemini materialization',()=>{
 const d=doc();d.tax_context={buyer:q('The Tinkering Society, LLC'),buyer_address:q('15029 N. Thomson Peak Pkwy, 85260 Scottsdale'),
  buyer_country:{value:'United States',quote:'15029 N. Thomson Peak Pkwy, 85260 Scottsdale',page:1},
  issuer_address:q('29 Boulevard Prince Henri, L-1724 Luxembourg'),issuer_country:q('Luxembourg'),supply_kind:'service',legal_supplier_role:'issuer'};
 const [r]=materialize([d]);
 assert.equal(r.taxContext.buyer_address.value,'15029 N. Thomson Peak Pkwy, 85260 Scottsdale');
 assert.equal(r.taxContext.buyer_country.value,'United States');assert.equal(r.taxContext.buyer_country.source.evidenceKind,'model_inference');
 assert.equal(r.taxContext.buyer_address.source.imageSha256,'image1');
 assert.equal(r.taxContext.issuer_address.value,'29 Boulevard Prince Henri, L-1724 Luxembourg');
});

test('special taxable basis and its printed wording survive visual materialization',()=>{
 const d=doc();d.tax_context={tax_base_kind:'special_basis',tax_wording:q('VAT on profit margin'),supply_kind:'goods',legal_supplier_role:'issuer'};
 const [r]=materialize([d]);
 assert.equal(r.taxContext.taxBaseKind,'special_basis');
 assert.equal(r.taxContext.tax_wording.source.quote,'VAT on profit margin');
});

for(const failure of ['network','timeout','http'])test(`transient Gemini ${failure} failure recovers with the identical request`,async t=>{
 const out=mkdtempSync(join(tmpdir(),'gemini-transport-'));t.after(()=>rmSync(out,{recursive:true,force:true}));const requests=[];
 const interpret=createInvoiceStructureInterpreter({out,apiKey:'synthetic-test-key',fetchImpl:async(_url,options)=>{
  requests.push(options.body);
  if(requests.length===1){if(failure==='http')return {ok:false,status:503,json:async()=>({})};const error=new TypeError('fetch failed');if(failure==='timeout')error.name='TimeoutError';throw error;}
  return {ok:true,status:200,json:async()=>({choices:[{message:{content:JSON.stringify({documents:[doc()],other_document:false,notes:''})}}]})};
 }});
 assert.equal((await interpret({document:{id:'invoice',text:'Invoice'}}))[0].facts.reference.value,'A1');
 assert.equal(requests.length,2);assert.equal(requests[0],requests[1]);
});
test('persistent transport failures stop at the configured attempt budget',async t=>{
 const out=mkdtempSync(join(tmpdir(),'gemini-transport-'));t.after(()=>rmSync(out,{recursive:true,force:true}));let calls=0;
 const interpret=createInvoiceStructureInterpreter({out,apiKey:'synthetic-test-key',fetchImpl:async()=>{calls++;throw new TypeError('fetch failed');}});
 await assert.rejects(interpret({document:{id:'invoice',text:'Invoice'}}),error=>error.code==='invoice_structure_transport_failed');assert.equal(calls,2);
});
test('tenant buyer identity overrides a contradictory sale role while preserving evidence',()=>{
 const d=doc();d.relationship='seller';d.tax_context={issuer:q('Supplier'),buyer:q('Tenant S.à r.l.')};
 const [result]=materialize([d],{...input,company:{name:'Tenant S.à r.l.'}});
 assert.equal(result.relationship,'buyer');assert.equal(result.taxContext.issuer.value,'Supplier');assert.ok(result.relationshipCorrection);
});
test('amount correction cannot change invoice identity, purchase direction or admission',()=>{
 const original={kind:'invoice',direction:'purchase',posting_status:'eligible',facts:{partner:{value:'Supplier'},reference:{value:'INV-1'},date:{value:'2026-01-01'},currency:{value:'EUR'}},taxContext:{issuer:{value:'Supplier'},buyer:{value:'Tenant'}}};
 const corrected={kind:'credit_note',relationship:'seller',posting_status:'proforma',facts:{partner:{value:'Tenant'},reference:{value:'NEW'},date:{value:'2025-01-01'},currency:{value:'USD'},total:{value:'100'}},taxContext:{issuer:{value:'Tenant'},buyer:{value:'Supplier'}},lines:[{unitPriceInput:100}]};
 const result=preserveInvoiceCorrectionIdentity(corrected,original);
 assert.equal(result.relationship,'buyer');assert.equal(result.kind,'invoice');assert.equal(result.posting_status,'eligible');
 for(const key of ['partner','reference','date','currency'])assert.deepEqual(result.facts[key],original.facts[key]);
 assert.deepEqual(result.taxContext,original.taxContext);assert.deepEqual(result.lines,corrected.lines);assert.equal(result.facts.total.value,'100');
});

test('missing native draft readback returns a precise review result instead of crashing',async()=>{
 const {invoiceRecord}=await import('./accounting/workflows/invoice.mjs');
 const result=await invoiceRecord({document:{},facts:{partner:{value:'Supplier'},reference:{value:'INV-1'},date:{value:'2026-04-19'},total:{value:'97.00'}},moveType:'in_invoice',partnerId:3,newPartner:false,currencyId:1,companyId:1,
  lines:[{description:{value:'Fare'},printed_amount:{value:'97.00'},quantityInput:1,unitPriceInput:97,basis:'net',accountId:5,taxId:null}],rpc:async(model,method)=>{
   if(model==='account.account')return [{id:5,account_type:'expense'}];
   if(model==='account.move'&&method==='search_read')return [];
   if(model==='account.move'&&method==='create')return 9;
   if(model==='account.move'&&method==='read')return [];
   throw Error(model+'.'+method);
  }});
 assert.equal(result.status,'needs_review');assert.ok(result.unresolved.includes('native_draft_record_unavailable'));
});
