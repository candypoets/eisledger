import test from 'node:test';
import assert from 'node:assert/strict';
import {selectReportInputs} from './report_inputs.mjs';
import {hash} from '../workflow-runtime/registry.mjs';
const source=text=>({id:'company',text,sourceSha256:hash(text),textSha256:hash(text)});
const select=(find,extra={})=>({ask:async packet=>({answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{choice:extra[k]??find(k,packet.questions[k].criteria)}]))})});
test('annual inputs select exact evidenced staff and eligibility without calculating',async()=>{
 const r=await selectReportInputs({sources:[source('Average staff for 2025: 2.5\nEligibility for abbreviated small-entity accounts is confirmed.')],request:{values:{period_start:'2025-01-01',period_end:'2025-12-31'}},annual:true,jev:select((k,c)=>Object.keys(c).find(id=>c[id].startsWith('2.5 —')),{eligibility:'yes'})});
 assert.equal(r.values.average_staff,2.5);assert.equal(r.values.average_staff_confirmed,true);assert.equal(r.values.small_entity_confirmed,true);
 assert.equal(JSON.parse(r.values.xml_source_evidence_json)[0].sha256.length,64);
});
test('absence of payroll never implies zero staff',async()=>{
 const r=await selectReportInputs({sources:[source('No payroll documents provided')],request:{},annual:true,jev:select(()=> 'NONE')});
 assert.equal(r.reason,'average_staff_required');assert.equal(r.owner,'client');
});
test('requested abbreviated accounts alone do not establish eligibility',async()=>{
 const r=await selectReportInputs({sources:[source('Please prepare abbreviated accounts')],request:{},annual:true,current:{average_staff_confirmed:true},jev:select(()=> 'NONE')});
 assert.equal(r.reason,'annual_presentation_eligibility_required');
});
test('partial filing configuration retains supported fields and names internal missing settings',async()=>{
 const r=await selectReportInputs({sources:[source('Company matricule: 20250000000')],request:{},annual:false,jev:select((k,c)=>k==='l10n_lu_ecdf_matricule'?Object.keys(c).find(id=>c[id].startsWith('20250000000 —')):'NONE')});
 assert.equal(r.values.l10n_lu_ecdf_matricule,'20250000000');assert.equal(r.reason,'filing_configuration_required');assert.ok(r.missing.includes('l10n_lu_ecdf_interface'));assert.equal(r.owner,'internal_workflow');
});
test('conflicting identity never overwrites retained configuration',async()=>{
 const r=await selectReportInputs({sources:[source('Company matricule: 20250000000')],request:{},annual:false,current:{l10n_lu_ecdf_matricule:'20240000000'},jev:select((k,c)=>k==='l10n_lu_ecdf_matricule'?Object.keys(c).find(id=>c[id].startsWith('20250000000 —')):'NONE')});
 assert.equal(r.reason,'company_filing_identity_conflict');assert.equal(r.values,undefined);
});

test('uncertain NONE remains a missing client input, not a fabricated value or internal failure',async()=>{
 const r=await selectReportInputs({sources:[source('No annual staff figure supplied')],request:{},annual:true,jev:{ask:async p=>({answers:Object.fromEntries(Object.keys(p.questions).map(k=>[k,{choice:'NONE',confidence:.87,probabilities:{NONE:.9,AMBIGUOUS:.1}}]))})}});
 assert.equal(r.reason,'average_staff_required');assert.equal(r.owner,'client');assert.equal(r.values,undefined);
});

test('unrelated transaction numbers do not trigger annual staff interpretation',async()=>{
 const r=await selectReportInputs({sources:[source('Invoice 2025-12-08; total EUR 409.50'),source('Statement closing balance EUR 12000')],request:{values:{period_start:'2025-01-01',period_end:'2025-12-31'}},annual:true,jev:{ask:()=>assert.fail('No workforce evidence to interpret')}});
 assert.equal(r.reason,'average_staff_required');assert.equal(r.owner,'client');
});

test('large report evidence covers every byte and selects a fact in a later window',async()=>{
 const {reportEvidenceBatches}=await import('./report_evidence.mjs');
 const {extractSpans}=await import('./accounting/workflows/extraction.mjs');
 const text='Unrelated évidence. '.repeat(1500)+'\nAverage staff for 2025: 2.5\nEligibility for abbreviated small-entity accounts is confirmed.';
 const doc=source(text),batches=reportEvidenceBatches([doc],extractSpans(doc));
 assert.ok(batches.length>3);assert.equal(batches.flatMap(b=>b.sources).map(s=>s.text).join(''),text);
 let calls=0;
 const result=await selectReportInputs({sources:[doc],request:{},annual:true,jev:{ask:async p=>{
  calls++;assert.ok(Buffer.byteLength(JSON.stringify(p))<25000);
  const c=p.questions.average_staff.criteria,selected=Object.keys(c).find(k=>c[k].startsWith('2.5 —'))??'NONE';
  return {answers:{average_staff:{choice:selected,confidence:1},eligibility:{choice:selected==='NONE'?'NONE':'yes',confidence:1}}};
 }}});
 assert.equal(calls,batches.length);assert.equal(result.values.average_staff,2.5);assert.equal(result.values.small_entity_confirmed,true);
 const span=result.used[0];assert.equal(Buffer.from(text).subarray(span.startByte,span.endByte).toString(),span.text);
});

test('conflicting filing identifiers in separate batches never overwrite native company facts',async()=>{
 const docs=['20250000000','20260000000'].map((id,i)=>({...source('Company matricule: '+id+'\n'+('Background information. '.repeat(400))),id:'doc'+i}));
 const first=select((key,c)=>key==='l10n_lu_ecdf_matricule'?Object.keys(c).find(k=>/^202[56]0000000 —/.test(c[k]))??'NONE':'NONE');
 const result=await selectReportInputs({sources:docs,request:{},annual:false,current:{l10n_lu_ecdf_matricule:'20250000000'},jev:{ask:async(p,o)=>o.node==='vault.filing_identity_ownership.v1'?{answers:{l10n_lu_ecdf_matricule:{choice:'AMBIGUOUS',confidence:1}}}:first.ask(p,o)}});
 assert.equal(result.reason,'company_filing_identity_conflict');assert.equal(result.field,'l10n_lu_ecdf_matricule');assert.equal(result.values,undefined);
});

test('cross-batch counterparty VAT is resolved by ownership, never by confidence ranking',async()=>{
 const docs=[{...source('Company VAT: LU10000053\n'+'Company background. '.repeat(450)),id:'company'}, {...source('Counterparty master: customer VAT LU20000017'),id:'customers'}];
 let ownership=false;
 const result=await selectReportInputs({sources:docs,request:{},annual:false,current:{name:'Tenant'},jev:{ask:async(p,o)=>{
  if(o.node==='vault.filing_identity_ownership.v1'){
   ownership=true;assert.equal(p.state.evidence.length,2);
   return {answers:{vat:{choice:Object.keys(p.questions.vat.criteria).find(k=>p.questions.vat.criteria[k].startsWith('LU10000053 —')),confidence:1}}};
  }
  return {answers:Object.fromEntries(Object.entries(p.questions).map(([k,q])=>[k,{choice:k==='vat'?Object.keys(q.criteria).find(id=>/^LU\d+ —/.test(q.criteria[id]))??'NONE':'NONE',confidence:1}]))};
 }}});
 assert.equal(ownership,true);assert.equal(result.values.vat,'LU10000053');assert.equal(result.reason,'filing_configuration_required');
});
