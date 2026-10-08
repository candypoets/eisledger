import test from 'node:test';
import assert from 'node:assert/strict';
import {recoveryPage,expandRecoveryAssessment,recoveryContext,genericRecoveryContext,recoveryBriefing} from './recovery_context.mjs';
import {validateInvoiceAssessment} from './invoice_assessment_interpreter.mjs';
const input={company:{name:'Example'},transaction:{direction:'purchase'},facts:{},taxContext:{},
 primaryInvoice:{id:'invoice',text:'Company consulting work\nConsulting A\nConsulting B'},supportingEvidence:[],
 partners:[{id:3,name:'Supplier'}],accounts:[{id:7,code:'613200',name:'IT services',account_type:'expense'}],
 taxes:[{id:9,name:'17%',amount:17,type_tax_use:'purchase'}],repartitions:[],tags:[],
 lines:[0,1].map(i=>({line_index:i,description:{value:`Consulting ${i?'B':'A'}`,source:{quote:`Consulting ${i?'B':'A'}`}}}))};
test('review briefing bundles case facts, deduplicates shared evidence and links large fields',()=>{
 const sources=[{document_id:'same',source_hash:'hash',text:'Printed invoice date and client identity'}];
 const events=[{id:'first',kind:'document.period_required',content:{date:'2026-05-01'},detail:{owner:'internal_workflow'}},
  {id:'second',kind:'invoice.extracted',content:{large:'x'.repeat(5000)},detail:{owner:'client',request:'Currency?'}}];
 const rows=recoveryBriefing(events.map((event,i)=>({event,key:String(i),context:genericRecoveryContext({event,sources})})));
 assert.equal(rows.filter(r=>r.type==='source').length,1);
 assert.deepEqual(rows[0].content,[{date:'2026-05-01'}]);
 assert.deepEqual(rows[1].content.reader,{key:'1',section:'content',offset:0});
 assert.equal(rows[1].diagnostics[0].request,'Currency?');
});
function assessment(){return {company_relationship:{status:'supported',rationale:'Client company obligation',request:null,evidence:[{document_id:'invoice',passage_id:'d0_p0'}]},tenant_identity:null,
 partner:{choice:3,rationale:'Invoice supplier',evidence:[{document_id:'invoice',passage_id:'d0_p0'}]},
 lines:[{line_indices:[1],decision:'selected',account_id:7,tax_id:9,tax_disposition:'native',discount_scope:null,adjusts_line_index:null,link_quote:null,rationale:'Consulting',evidence:[{document_id:'invoice',passage_id:'d0_p0'}],blocker:null}]};}
test('compact recovery retains supported decisions, expands groups and passes original validation',()=>{
 const context=recoveryContext({event:{id:'event',detail:{diagnostic:{unresolved:[{line_index:0,status:'selected',account_id:7,tax_id:9,tax_disposition:'native',account:{decisions:{huge:'must not propagate'}}}]}}},input});
 assert.equal(context.retained.length,1);
 assert.equal(JSON.stringify(context.summary).includes('must not propagate'),false);
 const result=expandRecoveryAssessment(assessment(),context);
 assert.deepEqual(result.lines[0],context.retained[0]);
 assert.equal(validateInvoiceAssessment(result,input).lines.length,2);
 const grouped=assessment();grouped.lines[0].line_indices=[0,1];
 assert.equal(validateInvoiceAssessment(expandRecoveryAssessment(grouped,context),input).lines.length,2);
});
test('grouped recovery rejects omitted, repeated, out-of-range and unsupported decisions',()=>{
 const context=recoveryContext({event:{id:'event'},input});
 assert.throws(()=>expandRecoveryAssessment(assessment(),context),/omitted/);
 for(const indices of [[0,0],[0,2],[]]){
  const result=assessment();result.lines[0].line_indices=indices;
  assert.throws(()=>expandRecoveryAssessment(result,context),/overlaps|invalid|empty/);
 }
 const invalid=assessment();invalid.lines[0].line_indices=[0,1];invalid.lines[0].tax_id=100;
 assert.throws(()=>validateInvoiceAssessment(expandRecoveryAssessment(invalid,context),input),/native treatment/);
});
test('reader bounds bytes and losslessly pages all native choices, including multibyte text',()=>{
 const records=Array.from({length:418},(_,id)=>({id,label:'é'.repeat(100)}));
 const seen=[];let offset=0;
 do{const page=recoveryPage(records,{offset,limit:1000});assert.ok(Buffer.byteLength(JSON.stringify(page))<=1000);seen.push(...page.rows);offset=page.next;}while(offset!==null);
 assert.deepEqual(seen,records);
 assert.throws(()=>recoveryPage([{text:'x'.repeat(20000)}]),/record exceeds/);
 assert.throws(()=>recoveryPage(records,{offset:-1}),/offset/);
});
test('ownership clarification survives without fabricated line decisions',()=>{
 const context=recoveryContext({event:{id:'event'},input});
 const result=assessment();result.company_relationship={status:'conflicting',rationale:'Invoice buyer differs from the tenant',request:'Why does this invoice belong to Example?',evidence:[{document_id:'invoice',passage_id:'d0_p0'}]};result.lines=[];
 const expanded=expandRecoveryAssessment(result,context);
 const validated=validateInvoiceAssessment(expanded,input);
 assert.equal(validated.companyRelationship.request,result.company_relationship.request);
 assert.deepEqual(validated.lines,[]);
 result.company_relationship.evidence=[];
 assert.throws(()=>validateInvoiceAssessment(result,input),/primary source evidence/);
});
