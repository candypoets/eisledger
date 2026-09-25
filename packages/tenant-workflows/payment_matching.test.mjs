import test from 'node:test';
import assert from 'node:assert/strict';
import {paymentEvidence,paymentReferenceMatches,plausiblePayment} from './payment_evidence.mjs';
import {assessPaymentRelationship} from './payment_relationship.mjs';
import {validatePaymentInterpretation} from './payment_interpreter.mjs';
import {selectedBatchItems} from './invoice_batch_matching.mjs';
const evidence=raw=>paymentEvidence({id:1,payment_ref:raw,date:'2023-10-18',amount:-389.76,currency_id:[1,'EUR']});

test('booking days, years, card suffixes and transaction IDs are not numeric invoice references',()=>{
 for(const [raw,ref] of [
  ['Balance cashback | 11 July 2023 Transaction: BALANCE_CASHBACK-abc','11'],
  ['Sent money | 18 October 2023 Transaction: TRANSFER-18 Reference: INV-231098','18'],
  ['Payment | 19 May 2023 Transaction: TRANSFER-19 Reference: INV-230405','19'],
  ['Card ending in 9525 | 11 July 2023 Transaction: CARD-123','9525'],
  ['Payment Transaction: TRANSFER-123','123'],
  ['Balance cashback | 11 July 2023','2023']])
  assert.equal(paymentReferenceMatches(evidence(raw),ref),false,raw);
});
test('explicit numeric references and complete business IDs remain candidates',()=>{
 for(const [raw,ref] of [['Payment Reference: 11','11'],['Payment invoice 11','11'],['Settlement INV-231098','INV-231098'],['Batch S-04 and M-04','M-04']])
  assert.equal(paymentReferenceMatches(evidence(raw),ref),true,raw);
 assert.equal(paymentReferenceMatches(evidence('Payment INV-11-2023'),'INV-11'),false);
});
test('cross-currency explicit payments are candidates; dates and equal amounts alone are not',()=>{
 const move={ref:'INV-231526',currency_id:[2,'EUR'],partner_id:[5,'The Office City Sàrl']},item={amount_residual:-389.76};
 const line={id:1,amount:-420,currency_id:[1,'USD'],payment_ref:'Sent money to The Office City | 19 December 2023 Reference: INV-231526'};
 assert.equal(plausiblePayment(paymentEvidence(line),line,move,item),true);
 assert.equal(plausiblePayment(evidence('Balance cashback | 11 July 2023'),{amount:-389.76}, {...move,ref:'11'},item),false);
 assert.equal(plausiblePayment(evidence('Unidentified payment'),{amount:-389.76},move,item),false);
});
test('single candidate is assessed; low confidence escalates to Luna and persists evidence',async()=>{
 const calls=[];const input={task:'single',invoice:{ref:'11'},payments:[evidence('Cashback Reference: 11')]};
 const result=await assessPaymentRelationship({ask:async()=>({answers:{relationship:{choice:'payment',confidence:.6,probabilities:{payment:.6}}}}),services:{interpretPayment:async received=>{assert.deepEqual(received,input);calls.push('luna');return {decision:'unrelated',quotes:[],rationale:'Cashback is not an invoice payment'};}}},{save:(name,record)=>{calls.push('saved');assert.equal(record.result.decision,'unrelated');}},input);
 assert.equal(result.decision,'unrelated');assert.deepEqual(calls,['luna','saved']);
});
test('uncertainty without a fallback never authorizes payment',async()=>{
 const result=await assessPaymentRelationship({ask:async()=>({answers:{relationship:{choice:'payment',confidence:.5,probabilities:{payment:.5}}}}),services:{}},{},{task:'single',payments:[evidence('Payment')]});
 assert.equal(result.decision,'unresolved');
});
test('Luna cannot invent bank lines or evidence, and must support every accepted instalment',()=>{
 const input={task:'multiple',payments:[{...evidence('Invoice A first instalment'),id:1},{...evidence('Invoice A remaining instalment'),id:2}]};
 const valid={decision:'instalments',quotes:[{bank_line_id:1,quote:'first instalment'},{bank_line_id:2,quote:'remaining instalment'}],rationale:'Distinct stated instalments'};
 assert.deepEqual(validatePaymentInterpretation(valid,input),valid);
 for(const quotes of [[],[valid.quotes[0]],[{bank_line_id:1,quote:'invented'},valid.quotes[1]],[{bank_line_id:9,quote:'first instalment'},valid.quotes[1]]])assert.throws(()=>validatePaymentInterpretation({...valid,quotes},input));
});
test('18 October cannot introduce a dependency on invoice 18',async()=>{
 const line={payment_ref:'Sent money | 18 October 2023 Transaction: TRANSFER-123 Reference: INV-231098'};
 const ctx={registry:{all:()=>['18','INV-231098'].map(ref=>({content:JSON.stringify({facts:{reference:{value:ref}}})}))}};
 assert.equal(await selectedBatchItems(ctx,{rpc:()=>assert.fail('No batch exists')},line,{ref:'INV-231098'},{id:7}),7);
});
test('unconfirmed combined-payment interpretation cannot request other invoice posting',async()=>{
 const line={id:1,payment_ref:'Payment Reference: S-04 and M-04'};
 const ctx={registry:{all:()=>['S-04','M-04'].map(ref=>({content:JSON.stringify({facts:{reference:{value:ref}}})}))},
 ask:async()=>({answers:{relationship:{choice:'unresolved',confidence:.99,probabilities:{unresolved:.99}}}}),services:{interpretPayment:async()=>({decision:'unresolved'})},park:(reason)=>{throw Error(reason);}};
 await assert.rejects(selectedBatchItems(ctx,{rpc:()=>assert.fail('Posting dependencies must follow interpretation')},line,{ref:'S-04'},{id:7}),/ambiguous_batch_payment/);
});

test('recoverable Jev failure escalates to Luna; invariant errors propagate without authorizing writes',async()=>{
 const input={task:'single',payments:[evidence('Settlement Reference: 11')]};
 let fallbacks=0;
 const ctx={ask:async()=>{throw Object.assign(Error('Provider could not evaluate context'),{name:'JevDecisionError'});},services:{interpretPayment:async()=>{fallbacks++;return {decision:'unresolved'};}}};
 assert.equal((await assessPaymentRelationship(ctx,{},input)).decision,'unresolved');assert.equal(fallbacks,1);
 ctx.ask=async()=>{throw Error('Invalid source identity');};
 await assert.rejects(assessPaymentRelationship(ctx,{},input),/Invalid source identity/);assert.equal(fallbacks,1);
});
test('standalone numeric payment reference stays eligible for semantic verification',()=>{
 assert.equal(paymentReferenceMatches(evidence('11'),'11'),true);
 assert.equal(paymentReferenceMatches(evidence('11 July 2023'),'11'),false);
});
