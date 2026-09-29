import test from 'node:test';
import assert from 'node:assert/strict';
import {createInvoiceTaxFieldExtractor,mergeInvoiceTaxContext} from './invoice_tax_field_extractor.mjs';

test('extractor validates cited fields and maps them into tax context',async()=>{
 const result={seller_name:{value:'OpenAI Ireland Limited',quote:'OpenAI Ireland Limited',page:2},buyer_name:null,
  seller_vat_id:{value:'IE4143435AH',quote:'IE VAT IE4143435AH',page:2},buyer_vat_id:null,supply_kind:'service',
  shipment_origin:null,delivery_destination:null,printed_vat_rate:{value:'0%',quote:'Tax 0%',page:2},
  tax_wording:{value:'reverse charge',quote:'Tax to be paid on reverse charge basis',page:2}};
 const fetchImpl=async()=>({ok:true,status:200,json:async()=>({model:'test',choices:[{message:{content:JSON.stringify(result)}}],usage:{prompt_tokens:10}})});
 const extract=createInvoiceTaxFieldExtractor({apiKey:'secret',fetchImpl});
 const extracted=await extract({sourcePart:{pages:[2],text:'OpenAI Ireland Limited\nIE VAT IE4143435AH\nTax 0%\nTax to be paid on reverse charge basis'}});
 assert.equal(extracted.taxContext.seller_vat.value,'IE4143435AH');
 assert.equal(extracted.taxContext.tax_wording.source.page,2);
});

test('extractor rejects a quote that does not occur on the cited page',async()=>{
 const result={seller_name:{value:'Fabricated',quote:'Fabricated',page:1},buyer_name:null,seller_vat_id:null,buyer_vat_id:null,
  supply_kind:'service',shipment_origin:null,delivery_destination:null,printed_vat_rate:null,tax_wording:null};
 let calls=0;
 const extract=createInvoiceTaxFieldExtractor({apiKey:'secret',fetchImpl:async()=>{calls++;return {ok:true,status:200,json:async()=>({choices:[{message:{content:JSON.stringify(result)}}]})};}});
 await assert.rejects(()=>extract({sourcePart:{pages:[1],text:'Actual supplier'}}),/Ungrounded seller_name quote/);
 assert.equal(calls,2);
});

test('merge preserves existing evidence and exposes contradictions',()=>{
 const existing={supplyKind:'service',seller_vat:{value:'IE4143435AH'}};
 const same=mergeInvoiceTaxContext(existing,{supplyKind:'service',seller_vat:{value:'IE VAT IE4143435AH'},buyer_vat:{value:'LU123'}});
 assert.deepEqual(same.conflicts,[]);assert.equal(same.taxContext.seller_vat,existing.seller_vat);assert.equal(same.taxContext.buyer_vat.value,'LU123');
 const conflict=mergeInvoiceTaxContext(existing,{supplyKind:'goods',seller_vat:{value:'DE123'}});
 assert.deepEqual(conflict.conflicts,['seller_vat','supplyKind']);
});
