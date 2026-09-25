import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createInvoiceTaxInterpreter,validateInvoiceTaxes} from './invoice_tax_interpreter.mjs';

const input={primaryInvoice:{id:'invoice',text:'Invoice: goods 100, service 50, discount 10'},supportingEvidence:[],lines:[{line_index:0,description:{value:'goods'}},{line_index:1,description:{value:'service'}},{line_index:2,description:{value:'discount'}}],taxes:[{id:19},{id:20}],repartitions:[],tags:[],fiscalPositions:[],fiscalMappings:[]};
const choice=(line_index,tax_id)=>({line_index,decision:'selected',tax_id,rationale:'Supported by source and native configuration',evidence:[{document_id:'invoice',passage_id:'d0_p0'}],blocker:null});
test('one invoice tax call returns source-cited choices for every line',async()=>{
 const out=mkdtempSync(join(tmpdir(),'invoice-tax-test-'));let calls=0;
 try{
  const interpret=createInvoiceTaxInterpreter({out,execute:async({input:wire})=>{calls++;assert.equal(wire.lines.length,3);assert.equal(wire.taxes.length,2);return {lines:[choice(2,19),choice(0,19),choice(1,20)]};}});
  const lines=await interpret(input);assert.equal(calls,1);assert.deepEqual(lines.map(row=>row.tax_id),[19,20,19]);assert.equal(lines[0].evidence[0].quote,input.primaryInvoice.text);
 }finally{rmSync(out,{recursive:true,force:true});}
});
test('invoice tax selection rejects omitted, duplicated and foreign line choices',()=>{
 assert.throws(()=>validateInvoiceTaxes({lines:[choice(0,19)]},input),/omitted/);
 assert.throws(()=>validateInvoiceTaxes({lines:[choice(0,19),choice(0,19),choice(2,19)]},input),/duplicated/);
 assert.throws(()=>validateInvoiceTaxes({lines:[choice(0,19),choice(1,999),choice(2,19)]},input),/native candidate/);
});
