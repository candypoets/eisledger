import test from 'node:test';
import assert from 'node:assert/strict';
import {invoiceAccountContext} from './invoice_account_context.mjs';
import {chooseInvoiceLineTreatment} from './invoice_treatment_hierarchy.mjs';
const fact=(value,quote=value,page=2)=>({value,source:{quote,page,sourceSha256:'pdf-hash',imageSha256:'page-hash',evidenceKind:'model_structured_extraction'}});

function fixture(){
 const line={line_index:0,description:fact('Annual software subscription'),quantity:fact('1'),printed_amount:fact('120.00'),basis:'gross',unitPriceInput:120};
 return {line,company:{name:'Actino SARL'},direction:'purchase',transaction:{direction:'purchase'},
  facts:{partner:fact('Software seller'),reference:fact('INV-2026-1'),currency:fact('EUR'),total:fact('120.00')},
  taxContext:{issuer:fact('Software seller'),buyer:fact('Actino SARL'),supply:fact('Online business software'),supplyKind:'service'},
  invoiceContext:[fact('Subscription for Actino business users')],
  sourcePart:{pages:[2,3],text:'Raw OCR with unrelated SPICE RACK'},
  primaryInvoice:{id:'bundle',sourceSha256:'pdf-hash',text:'Other invoice: SPICE RACK'},
  lines:[line,{description:fact('Separate delivery charge')}],supportingEvidence:[{text:'Unrelated stock invoice'}]};
}

test('account evidence retains Gemini context and provenance without raw text or other lines',()=>{
 const input=fixture(),original=structuredClone(input);
 const result=invoiceAccountContext(input,input.line);
 assert.equal(result.invoiceEvidence.facts.reference.source.imageSha256,'page-hash');
 assert.equal(result.invoiceEvidence.taxContext.supply.value,'Online business software');
 assert.equal(result.invoiceEvidence.context[0].value,'Subscription for Actino business users');
 assert.equal(result.invoiceEvidence.line.quantity.value,'1');
 assert.equal(result.invoiceEvidence.line.unitPriceInput,undefined,'no calculated adapter inputs');
 assert.deepEqual(result.sourcePart.pages,[2,3]);
 assert.ok(result.sourcePart.text.includes('Annual software subscription'));
 assert.ok(!JSON.stringify(result).includes('SPICE RACK'));
 assert.ok(!JSON.stringify(result).includes('Separate delivery charge'));
 assert.ok(!JSON.stringify(result).includes('Unrelated stock invoice'));
 assert.deepEqual(input,original,'source events stay immutable');
});

test('Gemini quotes on other invoice pages do not enter account evidence',()=>{
 const input=fixture();
 input.invoiceContext.push(fact('Another invoice item','SPICE RACK',1));
 input.taxContext.event_venue=fact('Other event','Another invoice venue',4);
 const result=invoiceAccountContext(input,input.line);
 assert.equal(result.invoiceEvidence.taxContext.event_venue,undefined);
 assert.equal(result.invoiceEvidence.context.length,1);
 assert.ok(!JSON.stringify(result).includes('SPICE RACK'));
});

test('all three account choices receive the same structured context without additional account calls',async()=>{
 const input=fixture(),context=invoiceAccountContext(input,input.line);
 const choices=['k_61','g_6132','a_1'],seen=[];
 const result=await chooseInvoiceLineTreatment({...input,
  accounts:[{id:1,code:'613200',name:'IT services',account_type:'expense'}],taxes:[],companyId:1,
  accountSourcePart:context.sourcePart,accountInvoiceEvidence:context.invoiceEvidence,
 },{ask:async packet=>{
  if(!packet.state.stage)return {answers:{choice:{choice:'NONE',confidence:1,probabilities:{NONE:1}}}};
  seen.push(packet.state);
  assert.deepEqual(packet.state.invoiceEvidence,context.invoiceEvidence);
  assert.equal(packet.state.company,input.company);
  assert.match(packet.state.instructions,/Classify invoiceEvidence.line/);
  const choice=choices.shift();
  return {answers:{choice:{choice,confidence:.9,probabilities:{[choice]:.9,NONE:.1}}}};
 }});
 assert.equal(result.account.account_id,1);
 assert.deepEqual(seen.map(state=>state.stage),['kind','parent','account']);
});
