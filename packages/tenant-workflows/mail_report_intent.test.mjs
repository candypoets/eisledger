import test from 'node:test';
import assert from 'node:assert/strict';
import {resolveReportIntent} from './mail_report_intent.mjs';
test('report intent separates conditional applicability from an explicit preparation request',async()=>{
 const decisions={tvaPreparation:null,yearEndPreparation:true,financialReports:false};
 const result=await resolveReportIntent({decisions,message:{body:'Prepare applicable VAT returns for review. Do not submit.'},company:{name:'Test'},ask:async packet=>{
  assert.deepEqual(Object.keys(packet.questions),['tvaPreparation']);assert.match(packet.questions.tvaPreparation.instructions,/applicability/);
  return {answers:{tvaPreparation:{choice:'requested',confidence:.99,probabilities:{requested:.99}}}};
 }});
 assert.equal(result.tvaPreparation,true);assert.equal(decisions.tvaPreparation,null);
});
test('report intent preserves uncertainty and does not reask known decisions',async()=>{
 const ask=()=>assert.fail('unnecessary request');assert.deepEqual(await resolveReportIntent({decisions:{tvaPreparation:false},ask}),{tvaPreparation:false});
 const result=await resolveReportIntent({decisions:{tvaPreparation:null},ask:async()=>({answers:{tvaPreparation:{choice:'requested',confidence:.6,probabilities:{requested:.6}}}})});
 assert.equal(result.tvaPreparation,null);
});

test('actual mail handler persists a focused VAT request for the vault planner',async t=>{
 const {fixture}=await import('./email_fixture.mjs');
 const {runTenantJob}=await import('./engine.mjs');
 const {listEvents}=await import('../workflow-runtime/index.mjs');
 const f=fixture(t),ask=f.ask;let focused=0;
 f.ask=async(packet,options)=>{
  if(options.node==='mail.report_intent.v1'){
   focused++;return {answers:Object.fromEntries(Object.keys(packet.questions).map(key=>[key,{choice:key==='tvaPreparation'?'requested':'not_requested',confidence:1,probabilities:{requested:key==='tvaPreparation'?1:0,not_requested:key==='tvaPreparation'?0:1}}]))};
  }
  const result=await ask(packet,options);
  if(options.node==='mail.routing.v1')result.answers.tvaPreparation={probability:.6};
  return result;
 };
 await runTenantJob(f);
 assert.equal(focused,1);
 assert.equal(listEvents(f.registry,{kind:'email.routed'})[0].content.decisions.tvaPreparation,true);
 assert.ok(listEvents(f.registry,{kind:'vault.scope_requested'}).some(e=>e.content.request.kind==='vat'));
});

test('actual mail gate accepts a confirmed annual request while VAT label stays uncertain',async t=>{
 const {fixture}=await import('./email_fixture.mjs');
 const {runTenantJob}=await import('./engine.mjs');
 const {listEvents}=await import('../workflow-runtime/index.mjs');
 const f=fixture(t),base=f.ask;
 f.ask=async(packet,options)=>{
  if(options.node==='mail.report_intent.v1')return {answers:Object.fromEntries(Object.keys(packet.questions).map(key=>[key,key==='yearEndPreparation'?{choice:'requested',confidence:.87,probabilities:{requested:.92}}:{choice:'requested',confidence:.5,probabilities:{requested:.65}}]))};
  const result=await base(packet,options);
  if(options.node==='mail.routing.v1'){result.answers.yearEndPreparation={probability:.5};result.answers.tvaPreparation={probability:.5};}
  return result;
 };
 await runTenantJob(f);
 assert.equal(listEvents(f.registry,{kind:'email.accounting_requested'})[0].bucket,'finalized');
});

test('overlapping annual-accounts and financial-report labels do not add a blocker',async()=>{
 const {unresolvedReportKinds}=await import('./mail_report_intent.mjs');
 assert.deepEqual(unresolvedReportKinds({tvaPreparation:false,yearEndPreparation:true,financialReports:null}),[]);
 assert.deepEqual(unresolvedReportKinds({tvaPreparation:false,yearEndPreparation:null,financialReports:true}),[]);
 assert.deepEqual(unresolvedReportKinds({tvaPreparation:null,yearEndPreparation:false,financialReports:null}),['vat','year_end']);
});
test('focused report intent excludes attachment names and distinguishes bookkeeping from deliverables',async()=>{
 const result=await resolveReportIntent({decisions:{financialReports:null},message:{subject:'Quarter one',body:'Bring our books up to date.',attachments:[{filename:'financial-report.pdf'}]},company:{name:'Test'},ask:async packet=>{
  assert.equal(packet.state.message.attachments,undefined);
  assert.match(packet.questions.financialReports.criteria.not_requested,/financial-statement deliverables/);
  return {answers:{financialReports:{choice:'not_requested',confidence:1,probabilities:{not_requested:1}}}};
 }});
 assert.equal(result.financialReports,false);
});
test('year-close status question does not become an annual-accounts production request',async()=>{
 const result=await resolveReportIntent({decisions:{yearEndPreparation:null},message:{subject:'Q4 records',body:'Here are October to December records. Please review what is still needed to close 2025.'},company:{name:'Test'},ask:async packet=>{
  assert.match(packet.state.instructions,/what is still needed to close a year/);
  return {answers:{yearEndPreparation:{choice:'not_requested',confidence:.87,probabilities:{not_requested:.91,requested:.03,unclear:.06}}}};
 }});
 assert.equal(result.yearEndPreparation,false);
});
test('explicit closing-package request clears the focused annual intent threshold',async()=>{
 const result=await resolveReportIntent({decisions:{yearEndPreparation:null},message:{body:'Please complete the supported 2025 accounts and returns for review.'},company:{name:'Test'},ask:async()=>({answers:{yearEndPreparation:{choice:'requested',confidence:.87,probabilities:{requested:.92,not_requested:.07,unclear:.01}}}})});
 assert.equal(result.yearEndPreparation,true);
});
test('uncertain report labels do not block an otherwise mapped invoice email',async t=>{
 const {fixture}=await import('./email_fixture.mjs');
 const {runTenantJob}=await import('./engine.mjs');
 const {listEvents}=await import('../workflow-runtime/index.mjs');
 const f=fixture(t),base=f.ask;
 f.ask=async(packet,options)=>{
  if(options.node==='mail.report_intent.v1')return {answers:Object.fromEntries(Object.keys(packet.questions).map(key=>[key,{choice:'requested',confidence:.6,probabilities:{requested:.7,unclear:.3}}]))};
  const result=await base(packet,options);
  if(options.node==='mail.routing.v1')result.answers.yearEndPreparation={probability:.5};
  return result;
 };
 await runTenantJob(f);const gate=listEvents(f.registry,{kind:'email.accounting_requested'})[0];assert.equal(gate.bucket,'finalized');
 assert.equal(gate.content.decisions.yearEndPreparation,null);
});
