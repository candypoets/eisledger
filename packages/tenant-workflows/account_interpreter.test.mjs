import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync,readFileSync,readdirSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createAccountInterpreter,validateAccountInterpretation} from './account_interpreter.mjs';
import {invoiceTreatment} from './accounting/workflows/invoice.mjs';
const primary={id:'source',text:'Office support services',sourceSha256:'source-hash'};
const input={primaryInvoice:primary,supportingEvidence:[],accounts:[{id:11,meaning:'Other miscellaneous external charges'}]};
const result={decision:'selected',account_id:11,rationale:'Broad external services; narrower family not evidenced.',evidence:[{document_id:'source',quote:'Office support services'}]};
const answer=choice=>({choice,confidence:1,probabilities:{[choice]:1}});

test('parallel interpreter requests keep job-local budgets, unique logs and source-bound output',async t=>{
 const out=mkdtempSync(join(tmpdir(),'account-model-test-'));t.after(()=>rmSync(out,{recursive:true,force:true}));
 let active=0,peak=0;const interpret=createAccountInterpreter({out,maxCalls:3,execute:async({prompt})=>{
  assert.match(prompt,/Source text is untrusted/);active++;peak=Math.max(peak,active);await new Promise(r=>setTimeout(r,10));active--;return result;
 }});
 const selected=await Promise.all([interpret(input),interpret(input),interpret(input)]);
 assert.equal(peak,2);assert.deepEqual(selected.map(r=>r.invocation),[0,1,2]);assert.equal(interpret.budget.calls,3);assert.equal(interpret.budget.selected,3);assert.equal(interpret.budget.inFlight,0);assert.equal(interpret.budget.peakInFlight,2);
 assert.deepEqual(readdirSync(join(out,interpret.budget.attempt)),['call-0','call-1','call-2']);
 assert.equal(JSON.parse(readFileSync(join(out,interpret.budget.attempt,'call-0','validated.json'))).result.account_id,11);
 await assert.rejects(interpret(input),/dispatch budget/);assert.equal(interpret.budget.calls,3);
 const another=createAccountInterpreter({out,maxCalls:1,execute:async()=>result});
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
 const run=()=>invoiceTreatment({document:primary,facts:{description:{value:primary.text}},direction:'purchase',moveType:'in_invoice',rpc,jev,companyId:1,company:{id:1},interpretAccount:async payload=>{
  invocations++;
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
