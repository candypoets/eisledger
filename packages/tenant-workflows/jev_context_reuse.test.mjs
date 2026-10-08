import test from 'node:test';
import assert from 'node:assert/strict';
import {reuseJobContext} from './jev_context_reuse.mjs';
import {selectInvoiceContext} from './accounting/workflows/invoice_context.mjs';

test('actual invoice context selector shares concurrent identical packets only within its job',async()=>{
 let calls=0,release;const gate=new Promise(r=>release=r),audit=[];
 const create=()=>reuseJobContext(async()=>{calls++;await gate;return {answers:{support:{choice:'include'}}};},{onReuse:r=>audit.push(r)});
 const first=create(),document={id:'invoice',text:'invoice'},company={name:'A'},candidates=[{id:'support',text:'contract'}];
 const a=selectInvoiceContext({document,company,candidates,jev:first}),b=selectInvoiceContext({document,company,candidates,jev:first});
 release();assert.deepEqual(await a,await b);assert.equal(calls,1);assert.equal(audit.length,1);
 await selectInvoiceContext({document,company:{name:'B'},candidates,jev:first});assert.equal(calls,2);
 await selectInvoiceContext({document,company,candidates:[{...candidates[0],text:'corrected contract'}],jev:first});assert.equal(calls,3);
 await selectInvoiceContext({document,company,candidates,jev:create()});assert.equal(calls,4);
});

test('failures are retryable; answers are detached; accounting decisions remain uncached',async()=>{
 let calls=0;const job=reuseJobContext(async()=>{if(++calls===1)throw Error('transient');return {answers:{role:{choice:'include'}}};});
 const packet={state:{text:'source'},questions:{role:{type:'choice',criteria:{include:'Include'}}}},options={node:'pos_context_roles'};
 await assert.rejects(job.ask(packet,options),/transient/);const answer=await job.ask(packet,options);answer.answers.role.choice='changed';
 assert.equal((await job.ask(packet,options)).answers.role.choice,'include');assert.equal(calls,2);
 await job.ask(packet,{node:'invoice_account_and_tax'});await job.ask(packet,{node:'invoice_account_and_tax'});assert.equal(calls,4);
 // Non-JSON packets reach the underlying validator rather than aliasing a valid packet.
 await job.ask({...packet,extra:undefined},options);assert.equal(calls,5);
});

test('context cache is bounded and preserves independent request concurrency',async()=>{
 let calls=0,active=0,peak=0;const job=reuseJobContext(async()=>{calls++;peak=Math.max(peak,++active);await new Promise(r=>setImmediate(r));active--;return {answers:{}};},{maxEntries:2});
 await Promise.all([0,1,2].map(i=>job.ask({state:{i}},{node:'pos_context_roles'})));assert.equal(peak,3);assert.equal(job.stats.evictions,1);
 await job.ask({state:{i:0}},{node:'pos_context_roles'});assert.equal(calls,4);
});

test('payroll reuses exact source selection while changed evidence and native matching remain fresh',async()=>{
 let calls=0;const job=reuseJobContext(async()=>{calls++;return {answers:{employee_name:{choice:'source'}}};});
 const packet={state:{task:{kind:'source_input_selection'},documents:[{id:'employee-A',text:'Alice',sourceSha256:'a'}]},questions:{employee_name:{criteria:{source:'Alice'}}}};
 await Promise.all([job.ask(packet,{node:'employee_identity'}),job.ask(packet,{node:'employee_identity'})]);
 assert.equal(calls,1);
 await job.ask({...packet,state:{...packet.state,documents:[{id:'employee-B',text:'Marc',sourceSha256:'b'}]}},{node:'employee_identity'});assert.equal(calls,2);
 await job.ask(packet,{node:'match:employee'});await job.ask(packet,{node:'match:employee'});assert.equal(calls,4);
 await job.ask({...packet,state:{task:{kind:'native_match'}}},{node:'employee_identity'});
 await job.ask({...packet,state:{task:{kind:'native_match'}}},{node:'employee_identity'});assert.equal(calls,6);
});

test('actual filing-input selection reuses identical evidence but rechecks changed native values',async()=>{
 const {selectReportInputs}=await import('./report_inputs.mjs');let calls=0;
 const jev=reuseJobContext(async packet=>{calls++;return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{choice:'NONE',confidence:1}]))};});
 const input={sources:[{id:'company',text:'Company information',sourceSha256:'source',textSha256:'text'}],request:{kind:'vat'},current:{},jev};
 const first=await selectReportInputs(input),second=await selectReportInputs(input);
 assert.deepEqual(first,second);assert.equal(calls,1);
 await selectReportInputs({...input,current:{l10n_lu_ecdf_matricule:'20250000000'}});assert.equal(calls,2);
});

test('current company filing identity is shared across report periods; annual evidence remains period-specific',async()=>{
 const {selectReportInputs}=await import('./report_inputs.mjs');let calls=0;
 const jev=reuseJobContext(async packet=>{calls++;return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{choice:'NONE',confidence:1}]))};});
 const input={sources:[{id:'company',text:'Company information',sourceSha256:'source',textSha256:'text'}],current:{name:'Tenant'},annual:false,jev};
 await selectReportInputs({...input,request:{kind:'vat',values:{period_start:'2025-01-01',period_end:'2025-01-31'}}});
 await selectReportInputs({...input,request:{kind:'vat',values:{period_start:'2025-02-01',period_end:'2025-02-28'}}});
 await selectReportInputs({...input,request:{kind:'year_end',values:{period_start:'2025-01-01',period_end:'2025-12-31'}}});
 assert.equal(calls,1);
 await selectReportInputs({...input,current:{name:'Tenant',vat:'LU12345678'},request:{kind:'vat'}});assert.equal(calls,2);
 for(const year of ['2024','2025'])await selectReportInputs({...input,sources:[{...input.sources[0],text:'Average staff for 2024: 1; average staff for 2025: 2'}],annual:true,request:{values:{period_start:year+'-01-01',period_end:year+'-12-31'}}});
 assert.equal(calls,4,'annual staff and eligibility must retain period context');
});

test('tenant-local persisted pure decisions survive runner restarts and changed facts invalidate them',async()=>{
 const {mkdtempSync,rmSync}=await import('node:fs');const {tmpdir}=await import('node:os');const {join}=await import('node:path');
 const directory=mkdtempSync(join(tmpdir(),'context-cache-'));let calls=0;
 const create=()=>reuseJobContext(async()=>{calls++;return {answers:{balance:{choice:'source'}}};},{cacheDirectory:directory});
 const packet={state:{text:'opening and closing balances',company:{name:'A'}},questions:{balance:{}}};
 try{
  await create().ask(packet,{node:'bank_statement_source_balances'});
  const restarted=create();assert.equal((await restarted.ask(packet,{node:'bank_statement_source_balances'})).answers.balance.choice,'source');
  assert.equal(calls,1);assert.equal(restarted.stats.hits,1);
  await create().ask({...packet,state:{...packet.state,company:{name:'B'}}},{node:'bank_statement_source_balances'});assert.equal(calls,2);
  await create().ask(packet,{node:'invoice.tax.selection.v1'});await create().ask(packet,{node:'invoice.tax.selection.v1'});assert.equal(calls,4);
 }finally{rmSync(directory,{recursive:true,force:true});}
});

test('classifier facts retain values, quotations and uncertainty without repeated extraction fingerprints',async()=>{
 const {projectDecisionFacts}=await import('./jev_context_reuse.mjs');
 const source={doc:'doc',evidenceKind:'model_structured_extraction',imageSha256:'image',sourceSha256:'hash',field:'currency',page:2,quote:'Currency not printed',normalizationReason:'inferred from supplier'};
 const original={invoice:{sourceSha256:'hash',facts:{currency:{value:'PHP',source},tax:{value:null,source}}},company:{source:'verified_odoo_context'}};
 const wire=projectDecisionFacts(original);
 assert.equal(wire.invoice.sourceSha256,'hash');assert.equal(wire.invoice.facts.currency.value,'PHP');
 assert.equal(wire.invoice.facts.currency.source.quote,source.quote);
 assert.equal(wire.invoice.facts.currency.source.normalizationReason,source.normalizationReason);
 assert.equal(wire.invoice.facts.tax.value,null);assert.equal(wire.company.source,'verified_odoo_context');
 assert.equal(wire.invoice.facts.currency.source.imageSha256,undefined);
 assert.equal(original.invoice.facts.currency.source.imageSha256,'image');
});
