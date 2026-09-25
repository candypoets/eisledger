import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {invoiceResponseSchema,validateInvoiceInterpretation,createInvoiceInterpreter} from './invoice_interpreter.mjs';
import {createAccountingInterpreter} from './account_interpreter.mjs';
import {validateDocumentInterpretation,documentInterpretationSchema,resolveDocumentPassages} from './document_interpreter.mjs';
import {classifyDocument,digest} from './document_intake.mjs';
const temp=t=>{const out=mkdtempSync(join(tmpdir(),'batch-recovery-'));t.after(()=>rmSync(out,{recursive:true,force:true}));return out;};
test('invoice schema only exposes requested named fields and preserves accepted facts',()=>{
 const s=invoiceResponseSchema(['partner','lines']);assert.deepEqual(Object.keys(s.properties.fields.properties),['partner']);assert.equal(s.properties.fields.additionalProperties,false);
 const input={fields:['partner'],document:{id:'x',text:'Supplier Ltd'}};
 const response={fields:{partner:{value:'Supplier Ltd',quote:'Supplier Ltd'}},lines:null,lines_complete:false};
 assert.equal(validateInvoiceInterpretation(response,input).facts.partner.value,'Supplier Ltd');
 assert.throws(()=>validateInvoiceInterpretation({...response,fields:{...response.fields,total:{value:'9',quote:'9'}}},input),/unrequested/);
 assert.throws(()=>validateInvoiceInterpretation({...response,fields:{partner:{value:'Invented',quote:'Invented'}}},input),/absent/);
});
test('exhausted extraction correction yields recoverable typed failure',async t=>{
 const fn=createInvoiceInterpreter({out:temp(t),execute:async()=>({fields:{total:null},lines:null,lines_complete:false})});
 await assert.rejects(fn({fields:['partner'],document:{text:'Supplier'}}),e=>e.code==='invoice_extraction_response_invalid');
});
for(const final of ['selected','unresolved'])test('configuration gap is independently checked with every archived candidate: '+final,async t=>{
 let calls=0;
 const input={primaryInvoice:{id:'source',text:'Service fee 16%'},supportingEvidence:[],taxes:[{id:52,name:'16% S',active:false,type_tax_use:'purchase',invoice_repartition_line_ids:[]},{id:28,name:'16% G',active:false}],transaction:{direction:'purchase',moveType:'in_invoice'}};
 const interpret=createAccountingInterpreter({out:temp(t),execute:async({input:wire,prompt})=>{
  calls++;assert.equal(wire.taxes.length,2);
  if(calls===2)assert.match(prompt,/INDEPENDENT CONFIGURATION REVIEW/);
  const selected=calls===2&&final==='selected';
  return {decision:selected?'selected':'unresolved',tax_id:selected?52:null,blocker:selected?null:{kind:'configuration',request:null},rationale:'Checked native candidate scope',evidence:[{document_id:'source',passage_id:'d0_p0'}]};
 }});
 const result=await interpret.tax(input);assert.equal(calls,2);assert.equal(result.decision,final);
});
test('classification fallback rejects invented quotes and unsupported kinds',()=>{
 const input={source:{text:'Premium due'},questions:{kind:{criteria:{invoice:'Billed obligation',supporting:'Other'}}}};
 assert.deepEqual(documentInterpretationSchema(input.questions).properties.decisions.required,['kind']);
 const response={decisions:{kind:{choice:'invoice',quotes:['Premium due'],rationale:'Billed obligation'}}};
 validateDocumentInterpretation(response,input);
 assert.throws(()=>validateDocumentInterpretation({decisions:{kind:{...response.decisions.kind,quotes:['Missing']}}},input),/absent/);
 assert.throws(()=>validateDocumentInterpretation({decisions:{kind:{...response.decisions.kind,choice:'unknown'}}},input),/Invalid/);
});
for(const kind of ['invoice','supporting',null])test('uncertain intake uses evidence-bound fallback without manufacturing confidence: '+kind,async()=>{
 const text='Supplier premium notice to Example SARL. Premium due. Payment slip for same obligation.';let called=0;
 const ctx={case:{data:{company:{name:'Example SARL'},evidenceContext:[]}},evidence:[{id:'s',role:'document',text,source_hash:digest(text),text_hash:digest(text),provenance:{status:'processed',warnings:[],textKind:'embedded'}}],read:async(_,fn)=>fn(),services:{archive:{verifySource:async()=>true},interpretDocument:async input=>{
  called++;assert.ok(input.questions.kind);return {decisions:Object.fromEntries(Object.keys(input.questions).map(k=>[k,{choice:k==='kind'?kind:'single',quotes:['Premium due'],rationale:'Source assessment'}]))};
 }},ask:async p=>({answers:Object.fromEntries(Object.keys(p.questions).map(k=>{const value={kind:'invoice',category:'purchase_invoices',scope:'tenant',companyRole:'buyer',completeness:'single',documentDate:'NONE',accountingPeriod:'NONE',periodBasis:'NONE'}[k];return [k,{choice:value,confidence:k==='kind'?.1:.95,probabilities:{[value]:k==='kind'?.1:.95}}];}))})};
 const result=await classifyDocument(ctx);assert.equal(called,1);assert.equal(result.kind,kind);assert.equal(result.reason,kind?null:'uncertain_classification');
});

test('pending tenant identity cannot become an inferred buyer or seller',async()=>{
 const text='Invoice from Vendor to Customer';
 const ctx={case:{data:{company:{name:'Company name pending verification'}}},evidence:[{id:'s',role:'document',text,source_hash:digest(text),text_hash:digest(text),provenance:{status:'processed',warnings:[],textKind:'embedded'}}],read:async(_,fn)=>fn(),services:{archive:{verifySource:async()=>true}},ask:async p=>({answers:Object.fromEntries(Object.keys(p.questions).map(k=>{const v={kind:'invoice',category:'purchase_invoices',scope:'tenant',companyRole:'buyer',completeness:'single',documentDate:'NONE',accountingPeriod:'NONE',periodBasis:'NONE'}[k];return [k,{choice:v,confidence:1,probabilities:{[v]:1}}];}))})};
 const result=await classifyDocument(ctx);assert.equal(result.reason,'company_identity_required');assert.equal(result.scope,'unclear');assert.equal(result.companyRole,'NONE');
});

test('document fallback leaves uncertain bank ownership to the bank clarification workflow',async()=>{
 const text='Wise statement Account Holder Person';let fallbacks=0;
 const ctx={case:{data:{company:{name:'Example SARL'}}},evidence:[{id:'s',role:'document',text,source_hash:digest(text),text_hash:digest(text),provenance:{status:'processed',warnings:[],textKind:'embedded'}}],read:async(_,fn)=>fn(),services:{archive:{verifySource:async()=>true},interpretDocument:async()=>{fallbacks++;throw Error('Must not reinterpret bank ownership');}},ask:async p=>({answers:Object.fromEntries(Object.keys(p.questions).map(k=>{const v={kind:'bank_statement',category:'bank_statements',scope:'tenant',companyRole:'account_holder',completeness:'single',documentDate:'NONE',accountingPeriod:'NONE',periodBasis:'NONE'}[k];const certain=!['scope','companyRole'].includes(k);return [k,{choice:v,confidence:certain?1:.1,probabilities:{[v]:certain?1:.1}}];}))})};
 const result=await classifyDocument(ctx);assert.equal(fallbacks,0);assert.equal(result.kind,'bank_statement');assert.equal(result.scope,'unclear');assert.equal(result.reason,'uncertain_classification');
});

test('classification passage selection preserves layout bytes and rejects invented citations',()=>{
 const passages=[{id:'p0',quote:'Premium      due\nTotal  2 147,59'}];
 const wire={decisions:{kind:{choice:'invoice',passage_ids:['p0'],rationale:'Billed obligation'}}};
 const resolved=resolveDocumentPassages(wire,passages);assert.equal(resolved.decisions.kind.quotes[0],passages[0].quote);
 assert.throws(()=>resolveDocumentPassages({decisions:{kind:{...wire.decisions.kind,passage_ids:['other']}}},passages),/Unknown/);
 const schema=documentInterpretationSchema({kind:{criteria:{invoice:'Billed obligation'}}},passages);
 assert.deepEqual(schema.properties.decisions.properties.kind.properties.passage_ids.items.enum,['p0']);assert.equal(schema.properties.decisions.properties.kind.properties.quotes,undefined);
});
