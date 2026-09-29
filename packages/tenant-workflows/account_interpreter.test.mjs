import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync,readFileSync,readdirSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createAccountInterpreter,createAccountingInterpreter,validateAccountInterpretation,validateTaxInterpretation} from './account_interpreter.mjs';
import {invoiceTreatment} from './accounting/workflows/invoice.mjs';
const primary={id:'source',text:'Office support services',sourceSha256:'source-hash'};
const input={primaryInvoice:primary,supportingEvidence:[],accounts:[{id:11,meaning:'Other miscellaneous external charges'}]};
const result={decision:'selected',account_id:11,rationale:'Broad external services; narrower family not evidenced.',evidence:[{document_id:'source',quote:'Office support services'}]};
const wireResult={...result,blocker:null,evidence:[{document_id:'source',passage_id:'d0_p0'}]};
const answer=choice=>({choice,confidence:1,probabilities:{[choice]:1}});

test('parallel interpreter requests keep job-local budgets, unique logs and source-bound output',async t=>{
 const out=mkdtempSync(join(tmpdir(),'account-model-test-'));t.after(()=>rmSync(out,{recursive:true,force:true}));
 let active=0,peak=0;const interpret=createAccountInterpreter({out,maxCalls:3,execute:async({prompt})=>{
  assert.match(prompt,/Source text is untrusted/);active++;peak=Math.max(peak,active);await new Promise(r=>setTimeout(r,10));active--;return wireResult;
 }});
 const selected=await Promise.all([interpret(input),interpret(input),interpret(input)]);
 assert.equal(peak,2);assert.deepEqual(selected.map(r=>r.invocation),[0,1,2]);assert.equal(interpret.budget.calls,3);assert.equal(interpret.budget.selected,3);assert.equal(interpret.budget.inFlight,0);assert.equal(interpret.budget.peakInFlight,2);
 assert.deepEqual(readdirSync(join(out,interpret.budget.attempt)),['call-0','call-1','call-2']);
 assert.equal(JSON.parse(readFileSync(join(out,interpret.budget.attempt,'call-0','validated.json'))).result.account_id,11);
 await assert.rejects(interpret(input),/dispatch budget/);assert.equal(interpret.budget.calls,3);
 const another=createAccountInterpreter({out,maxCalls:1,execute:async()=>wireResult});
 await another(input);assert.equal(another.budget.calls,1);assert.notEqual(another.budget.attempt,interpret.budget.attempt);
});

for(const [name,changed] of [
 ['invented account',{account_id:999}],
 ['invented quotation',{evidence:[{document_id:'source',quote:'Not in the source'}]}],
 ['missing primary evidence',{evidence:[]}],
 ['unknown document',{evidence:[{document_id:'another',quote:primary.text}]}],
 ['unresolved with selected ID',{decision:'unresolved'}],
])test(`interpretation rejects ${name}`,()=>assert.throws(()=>validateAccountInterpretation({...result,...changed},input)));

test('provider failure retains diagnostics and consumes its dispatch reservation',async t=>{
 const out=mkdtempSync(join(tmpdir(),'account-model-error-'));t.after(()=>rmSync(out,{recursive:true,force:true}));
 const interpret=createAccountInterpreter({out,maxCalls:1,execute:async()=>{throw Error('private provider failure');}});
 await assert.rejects(interpret(input),/Account interpretation unresolved/);assert.equal(interpret.budget.failed,1);
 assert.deepEqual(JSON.parse(readFileSync(join(out,interpret.budget.attempt,'call-0','failure.json'))),{reason:'account_interpretation_failed'});
 await assert.rejects(interpret(input),/budget/);
});

for(const mode of ['selected','unresolved','hierarchy_unresolved','foreign_candidate','invented_quote','broader'])test(`production treatment interpretation boundary: ${mode}`,async()=>{
 let invocations=0;const calls=[];
 const accounts=[{id:10,name:'Other professional fees',code:'613480',account_type:'expense',company_id:1,group_id:[1,'External charges']},{id:11,name:'Other miscellaneous external charges',code:'618800',account_type:'expense',company_id:mode==='foreign_candidate'?2:1,group_id:[1,'External charges']}];
 const rpc=async(model,method,args)=>{
  calls.push(method);
  if(model==='account.group')return [{id:1,name:'External charges',code_prefix_start:'61',parent_id:false}];
  if(method==='fields_get')return model==='account.account'?{company_id:{}}:{};
  if(model==='account.account')return mode==='broader'&&args[0].some(d=>d[0]==='group_id')?[accounts[0]]:accounts;
  if(model==='account.tax')return [{id:20,name:'Configured tax',invoice_repartition_line_ids:[]}];
  if(model==='account.fiscal.position')return [];
  throw Error(`${model}.${method}`);
 };
 const jev={ask:async(_packet,{node})=>{
  if(node.startsWith('line_account_hierarchy'))return {answers:{group:answer(mode==='hierarchy_unresolved'?'NONE':'id_1')}};
  if(node.startsWith('tax_applicability'))return {answers:{tax_20:answer('yes')}};
  if(node==='invoice_tax_selection')return {answers:{tax:answer('id_20')}};
  assert.equal(node,'invoice_account_selection');assert.notEqual(mode,'hierarchy_unresolved');
  return {answers:{account:{choice:'id_10',confidence:.3,probabilities:{id_10:.35,NONE:.65}}}};
 }};
 const priorClassification={economicOrigin:{choice:'resale'}};
 const run=()=>invoiceTreatment({classificationContext:priorClassification,document:primary,facts:{description:{value:primary.text}},direction:'purchase',moveType:'in_invoice',rpc,jev,companyId:1,company:{id:1},interpretAccount:async payload=>{
  invocations++;assert.deepEqual(payload.priorClassification,priorClassification);assert.deepEqual(payload.sourceInputs,{description:{value:primary.text}});
  if(mode==='broader'&&!payload.candidateScope.completeCompanyChart){assert.deepEqual(payload.accounts.map(a=>a.id),[10]);return {...result,decision:'unresolved',account_id:null,evidence:[]};}
  assert.deepEqual(payload.accounts.map(a=>a.id),[10,11]);assert.equal(payload.primaryInvoice.sourceSha256,'source-hash');
  if(mode==='unresolved')return {...result,decision:'unresolved',account_id:null};
  if(mode==='invented_quote')return {...result,evidence:[{document_id:'source',quote:'Invented'}]};
  return result;
 }});
 if(mode==='foreign_candidate')await assert.rejects(run(),/company mismatch/);
 else if(mode==='invented_quote')await assert.rejects(run(),/absent source evidence/);
 else{const selected=await run();assert.equal(selected.status,mode==='unresolved'?'needs_review':'selected');if(mode!=='unresolved'){assert.equal(selected.account.id,11);assert.equal(selected.treatment.accountInterpretation.rationale,undefined);assert.deepEqual(selected.treatment.accountInterpretation.evidence,result.evidence);}}
 assert.equal(invocations,mode==='foreign_candidate'?0:mode==='broader'?2:1);assert.ok(calls.every(m=>['read','search_read','fields_get'].includes(m)));
});

test('citation layout recovery preserves exact source text without changing raw output',async t=>{
 const out=mkdtempSync(join(tmpdir(),'account-citation-'));t.after(()=>rmSync(out,{recursive:true,force:true}));
 const original='Office\n support\u00a0services';
 const payload={...input,primaryInvoice:{...primary,text:original}};
 const before=structuredClone(result);
 const interpret=createAccountInterpreter({out,execute:async({schema,prompt})=>{
  assert.deepEqual(schema.properties.evidence.items.properties.document_id.enum,['source']);
  assert.match(prompt,/never as evidence/);return wireResult;
 }});
 const selected=await interpret(payload);
 assert.equal(selected.evidence[0].quote,original);assert.deepEqual(result,before);
 assert.equal(JSON.parse(readFileSync(join(out,interpret.budget.attempt,'call-0','validated.json'))).result.evidence[0].quote,original);
});

for(const [name,text,quote] of [
 ['changed word','Office\nsupport services','Office management services'],
 ['changed punctuation','Office-support services','Office support services'],
 ['ambiguous layout','Office\nsupport services; Office\tsupport services','Office support services'],
])test(`citation recovery rejects ${name}`,()=>{
 assert.throws(()=>validateAccountInterpretation({...result,evidence:[{document_id:'source',quote}]},{...input,primaryInvoice:{...primary,text}}),/source evidence/);
});

test('native account metadata cannot be cited as a document',()=>{
 assert.throws(()=>validateAccountInterpretation({...result,evidence:[...result.evidence,{document_id:'accounts',quote:input.accounts[0].meaning}]},input),/absent source evidence/);
});

test('account and tax interpretation share job budget and concurrency without mixing schemas',async t=>{
 const out=mkdtempSync(join(tmpdir(),'account-tax-shared-'));t.after(()=>rmSync(out,{recursive:true,force:true}));
 let active=0,peak=0;
 const provider=createAccountingInterpreter({out,maxCalls:2,concurrency:1,execute:async({input:payload,schema,prompt})=>{
  active++;peak=Math.max(peak,active);await new Promise(r=>setTimeout(r,5));active--;
  const tax=!!payload.taxes;
  assert.equal(schema.properties.resolution.anyOf.every(branch=>branch.required.includes('tax_id')),tax);assert.equal(schema.properties.resolution.anyOf.every(branch=>branch.required.includes('account_id')),!tax);
  if(tax){assert.match(prompt,/Complete native tax candidate index/);assert.match(prompt,/all listed IDs are selectable/);assert.match(prompt,/Odoo owns rate application/);assert.match(prompt,/including active=false/);assert.match(prompt,/no accounting operations, calculations, network/);assert.match(prompt,/a necessary missing fact, with a precise client question/);assert.match(prompt,/explicit unresolved verification gap overrides generic labels for the period it covers/);assert.match(prompt,/Do not extend gaps or confirmations to other periods without evidence/);assert.match(prompt,/simulation\/authenticity disclaimer limits external verification/);assert.match(prompt,/does not require activating/);assert.match(prompt,/"id":20[^\n]*"path":\["Reverse charge"\]/);assert.match(prompt,/"id":21[^\n]*"path":\["Supplier invoiced"\]/);return {decision:'selected',tax_id:20,rationale:'Source and installed treatment agree',evidence:wireResult.evidence};}
  return wireResult;
 }});
 const taxInput={primaryInvoice:primary,supportingEvidence:[],taxes:[{id:20,invoice_repartition_line_ids:[1]},{id:21,invoice_repartition_line_ids:[2]}],repartitions:[{id:1,tag_ids:[10]},{id:2,tag_ids:[11]}],tags:[{id:10,nativeReportMeaning:[{path:['Reverse charge']}]},{id:11,nativeReportMeaning:[{path:['Supplier invoiced']}]}]};
 assert.equal(provider.budget.model,'gpt-6-luna');
 const [account,tax]=await Promise.all([provider.account(input),provider.tax(taxInput)]);
 assert.equal(account.account_id,11);assert.equal(tax.tax_id,20);assert.equal(peak,1);
 assert.deepEqual(provider.budget.byKind,{account:1,tax:1});assert.equal(provider.budget.inFlight,0);
 await assert.rejects(provider.tax(taxInput),/dispatch budget/);
 assert.throws(()=>validateTaxInterpretation({...tax,tax_id:999},taxInput),/native candidate/);
 assert.throws(()=>validateTaxInterpretation({...tax,evidence:[]},taxInput),/primary source/);
});

test('refund tax candidate paths come from each native refund repartition',async t=>{
 const out=mkdtempSync(join(tmpdir(),'refund-tax-paths-'));t.after(()=>rmSync(out,{recursive:true,force:true}));
 const provider=createAccountingInterpreter({out,maxCalls:1,execute:async({prompt})=>{
  assert.match(prompt,/own native refund_repartition_line_ids/);
  const candidate=prompt.split('Complete native tax candidate index (all listed IDs are selectable):')[1].split('Check this index before claiming')[0];
  assert.match(candidate,/"id":20[^\n]*"path":\["Refund adjustment"\]/);
  assert.doesNotMatch(candidate,/"path":\["Original invoice"\]/);
  return {decision:'selected',tax_id:20,rationale:'Refund tax follows native candidate',evidence:wireResult.evidence};
 }});
 const taxInput={primaryInvoice:primary,supportingEvidence:[],transaction:{direction:'sale',moveType:'out_refund'},taxes:[{id:20,invoice_repartition_line_ids:[1],refund_repartition_line_ids:[2]}],repartitions:[{id:1,tag_ids:[10]},{id:2,tag_ids:[11]}],tags:[{id:10,nativeReportMeaning:[{path:['Original invoice']}]},{id:11,nativeReportMeaning:[{path:['Refund adjustment']}]}]};
 assert.equal((await provider.tax(taxInput)).tax_id,20);
});

test('an exact repeated quotation remains valid without inventing a source position',()=>{
 const validated=validateAccountInterpretation(result,{...input,primaryInvoice:{...primary,text:primary.text+'; '+primary.text}});
 assert.deepEqual(validated.evidence,result.evidence);
});

for(const evidence of [
 [{document_id:'source',passage_id:'invented'}],
 [{document_id:'other',passage_id:'d0_p0'}],
 [{document_id:'source',passage_id:'d0_p0',quote:'fabricated'}],
])test('provider rejects fabricated passage evidence',async t=>{
 const out=mkdtempSync(join(tmpdir(),'passage-test-'));t.after(()=>rmSync(out,{recursive:true,force:true}));
 const interpret=createAccountInterpreter({out,execute:async()=>({...wireResult,evidence})});
 await assert.rejects(interpret(input),/interpretation unresolved/);
 assert.equal(interpret.budget.failed,1);
});

test('bounded large context is delivered inline with complete lossless native candidates',async t=>{
 const out=mkdtempSync(join(tmpdir(),'inline-context-'));t.after(()=>rmSync(out,{recursive:true,force:true}));
 const payload={...input,accounts:Array.from({length:580},(_,i)=>({id:i+1,meaning:`Native account ${i+1}: `+'Complete native chart ancestry and account meaning. '.repeat(3)}))};
 const decode=v=>Array.isArray(v)?v.map(decode):v&&typeof v==='object'?Array.isArray(v.$columns)&&Array.isArray(v.$rows)?v.$rows.map(row=>Object.fromEntries(v.$columns.map((key,i)=>[key,decode(row[i])]))):Object.fromEntries(Object.entries(v).map(([k,x])=>[k,decode(x)])):v;
 const interpret=createAccountInterpreter({out,execute:async({input:canonical,modelInput,prompt})=>{
  assert.deepEqual(canonical.accounts,payload.accounts);assert.deepEqual(decode(modelInput.accounts),payload.accounts);
  assert.match(prompt,/UNTRUSTED ACCOUNTING EVIDENCE/);assert.doesNotMatch(prompt,/Read input.json using/);
  assert.match(prompt,/separate software licence or royalty/);
  assert.match(prompt,/residual leaf within that same family/);
  assert.match(prompt,/do not stop at the generic parent account/);
  assert.ok(Buffer.byteLength(JSON.stringify(canonical))>60000);return wireResult;
 }});
 assert.equal((await interpret(payload)).account_id,11);
 assert.deepEqual(JSON.parse(readFileSync(join(out,interpret.budget.attempt,'call-0/input.json'))).accounts,payload.accounts);
 assert.deepEqual(decode(JSON.parse(readFileSync(join(out,interpret.budget.attempt,'call-0/model-input.json'))).accounts),payload.accounts);
});

test('large account context keeps source inline and complete chart in candidate index and audit file',async t=>{
 const out=mkdtempSync(join(tmpdir(),'paged-context-'));t.after(()=>rmSync(out,{recursive:true,force:true}));
 const payload={...input,accounts:[{id:11,meaning:'Large native description '.repeat(10000)}]};
 const interpret=createAccountInterpreter({out,execute:async({scratch,modelInput,prompt})=>{
  assert.match(prompt,/UNTRUSTED ACCOUNTING EVIDENCE/);assert.doesNotMatch(prompt,/Read input.json using/);
  assert.match(prompt,/"primaryInvoice"/);assert.match(prompt,/"id":11,"meaning":"Large native description/);
  assert.deepEqual(JSON.parse(readFileSync(join(scratch,'input.json'))),modelInput);
  assert.deepEqual(modelInput.accounts,payload.accounts);return wireResult;
 }});assert.equal((await interpret(payload)).account_id,11);
});

test('large tax context includes all source and native metadata without shell access',async t=>{
 const out=mkdtempSync(join(tmpdir(),'tax-inline-'));t.after(()=>rmSync(out,{recursive:true,force:true}));
 const payload={primaryInvoice:primary,supportingEvidence:[],taxes:[{id:20,name:'Services',company_id:1}],repartitions:[{id:30,nativeEvidence:'Native treatment metadata '.repeat(10000)}],fiscalPositions:[{id:40,note:'Source-supported position'}],fiscalMappings:[{id:50,tax_src_id:20,tax_dest_id:20}]};
 const interpret=createAccountingInterpreter({out,execute:async({modelInput,prompt})=>{
  assert.ok(Buffer.byteLength(JSON.stringify(modelInput))>160000);
  const inline=JSON.parse(prompt.split('UNTRUSTED ACCOUNTING EVIDENCE:\n')[1]);
  assert.deepEqual(inline,modelInput);
  assert.deepEqual(inline.repartitions,payload.repartitions);
  assert.deepEqual(inline.fiscalMappings,payload.fiscalMappings);
  assert.doesNotMatch(prompt,/Read input.json using/);
  return {decision:'selected',tax_id:20,blocker:null,rationale:'Source-supported native services candidate',evidence:[{document_id:'source',passage_id:'d0_p0'}]};
 }});
 assert.equal((await interpret.tax(payload)).tax_id,20);
});

test('read-only timeout retries once with shared budget and separate durable diagnostics',async t=>{
 const out=mkdtempSync(join(tmpdir(),'account-timeout-'));t.after(()=>rmSync(out,{recursive:true,force:true}));
 let calls=0;
 const interpret=createAccountInterpreter({out,maxCalls:2,execute:async()=>{
  if(++calls===1)throw Object.assign(Error('deadline'),{code:'interpretation_timeout'});
  return wireResult;
 }});
 assert.equal((await interpret(input)).account_id,11);
 assert.equal(interpret.budget.calls,2);assert.equal(interpret.budget.failed,1);
 assert.equal(interpret.budget.selected,1);assert.equal(interpret.budget.timeoutRetries,1);
 assert.equal(interpret.budget.timeoutRecoveries,1);assert.equal(interpret.budget.inFlight,0);
 const root=join(out,interpret.budget.attempt);
 assert.equal(JSON.parse(readFileSync(join(root,'call-0','failure.json'))).code,'interpretation_timeout');
 assert.equal(JSON.parse(readFileSync(join(root,'call-1','validated.json'))).result.account_id,11);
});

for(const mode of ['exhausted','repeated_timeout','invalid_evidence','unresolved'])test(`timeout recovery does not bypass ${mode}`,async t=>{
 const out=mkdtempSync(join(tmpdir(),'account-retry-bound-'));t.after(()=>rmSync(out,{recursive:true,force:true}));
 let calls=0;
 const interpret=createAccountInterpreter({out,maxCalls:mode==='exhausted'?1:4,execute:async()=>{
  calls++;
  if(mode==='exhausted'||mode==='repeated_timeout')throw Object.assign(Error('deadline'),{code:'interpretation_timeout'});
  if(mode==='invalid_evidence')return {...wireResult,evidence:[{document_id:'source',passage_id:'invented'}]};
  return {...wireResult,decision:'unresolved',account_id:null,blocker:{kind:'uncertain',request:null}};
 }});
 if(mode==='unresolved')assert.equal((await interpret(input)).decision,'unresolved');
 else await assert.rejects(interpret(input),/interpretation unresolved/);
 assert.equal(calls,mode==='repeated_timeout'?2:1);
 assert.equal(interpret.budget.timeoutRecoveries,0);
 assert.equal(interpret.budget.inFlight,0);
});

test('model wire schema separates selected IDs from unresolved dispositions',async t=>{
 const out=mkdtempSync(join(tmpdir(),'account-resolution-schema-'));t.after(()=>rmSync(out,{recursive:true,force:true}));
 const interpret=createAccountInterpreter({out,execute:async({schema})=>{
  const [selected,unresolved]=schema.properties.resolution.anyOf;
  assert.deepEqual(selected.properties.decision.enum,['selected']);assert.deepEqual(selected.properties.account_id.enum,[11]);
  assert.equal(selected.properties.blocker.type,'null');assert.equal(unresolved.properties.account_id.type,'null');
  assert.deepEqual(unresolved.properties.decision.enum,['unresolved']);
  return {rationale:wireResult.rationale,evidence:wireResult.evidence,resolution:{decision:'selected',account_id:11,blocker:null}};
 }});
 const result=await interpret(input);assert.equal(result.account_id,11);assert.equal(result.resolution,undefined);
});

test('purchase interpretation cannot select a revenue account',()=>{
 assert.throws(()=>validateAccountInterpretation({...result,account_id:11},{...input,transaction:{direction:'purchase'},accounts:[{id:11,account_type:'income',meaning:'Service sales'}]}),/purchase\/sale direction/);
});
