import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry, listEvents, getEvent} from '../workflow-runtime/index.mjs';
import {runTenantJob} from './engine.mjs';
import {digest} from './document_intake.mjs';

// The decomposed POS chain: pos_receipt.received classifies route and
// source/tender, then the prefix-generic stages record and post the sale in
// receipt mode; the posted sale hands a durable pos_receipt.settlement event
// its posFlow-shaped sale packet. Transport doubles only.
import {fixture} from './pos_email_fixture.mjs';

test('a POS receipt classifies, records and posts through the stage chain, then parks settlement',async t=>{
 const f=fixture(t);await runTenantJob(f);
 for(const kind of ['pos_receipt.received','pos_receipt.extracted','pos_receipt.counterparty_resolved','pos_receipt.treatment_selected','pos_receipt.recorded'])
  assert.equal(listEvents(f.registry,{kind})[0].bucket,'finalized',kind);
 const recorded=listEvents(f.registry,{kind:'pos_receipt.recorded'})[0];
 assert.deepEqual(listEvents(f.registry,{kind:'pos_receipt.posted'})[0].content.records,[{model:'account.move',id:7,state:'posted'}]);
 // POS decisions and the classification context ride the extracted content.
 const extracted=listEvents(f.registry,{kind:'pos_receipt.extracted'})[0];
 assert.equal(extracted.content.receiptMode,true);
 assert.equal(extracted.content.pos.tender.choice,'card');
 assert.equal(extracted.content.pos.economicOrigin.choice,'resale');
 assert.equal(extracted.content.classificationContext.economicOrigin.choice,'resale');
 // The durable settlement event reads its sale packet from the recorded
 // stage result and parks until settlement evidence arrives.
 const settlement=listEvents(f.registry,{kind:'pos_receipt.settlement'})[0];
 assert.equal(settlement.bucket,'replayable');
 assert.equal(settlement.reason,'settlement_advice_dependency_unresolved');
 assert.deepEqual(settlement.dependencies,['currency_rates.updated','document.archived','document.classified','hint.company','hint.company_researched','hint.company_updated','invoice.company_updated','payments.updated']);
 assert.equal(settlement.content.saleId,7);
 const sale=settlement.content.result;
 assert.equal(sale.id,7);
 assert.equal(sale.pos.tender.choice,'card');
 assert.equal(sale.readback.state,'posted');
});

for (const [choice,bucket] of [['NONE','replayable'],['AMBIGUOUS','failed']]) {
 test(`POS economic origin ${choice} settles as ${bucket}`,async t=>{
  const f=fixture(t),ask=f.ask;
  f.ask=async(packet,options)=>{
   const response=await ask(packet,options);
   if(response.answers.economicOrigin)response.answers.economicOrigin={choice,confidence:1,probabilities:{[choice]:1}};
   return response;
  };
  await runTenantJob(f);
  assert.equal(listEvents(f.registry,{kind:'pos_receipt.classified'})[0].bucket,bucket);
  assert.equal(listEvents(f.registry,{kind:'pos_receipt.extracted'}).length,0);
 });
}

test('POS missing tender evidence remains replayable after the sale posts',async t=>{
 const f=fixture(t),ask=f.ask;
 f.ask=async(packet,options)=>{
  const response=await ask(packet,options);
  for(const key of ['tender','tenderEvidence'])if(response.answers[key])response.answers[key]={choice:'NONE',confidence:1,probabilities:{NONE:1}};
  return response;
 };
 await runTenantJob(f);
 assert.equal(listEvents(f.registry,{kind:'pos_receipt.recorded'})[0].bucket,'finalized');
 const settlement=listEvents(f.registry,{kind:'pos_receipt.settlement'})[0];
 assert.equal(settlement.bucket,'replayable');
 assert.equal(settlement.reason,'tender_evidence_unresolved');
});

test('ambiguous cash settlement evidence requires review',async()=>{
 const {selectCashSources}=await import('./accounting/workflows/cash_sources.mjs');
 const selected=await selectCashSources({receipt:{result:{facts:{reference:{value:'POS-101'}}}},known:[{id:'cashbook',kind:'bank_statement',text:'Cash receipt POS-101'}],company:{id:1},jev:{ask:async()=>({answers:{cashbook:{choice:'AMBIGUOUS'}}})}});
 assert.equal(selected.review,true);
 assert.equal(selected.documents,undefined);
});


test('card settlement selects the explicit remittance instead of shared monthly statement prose', async () => {
 const {selectSettlementSources}=await import('./accounting/workflows/settlement_sources.mjs');
 const documents=[
  {id:'advice',kind:'card_settlement',text:'Merchant Luxembourg retail. Sale POS-01-4. Bank remittance ACQ-POS-01-4.',textSha256:'advice'},
  {id:'jan',kind:'bank_statement',text:'Luxembourg retail bank statement. Credit ACQ-POS-01-4.'},
  {id:'feb',kind:'bank_statement',text:'Luxembourg retail bank statement. Credit ACQ-POS-02-4.'},
 ];
 const jev={ask:async packet=>({answers:{reference:{choice:packet.state.candidates.find(c=>c.text==='ACQ-POS-01-4').id}}})};
 const result=await selectSettlementSources({reference:'POS-01-4',documents,company:{id:1},jev});
 assert.deepEqual(result.documents.map(d=>d.id),['advice','jan']);
 const duplicate=await selectSettlementSources({reference:'POS-01-4',documents:[...documents,{...documents[1],id:'duplicate'}],company:{id:1},jev});
 assert.equal(duplicate.review,true);
 assert.equal(duplicate.documents,undefined);
});
