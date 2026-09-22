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
