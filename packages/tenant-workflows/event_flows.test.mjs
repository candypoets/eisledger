import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry, upsertEvent, getEvent, listEvents, eventAttempts, inspectTree, replayTree} from '../workflow-runtime/index.mjs';
import {runTenantJob} from './engine.mjs';
import {eventCatalog} from './event_catalog.mjs';
import {digest} from './document_intake.mjs';

// Targeted behaviors of the event-based tenant execution. Transport doubles
// only; native totals are literal fixture outputs the flows compare, never
// calculate.
import {fixture} from './email_fixture.mjs';

const events=(registry,kind)=>listEvents(registry,kind?{kind}:{});

test('email to invoice: the full chain fans out as events and settles in their buckets',async t=>{
 const f=fixture(t);await runTenantJob(f);
 const byKind=Object.fromEntries(['email.received','document.received','document.classified','document.archived','invoice.received','invoice.extracted','invoice.counterparty_resolved','invoice.treatment_selected','invoice.recorded','invoice.reconciliation'].map(k=>[k,events(f.registry,k)[0]]));
 assert.equal(byKind['email.received'].bucket,'finalized');
 assert.equal(byKind['document.received'].bucket,'finalized');
 // Classification leaves dating unresolved; accepted invoice extraction
 // resolves the separate archive-period event before accounting settles.
 assert.equal(byKind['document.classified'].bucket,'finalized');
 assert.equal(events(f.registry,'document.period_required')[0].bucket,'finalized');
 assert.equal(events(f.registry,'document.period_resolved')[0].content.fiscalYear,'2025');
 assert.equal(byKind['document.archived'].bucket,'finalized');
 // The chain finalizes each stage; immutable invoice.posted content carries the native records.
 for(const k of ['invoice.received','invoice.extracted','invoice.counterparty_resolved','invoice.treatment_selected','invoice.recorded'])
  assert.equal(byKind[k].bucket,'finalized',k);
 assert.deepEqual(events(f.registry,'invoice.posted')[0].content.records,[{model:'account.move',id:7,state:'posted'}]);
 assert.equal(byKind['invoice.recorded'].result,null);
 // No payment exists yet: reconciliation is replayable on payments.updated,
 // and it stays parked without spinning across later jobs.
 const reconciliation=byKind['invoice.reconciliation'];
 assert.equal(reconciliation.bucket,'replayable');
 assert.equal(reconciliation.reason,'no_matching_payment');
 assert.deepEqual(reconciliation.dependencies,['credit_note.posted','currency_rates.updated','document.archived','document.classified','hint.company','hint.company_researched','hint.company_updated','invoice.company_updated','invoice.posted','payments.updated']);
 await runTenantJob(f);
 assert.equal(eventAttempts(f.registry,reconciliation.id).length,1);
 assert.equal(getEvent(f.registry,reconciliation.id).bucket,'replayable');
});

test('invoice-driven reconciliation: a bank import wakes the parked invoice, which reconciles it natively',async t=>{
 const f=fixture(t,{nativeRulesReconcile:false});await runTenantJob(f);
 f.bankEmail();f.reopen();
 const result=await runTenantJob(f);
 // Import preserves the source rows and emits one payment batch; it never reconciles.
 const bank=events(f.registry,'bank_statement.mapped')[0];
 assert.equal(events(f.registry,'bank_statement.received')[0].bucket,'finalized');
 assert.equal(bank.bucket,'finalized');
 assert.ok(events(f.registry,'bank_statement.imported')[0].content.records.some(r=>r.model==='account.bank.statement.line'));
 assert.equal(f.calls.filter(c=>c.method==='eisledger_apply_reconcile_rules').length,0);
 const signal=events(f.registry,'payments.updated')[0];
 assert.equal(signal.bucket,'finalized');
 // The parked invoice reconciliation woke, matched the payment line as data
 // and completed the native reconcile exactly once.
 assert.equal(f.calls.filter(c=>c.method==='eisledger_reconcile_selected').length,1);
 const reconciliation=events(f.registry,'invoice.reconciliation')[0];
 assert.equal(reconciliation.bucket,'finalized');
 assert.equal(events(f.registry,'invoice.reconciled')[0].content.status,'reconciled_native');
 assert.equal(events(f.registry,'invoice.reconciled')[0].content.bankLineId,34);
 assert.ok(eventAttempts(f.registry,reconciliation.id).length>=2);
 assert.equal(reconciliation.tags.run_id,'job-one');
 // Settled: a further job performs no new RPC or decision.
 const count=f.calls.length,askCount=f.questions.length;f.reopen();await runTenantJob(f);
 assert.equal(f.calls.length,count);assert.equal(f.questions.length,askCount);
});

test('unrelated and duplicate signals neither wake parked work nor loop',async t=>{
 const f=fixture(t);await runTenantJob(f);
 const reconciliation=events(f.registry,'invoice.reconciliation')[0];
 assert.equal(reconciliation.bucket,'replayable');
 // An unrelated correspondence-only email produces no payments.updated.
 const f2=fixture(t);
 f2.job.id='job-chat';
 f2.job.message={...f2.job.message,external_message_id:'<chat@test.invalid>',body:'Any news?',attachments:[]};
 writeFileSync(f2.jobPath,JSON.stringify(f2.job));
 await runTenantJob({...f2,registry:f.registry,jobPath:f2.jobPath,workspace:f.workspace});
 assert.equal(eventAttempts(f.registry,reconciliation.id).length,1);
 assert.equal(getEvent(f.registry,reconciliation.id).bucket,'replayable');
 const signal={id:'payment-data-refresh',kind:'payments.updated',content:{rows:[]},dependencies:[],tags:{run_id:'job-chat'}};
 upsertEvent(f.registry,signal,{catalog:eventCatalog,actor:'job-chat'});
 await runTenantJob({...f2,registry:f.registry,jobPath:f2.jobPath,workspace:f.workspace});
 const attempts=eventAttempts(f.registry,reconciliation.id).length;
 assert.equal(attempts,2,'one broad notification triggers one reassessment');
 upsertEvent(f.registry,signal,{catalog:eventCatalog,actor:'job-chat'});
 await runTenantJob({...f2,registry:f.registry,jobPath:f2.jobPath,workspace:f.workspace});
 assert.equal(eventAttempts(f.registry,reconciliation.id).length,attempts,'duplicate notification does not spin');
 assert.deepEqual(getEvent(f.registry,reconciliation.id).dependencies,reconciliation.dependencies);
});

test('spam is an explicitly terminal event: accepted, audited, and distinct from an unknown kind',async t=>{
 const f=fixture(t);
 f.job.message={...f.job.message,attachments:[]};
 writeFileSync(f.jobPath,JSON.stringify(f.job));
 writeFileSync(join(f.jobPath,'..','document-extraction.json'),JSON.stringify({version:2,attachments:[]}));
 const spammy=async packet=>({answers:Object.fromEntries(Object.entries(packet.questions).map(([k,q])=>[k,q.type==='boolean'?{probability:k==='spam'?1:0}:{choice:'NONE',confidence:1,probabilities:{NONE:1}}]))});
 const result=await runTenantJob({...f,ask:spammy});
 assert.equal(result.snapshot.delivery,'suppress_spam');
 const spam=events(f.registry,'email.spam')[0];
 assert.equal(spam.bucket,'finalized');
 assert.equal(spam.detail.terminal,true);
 assert.equal(eventAttempts(f.registry,spam.id).length,1);
 assert.equal(spam.rootId,result.snapshot.mailCaseId);
 // No document fan-out for spam.
 assert.equal(events(f.registry,'document.received').length,0);
 // An unknown kind fails visibly instead of silently finalizing.
 await upsertEvent(f.registry,{id:'mystery',kind:'mystery.kind',content:{}});
 await runTenantJob(f);
 const mystery=getEvent(f.registry,'mystery');
 assert.equal(mystery.bucket,'failed');
 assert.equal(mystery.reason,'unknown_event_kind');
 assert.ok(result.snapshot.internalBlockers.length>=0);
});

test('one email fans out multiple documents as sibling events',async t=>{
 const f=fixture(t);
 const text2='Invoice INV-841\nSeller: Example SARL\nCustomer: Acme SARL\nDate: 2025-01-03\nDue: 2025-02-02\nCurrency: EUR\nDescription: More consulting\nQuantity: 1\nUnit price: 50.00\nNet: 50.00\nTax: 8.50\nTotal: 58.50\n';
 const p='inbox/m1/invoice2.pdf';writeFileSync(join(f.workspace,p),text2);
 const tp=join(f.jobPath,'..','document-extraction/text2.txt'),ip=join(f.jobPath,'..','document-extraction/page2.png');
 writeFileSync(tp,text2);writeFileSync(ip,'synthetic image placeholder');
 f.job.message={...f.job.message,attachments:[f.job.message.attachments[0],{filename:'invoice2.pdf',stored_path:p,sha256:digest(text2),size:Buffer.byteLength(text2),content_type:'application/pdf'}]};
 writeFileSync(f.jobPath,JSON.stringify(f.job));
 const manifest=JSON.parse(await import('node:fs').then(m=>m.readFileSync(join(f.jobPath,'..','document-extraction.json'),'utf8')));
 manifest.attachments.push({source_path:p,sha256:digest(text2),status:'processed',detected_content_type:'application/pdf',visual_review_status:'not_reviewed',warnings:[],page_count:1,page_images:[ip],ocr_text_paths:[],embedded_text_path:tp});
 writeFileSync(join(f.jobPath,'..','document-extraction.json'),JSON.stringify(manifest));
 f.ask=async(packet,{node}={})=>{
  if(node==='mail.routing.v1')return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{probability:k==='accountingWork'?1:0}]))};
  const answers={};
  for(const [key,q] of Object.entries(packet.questions)){
   const fixed={kind:'invoice',companyRole:'seller',category:'sales_invoices',scope:'tenant',completeness:'single',documentDate:'NONE',accountingPeriod:'NONE',periodBasis:'NONE',coverage:'covered',partner:'id_3',group:'id_4',tax_6:'yes',account:'id_5',tax:'id_6'};
   const literal={partner:'Acme SARL',reference:'INV-840',date:'2025-01-02',due:'2025-01-31',currency:'EUR',description:'Consulting',quantity:'1',unit_price:'100.00',net:'100.00',tax:'17.00',total:'117.00'};
   let choice=node==='invoice_source_inputs'?Object.entries(q.criteria).find(([,v])=>v===literal[key])?.[0]??Object.keys(q.criteria)[1]:node==='bank_invoice_match'?'id_7':fixed[key];
   answers[key]={choice,confidence:1,probabilities:{[choice]:1}};
  }
  return {answers};
 };
 // Second invoice cannot create: the rpc double makes one move only; the
 // duplicate-source guard in invoiceFlow returns it as existing.
 await runTenantJob(f);
 const tree=inspectTree(f.registry,events(f.registry,'email.received')[0].id);
 const documents=tree.children.filter(n=>n.event.kind==='document.received');
 assert.equal(documents.length,2);
 assert.ok(documents.every(n=>n.children[0]?.event.kind==='document.classified'));
 const accounting=events(f.registry,'invoice.received');
 assert.equal(accounting.length,2);
});

test('the decision tree replays from the root without duplicating completed effects',async t=>{
 const f=fixture(t);await runTenantJob(f);
 const root=events(f.registry,'email.received')[0].id;
 // Pending and held work resumes; finalized work (including the posted move)
 // is never automatically redone.
 const replayed=replayTree(f.registry,root,{actor:'operator:test',reason:'resume pending work'});
 assert.ok(replayed.includes(events(f.registry,'invoice.reconciliation')[0].id));
 assert.ok(!replayed.includes(events(f.registry,'document.period_required')[0].id));
 assert.ok(!replayed.includes(events(f.registry,'invoice.posted')[0].id));
 await runTenantJob(f);
 assert.ok(f.calls.filter(c=>c.model==='account.move'&&c.method==='create').length===1);
 assert.ok(f.calls.filter(c=>c.model==='ir.attachment'&&c.method==='create').length<=1);
 const reconciliation=events(f.registry,'invoice.reconciliation')[0];
 assert.equal(getEvent(f.registry,reconciliation.id).bucket,'replayable');
 assert.ok(eventAttempts(f.registry,reconciliation.id).length>=2);
 const tree=inspectTree(f.registry,root);
 assert.ok(tree.children.length>=2);
 assert.ok(tree.attempts[0].outcome==='finalized');
});
