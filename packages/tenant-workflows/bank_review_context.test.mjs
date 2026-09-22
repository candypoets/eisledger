import test from 'node:test';
import assert from 'node:assert/strict';
import {unmatchedEvidenceContext} from './bank_review_context.mjs';

test('unmatched review distinguishes retained agreement, explicit bank fee and missing context without recording ledger success',async()=>{
 const findings=[{id:1,reference:'LOAN-01 drawdown'},{id:2,reference:'Monthly bank maintenance fee'},{id:3,reference:'Unknown remittance'}];
 const result=await unmatchedEvidenceContext({findings,documents:[{id:'loan',text:'Loan agreement LOAN-01',sourceSha256:'original',textSha256:'text'}],company:{id:1},jev:{ask:async packet=>{
  assert.match(packet.questions.line_0_support.instructions,/line_0/);
  const choices={line_0_nature:'loan_principal',line_0_support:'source_0',line_1_nature:'bank_fee',line_1_support:'NONE',line_2_nature:'NONE',line_2_support:'NONE'};
  return {answers:Object.fromEntries(Object.entries(choices).map(([key,choice])=>[key,{choice,confidence:1}]))};
 }}});
 assert.deepEqual(result.map(r=>r.evidenceStatus),['source_available','statement_identifies_fee','needs_client_clarification']);
 assert.equal(result[0].supportingEvidence[0].documentId,'loan');assert.equal(result[0].owner,'internal_workflow');assert.equal(result[2].owner,'client');
 assert.ok(result.every(r=>r.model===undefined&&r.reconciled===undefined));assert.deepEqual(findings.map(r=>Object.keys(r)),[['id','reference'],['id','reference'],['id','reference']]);
});

test('ambiguous supplied support requests internal review instead of another client document',async()=>{
 const result=await unmatchedEvidenceContext({findings:[{id:1,reference:'Deposit'}],documents:[],company:{},jev:{ask:async()=>({answers:{line_0_nature:{choice:'deposit',confidence:.99},line_0_support:{choice:'AMBIGUOUS',confidence:.99}}})}});
 assert.equal(result[0].owner,'internal_workflow');assert.equal(result[0].evidenceStatus,'internal_review');
});

test('uncertain absence of supporting evidence does not become a client request',async()=>{
 const result=await unmatchedEvidenceContext({findings:[{id:1,reference:'Deposit'}],documents:[],company:{},jev:{ask:async packet=>{
  assert.equal(packet.state.lines[0].date,null);
  return {answers:{line_0_nature:{choice:'deposit',confidence:.99},line_0_support:{choice:'NONE',confidence:.5}}};
 }}});
 assert.equal(result[0].evidenceStatus,'internal_review');assert.equal(result[0].owner,'internal_workflow');
});
