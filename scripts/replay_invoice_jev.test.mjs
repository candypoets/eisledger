import test from 'node:test';
import assert from 'node:assert/strict';
import {prepareInvoiceJevReplays} from './replay_invoice_jev.mjs';

test('focused replay uses exact retained input when present and deduplicates repeated invoice copies',()=>{
 const fact=value=>({value,source:{page:1,quote:value}});
 const document={kind:'invoice',complete:true,relationship:'buyer',pages:[1],facts:{partner:fact('Seller'),reference:fact('A-1')},lines:[{description:fact('Service')}],discounts:[]};
 const structures=[{documentId:'first',sourceHash:'hash',documents:[document]},{documentId:'duplicate',sourceHash:'hash',documents:[document]}];
 const catalog={company:{id:1},accounts:[],partners:[]};
 const saved={primaryInvoice:{id:'first',sourceSha256:'hash',text:'Exact saved source'},facts:document.facts,lines:[]};
 const cases=prepareInvoiceJevReplays(structures,[],catalog,{savedInputs:new Map([['hash:A-1',saved]])});
 assert.equal(cases.length,1);
 assert.equal(cases[0].input,saved);
 assert.equal(cases[0].exactSavedInput,true);
});

test('focused replay can send a structured invoice to Jev before Odoo admission',()=>{
 const fact=value=>({value,source:{page:1,quote:value}});
 const structure={kind:'invoice',complete:true,relationship:'buyer',pages:[1],facts:{partner:fact('Seller'),reference:fact('A-1')},lines:[{description:fact('Consulting')}],discounts:[]};
 const [item]=prepareInvoiceJevReplays([{documentId:'doc',sourceHash:'hash',documents:[structure]}],[],{company:{id:1},accounts:[],partners:[]});
 assert.equal(item.hasExtractedEvent,false);
 assert.equal(item.input.lines[0].description.value,'Consulting');
 assert.equal(item.input.sourcePart.pages[0],1);
 assert.match(item.input.primaryInvoice.text,/Consulting/);
});
