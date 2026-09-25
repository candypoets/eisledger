import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {validateInvoiceInterpretation,createInvoiceInterpreter} from './invoice_interpreter.mjs';
import {invoiceExtraction} from './accounting/workflows/invoice.mjs';
const text='Supplier: Example Supplies\nInvoice: REF-123\nIssue: 2023-04-01\nDue: 2023-04-30\nCurrency: EUR\nDescription: Equipment\nQuantity: 2\nUnit price: 10.00\nNet: 20.00\nTax: 3.40\nTotal: 23.40';
const document={id:'source',text,sourceSha256:'source-hash',textSha256:'text-hash'};
const evidence=(value,quote)=>({value,quote});
const input={document,fields:['total']};
test('fallback retains exact source value and provenance',()=>{
 const r=validateInvoiceInterpretation({fields:[{field:'total',evidence:evidence('23.40','Total: 23.40')}],lines:null,lines_complete:false},input);
 assert.equal(r.facts.total.value,'23.40');assert.equal(Buffer.from(text).subarray(r.facts.total.source.startByte,r.facts.total.source.endByte).toString(),'Total: 23.40');
});
for(const [name,response] of [
 ['invented value',{fields:[{field:'total',evidence:evidence('99.00','Total: 23.40')}],lines:null,lines_complete:false}],
 ['unrequested field',{fields:[{field:'net',evidence:evidence('20.00','Net: 20.00')}],lines:null,lines_complete:false}],
 ['missing requested field',{fields:[],lines:null,lines_complete:false}],
 ['absent quote',{fields:[{field:'total',evidence:evidence('20','Not printed: 20')}],lines:null,lines_complete:false}],
])test('rejects '+name,()=>assert.throws(()=>validateInvoiceInterpretation(response,input)));

const multi={...document,text:'Items\nAlpha goods: quantity 2; unit EUR 10.00; amount 20.00\n\fPage 2\nBeta service\nQuantity 1\nPrice 7.00\nAmount 7.00\nTotal 27.00'};
const rows=[{description:evidence('Alpha goods','Alpha goods: quantity 2; unit EUR 10.00; amount 20.00'),quantity:evidence('2','quantity 2;'),unit_price:evidence('10.00','unit EUR 10.00;'),printed_amount:evidence('20.00','amount 20.00')},{description:evidence('Beta service','Beta service'),quantity:evidence('1','Quantity 1'),unit_price:evidence('7.00','Price 7.00'),printed_amount:evidence('7.00','Amount 7.00')}];
test('different layouts and pages share the same source-bound line structure',()=>{
 const r=validateInvoiceInterpretation({fields:[],lines:rows,lines_complete:true},{document:multi,fields:['lines']});
 assert.deepEqual(r.lines.map(l=>[l.description.value,l.quantityInput,l.unitPriceInput]),[['Alpha goods',2,10],['Beta service',1,7]]);
 assert.throws(()=>validateInvoiceInterpretation({fields:[],lines:[rows[0],rows[0]],lines_complete:true},{document:multi,fields:['lines']}),/Duplicate/);
 assert.equal(validateInvoiceInterpretation({fields:[],lines:rows,lines_complete:false},{document:multi,fields:['lines']}).lines,null);
 assert.equal(validateInvoiceInterpretation({fields:[],lines:[{...rows[0],quantity:null}],lines_complete:false},{document:multi,fields:['lines']}).lines,null);
 assert.throws(()=>validateInvoiceInterpretation({fields:[],lines:[{...rows[0],quantity:null}],lines_complete:true},{document:multi,fields:['lines']}));
});
test('adapter passes the whole invoice and requested fields inline',async t=>{
 const out=mkdtempSync(join(tmpdir(),'invoice-recovery-'));t.after(()=>rmSync(out,{recursive:true,force:true}));
 const recover=createInvoiceInterpreter({out,execute:async({input:wire,prompt})=>{
  assert.equal(wire.document.text,text);assert.deepEqual(wire.fields,['total']);assert.ok(prompt.includes(JSON.stringify(text)));
  return {fields:[{field:'total',evidence:evidence('23.40','Total: 23.40')}],lines:null,lines_complete:false};
 }});
 await recover(input);
});
const values={partner:'Example Supplies',reference:'REF-123',date:'2023-04-01',due:'2023-04-30',currency:'EUR',description:'Equipment',quantity:'2',unit_price:'10.00',net:'20.00',tax:'3.40',total:'23.40'};
const decision=(choice,strong=true)=>({choice,confidence:strong?1:.2,probabilities:{[choice]:strong?1:.2}});
const rpc=async(model)=>model==='account.move'?{}:model==='res.currency'?[{id:1,name:'EUR'}]:[];
for(const weak of [null,'total','quantity'])test('extraction recovers only unresolved inputs: '+weak,async()=>{
 let calls=0;
 const jev={ask:async(packet,{node})=>{
  if(node==='invoice_line_scope')return {answers:{coverage:decision('covered')}};
  assert.equal(node,'invoice_source_inputs');
  return {answers:Object.fromEntries(Object.entries(packet.questions).map(([key,q])=>{
   const choice=Object.entries(q.criteria).find(([,v])=>v===values[key])?.[0];assert.ok(choice,key);
   return [key,decision(choice,key!==weak)];
  }))};
 }};
 const recovered=await invoiceExtraction({documents:[document],rpc,jev,companyId:1,company:{id:1},save:()=>{},initialClassification:{kind:'invoice',companyRole:'buyer'},interpretInvoice:async request=>{
  calls++;assert.equal(request.document.text,text);
  if(weak==='total'){
   assert.deepEqual(request.fields,['total']);assert.equal(request.acceptedFacts.total,undefined);
   return {fields:[{field:'total',evidence:evidence('23.40','Total: 23.40')}],lines:null,lines_complete:false};
  }
  assert.deepEqual(request.fields,['lines']);
  return {fields:[],lines:[{description:evidence('Equipment','Description: Equipment'),quantity:evidence('2','Quantity: 2'),unit_price:evidence('10.00','Unit price: 10.00'),printed_amount:evidence('20.00','Net: 20.00')}],lines_complete:true};
 }});
 assert.equal(recovered.status,'extracted');assert.equal(calls,weak?1:0);
 if(weak==='quantity')assert.equal(recovered.lines[0].quantityInput,2);
});

test('one validation repair preserves accepted source requirements',async t=>{
 const out=mkdtempSync(join(tmpdir(),'invoice-repair-'));t.after(()=>rmSync(out,{recursive:true,force:true}));let calls=0;
 const recover=createInvoiceInterpreter({out,execute:async({attempt,prompt})=>{
  calls++;if(attempt)assert.match(prompt,/failed validation/);
  return {fields:[{field:'total',evidence:evidence(attempt?'23.40':'99.00','Total: 23.40')}],lines:null,lines_complete:false};
 }});await recover(input);assert.equal(calls,2);
});

test('repeated exact evidence retains all locations without inventing a unique position',()=>{
 const result=validateInvoiceInterpretation({fields:[{field:'partner',evidence:evidence('Supplier Ltd','Supplier Ltd')}],lines:null,lines_complete:false},{document:{...document,text:'Supplier Ltd header\nSupplier Ltd footer'},fields:['partner']});
 assert.equal(result.facts.partner.source.locations.length,2);assert.equal(result.facts.partner.source.startByte,undefined);
});

test('recording rejects a persisted purchase revenue choice before any mutation',async()=>{
 const {invoiceRecord}=await import('./accounting/workflows/invoice.mjs');let calls=0;
 const result=await invoiceRecord({moveType:'in_invoice',account:{id:9},rpc:async(model,method)=>{
  calls++;assert.equal(model,'account.account');assert.equal(method,'read');return [{id:9,account_type:'income'}];
 }});assert.equal(result.status,'needs_review');assert.deepEqual(result.unresolved,['account_direction_requires_review']);assert.equal(calls,1);
});

test('visual fallback attaches every verified page and accepts evidence absent from OCR',async t=>{
 const {writeFileSync,readFileSync}=await import('node:fs');
 const {createHash}=await import('node:crypto');
 const root=mkdtempSync(join(tmpdir(),'invoice-pages-'));t.after(()=>rmSync(root,{recursive:true,force:true}));
 const images=[1,2].map(page=>{const bytes=Buffer.from('image fixture '+page),path=`page-${page}.png`;writeFileSync(join(root,path),bytes);return {path,size:bytes.length,sha256:createHash('sha256').update(bytes).digest('hex')};});
 const visual={...document,text:'broken OCR',extraction:{jobDirectory:root,pageCount:2,images}};
 const request={document:visual,fields:['total']};
 const recover=createInvoiceInterpreter({out:join(root,'out'),execute:async({images:attached,input:wire})=>{
  assert.equal(attached.length,2);assert.equal(wire.document.pages[1].sha256,images[1].sha256);
  assert.equal(readFileSync(attached[1],'utf8'),'image fixture 2');
  return {fields:{total:{value:'23.40',quote:'Total EUR 23.40',page:2}},lines:null,lines_complete:false};
 }});
 const response=await recover(request),result=validateInvoiceInterpretation(response,request);
 assert.equal(result.facts.total.source.imageSha256,images[1].sha256);
 assert.equal(result.facts.total.source.evidenceKind,'visual_transcription');
 assert.equal(result.facts.total.source.startByte,undefined);
 assert.throws(()=>validateInvoiceInterpretation({...response,fields:{total:{...response.fields.total,page:3}}},request),/unavailable page/);
 writeFileSync(join(root,images[0].path),'changed bytes');
 await assert.rejects(recover(request),/integrity mismatch/);
});

test('Jev extraction failure reaches fallback and absent due date remains absent',async()=>{
 let calls=0;
 const recovered=await invoiceExtraction({documents:[document],rpc,jev:{ask:async()=>{throw Object.assign(Error('provider limit'),{name:'JevDecisionError'});}},companyId:1,company:{id:1},save:()=>{},initialClassification:{kind:'invoice',companyRole:'buyer'},interpretInvoice:async request=>{
  calls++;return {absent_fields:['due','net','tax'],fields:Object.fromEntries(request.fields.filter(k=>k!=='lines').map(k=>[k,['due','net','tax'].includes(k)?null:evidence(values[k],values[k])])),lines:[{description:evidence('Equipment','Description: Equipment'),quantity:evidence('2','Quantity: 2'),unit_price:evidence('10.00','Unit price: 10.00'),printed_amount:evidence('20.00','Net: 20.00')}],lines_complete:true};
 }});
 assert.equal(calls,1);assert.equal(recovered.status,'extracted');assert.equal(recovered.facts.due,undefined);assert.equal(recovered.facts.tax,undefined);
});

test('recording lets Odoo choose an unstated due date but still rejects wrong gross totals',async()=>{
 const {invoiceRecord}=await import('./accounting/workflows/invoice.mjs');
 for(const gross of [23.4,99]){
  let created;
  const facts=Object.fromEntries(Object.entries(values).filter(([key])=>!['due','net','tax'].includes(key)).map(([key,value])=>[key,{value}]));
  const result=await invoiceRecord({document,facts,moveType:'in_invoice',partnerId:2,newPartner:false,account:{id:9},tax:{id:3},currencyId:1,quantity:'2',companyId:1,rpc:async(model,method,args)=>{
   if(model==='account.account')return [{id:9,account_type:'expense'}];
   if(method==='search_read')return [];
   if(model==='account.move'&&method==='create'){created=args[0];return 5;}
   if(model==='account.move')return [{...created,id:5,invoice_date_due:'2023-04-01',amount_untaxed:20,amount_tax:3.4,amount_total:gross,invoice_line_ids:[7]}];
   if(model==='account.move.line')return [{...created.invoice_line_ids[0][2],company_id:1,move_id:5,tax_ids:[3],price_subtotal:20}];
   throw Error('Unexpected RPC');
  }});
  assert.equal(Object.hasOwn(created,'invoice_date_due'),false);
  assert.equal(result.status,gross===23.4?'draft_recorded':'needs_review');
 }
});

test('page preparation metadata never inflates text context selection',async()=>{
 const {selectInvoiceContext}=await import('./accounting/workflows/invoice_context.mjs');
 const source={...document,extraction:{embedded:{text:'duplicate OCR '.repeat(50000)}}};
 const result=await selectInvoiceContext({document:source,company:{id:1},candidates:[{...source,id:'other'}],jev:{ask:async packet=>{
  assert.equal(packet.state.invoice.extraction,undefined);assert.equal(packet.state.candidates[0].extraction,undefined);
  return {answers:{other:{choice:'include'}}};
 }}});
 assert.equal(result[0].extraction,undefined);assert.equal(result[0].text,text);
});

test('unreadable optional values are not silently treated as absent',async()=>{
 const recovered=await invoiceExtraction({documents:[document],rpc,jev:{ask:async()=>{throw Object.assign(Error('provider limit'),{name:'JevDecisionError'});}},companyId:1,company:{id:1},save:()=>{},initialClassification:{kind:'invoice',companyRole:'buyer'},interpretInvoice:async request=>({
  absent_fields:['net','tax'],fields:Object.fromEntries(request.fields.filter(k=>k!=='lines').map(k=>[k,['due','net','tax'].includes(k)?null:evidence(values[k],values[k])])),
  lines:[{description:evidence('Equipment','Equipment'),quantity:evidence('2','Quantity: 2'),unit_price:evidence('10.00','Unit price: 10.00'),printed_amount:evidence('20.00','Net: 20.00')}],lines_complete:true,
 })});
 assert.equal(recovered.status,'needs_review');assert.deepEqual(recovered.unresolved,['due']);
 assert.throws(()=>validateInvoiceInterpretation({fields:{total:evidence('23.40','Total: 23.40')},lines:null,lines_complete:false,absent_fields:['total']},input),/Invalid absent/);
});
