import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {Registry,defineEventCatalog,upsertEvent,runEventLoop,listEvents,replayEvent,getEvent} from '../workflow-runtime/index.mjs';
import {eventCatalog} from './event_catalog.mjs';
import {registerDocument,digest} from './document_intake.mjs';
import {documentArchive} from './document_archive.mjs';
function fixture(t,{bank=false,crash=false}={}){
 const workspace=mkdtempSync(join(tmpdir(),'opening-'));mkdirSync(join(workspace,'inbox'));
 const text='Opening balance confirmation\nExample SARL\nAt 31 December 2024 and 1 January 2025: bank EUR 50,000.00 debit; paid share capital EUR 50,000.00 credit. No other balances.';
 writeFileSync(join(workspace,'inbox/opening.txt'),text);
 const registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'t',ledgerId:'l',companyId:1});t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 const caseId=registerDocument(registry,{messageId:'opening',sourcePath:'inbox/opening.txt',sourceHash:digest(text),text,company:{name:'Example SARL'}}),source=registry.evidence(caseId)[0];
 upsertEvent(registry,{id:'source',kind:'document.received',caseId,content:{documentId:source.document_id,extractionId:source.id},tags:{run_id:'old'}});
 const moves=[],lines=[],attachments=[];let creates=0,posts=0;
 const services={workspace,runId:'old',archive:documentArchive(workspace),withLock:async(_,fn)=>fn(),rpc:async(model,method,args)=>{
  if(model==='res.company')return [{id:1,name:'Example SARL',currency_id:[1,'EUR']}];
  if(model==='account.journal')return args[0].some(c=>c[0]==='type'&&c[2]==='bank')?(bank?[{id:10,name:'Source bank',company_id:[1,'Example'],currency_id:[1,'EUR'],bank_account_id:[20,'Account'],default_account_id:[11,'Bank']}]:[]):[{id:13,name:'Miscellaneous',company_id:[1,'Example'],type:'general'}];
  if(model==='account.account')return [{id:12,name:'Paid share capital',company_id:[1,'Example'],account_type:'equity'}];
  if(model==='account.move'){
   if(method==='search_read')return moves;
   if(method==='search_count')return 0;
   if(method==='read')return moves.filter(m=>args[0].includes(m.id));
   if(method==='action_post'){posts++;moves[0].state='posted';return true;}
   if(method==='create'){creates++;const v=args[0];moves.push({...v,id:1,company_id:[1,'Example'],journal_id:[13,'Misc'],state:'draft',line_ids:[1,2]});v.line_ids.forEach((c,i)=>lines.push({...c[2],id:i+1,company_id:[1,'Example'],tax_ids:[],partner_id:false}));if(crash){crash=false;throw Error('Committed create response lost');}return 1;}
  }
  if(model==='account.move.line')return lines;
  if(model==='ir.attachment'){
   if(method==='search_read'||method==='read')return attachments;
   if(method==='create'){attachments.push({...args[0],id:1});return 1;}
  }
  assert.fail(`${model}.${method}`);
 },ask:async(packet,{node}={})=>{
  let values={kind:'opening_balance',category:'annual_accounts',scope:'tenant',companyRole:'other',completeness:'single',documentDate:'NONE',accountingPeriod:'NONE',periodBasis:'NONE'};
  if(node==='opening.source_inputs.v2'){
   const amounts=Object.entries(packet.questions.debit.criteria).filter(([,v])=>v==='50,000.00').map(([k])=>k);
   assert.equal(amounts.length,1);values={scope:'simple',bank:'bank_10',capital:'account_12',journal:'journal_13',debit:amounts[0],credit:amounts[0],date:Object.entries(packet.questions.date.criteria).find(([,v])=>v.startsWith('2024-12-31:'))[0],currency:'same'};
  }
  if(node==='opening.native_selection.v2')values={bank:'bank_10',capital:'account_12',journal:'journal_13'};
  return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{choice:values[k],confidence:1,probabilities:{[values[k]]:1}}]))};
 }};
 return {registry,services,moves,lines,get creates(){return creates;},get posts(){return posts;},enableBank(){bank=true;},run:()=>runEventLoop(registry,eventCatalog,{actor:'test',services})};
}
test('actual opening handler waits for identified bank, replays in later run and posts source values once',async t=>{
 const f=fixture(t);await f.run();const old=listEvents(f.registry,{kind:'opening_balance.received'})[0];assert.equal(old.bucket,'replayable');assert.equal(f.creates,0);
 f.enableBank();f.services.runId='new';upsertEvent(f.registry,{id:'new-data',kind:'payments.updated',content:{},tags:{run_id:'new'}});await f.run();
 const current=getEvent(f.registry,old.id);assert.equal(current.bucket,'finalized');assert.deepEqual(current.dependencies,old.dependencies);assert.deepEqual(current.tags,old.tags);
 assert.equal(f.moves[0].date,'2024-12-31');assert.equal(f.lines[0].debit,50000);assert.equal(f.lines[1].credit,50000);assert.equal(f.posts,1);
 const outcome=listEvents(f.registry,{kind:'opening_balance.recorded'})[0];assert.equal(outcome.tags.run_id,'new');assert.equal(outcome.tags.resolved_event_id,old.id);assert.ok(outcome.tags.unblocked_by.some(e=>e.model==='account.journal'));
 await f.run();assert.equal(f.creates,1);assert.equal(f.posts,1);
});
test('committed opening create with lost response recovers exact native lines on retry',async t=>{
 const f=fixture(t,{bank:true,crash:true});await f.run();const e=listEvents(f.registry,{kind:'opening_balance.received'})[0];assert.equal(e.bucket,'failed');assert.equal(f.creates,1);
 replayEvent(f.registry,e.id,{actor:'retry',reason:'Verify committed create'});await f.run();assert.equal(getEvent(f.registry,e.id).bucket,'finalized');assert.equal(f.creates,1);assert.equal(f.posts,1);
});
test('opening recovery refuses a changed native line instead of duplicating or posting it',async t=>{
 const f=fixture(t,{bank:true,crash:true});await f.run();const e=listEvents(f.registry,{kind:'opening_balance.received'})[0];f.lines[0].debit=500;
 replayEvent(f.registry,e.id,{actor:'retry',reason:'Check native drift'});await f.run();assert.equal(getEvent(f.registry,e.id).bucket,'failed');assert.equal(f.creates,1);assert.equal(f.posts,0);
});

function verifiedBank(f){
 const text='Account: Account; opening balance 50000.00 EUR; booking date 2025-01-22.';
 const caseId=registerDocument(f.registry,{messageId:'bank',sourcePath:'inbox/bank.txt',sourceHash:digest(text),text,company:{name:'Example SARL'}}),source=f.registry.evidence(caseId)[0];
 const terminal=defineEventCatalog({'document.classified':{terminal:true},'document.archived':{terminal:true},'bank_statement.completed':{terminal:true}});
 upsertEvent(f.registry,{id:'bank-classified',kind:'document.classified',caseId,content:{classification:{kind:'bank_statement',scope:'tenant',category:'bank_statements',sourceId:source.id,sourceHash:source.source_hash}}},{catalog:terminal});
 upsertEvent(f.registry,{id:'bank-archived',kind:'document.archived',caseId,parentId:'bank-classified',content:{documentId:source.document_id,category:'bank_statements'}},{catalog:terminal});
 const startByte=Buffer.byteLength(text.slice(0,text.indexOf('50000.00'))),opening={text:'50000.00',startByte,endByte:startByte+8,sourceSha256:source.source_hash,textSha256:source.text_hash};
 upsertEvent(f.registry,{id:'verified-bank',kind:'bank_statement.completed',caseId,content:{documentId:source.document_id,sourceHash:source.source_hash,journalId:10,statement:{id:5,status:'native_statement_balances_match',facts:{opening},readback:{balance_start:50000}},sourceRows:[{source:{date:{value:'2025-01-22'}}}]}},{catalog:terminal});
}

for(const resolved of [true,false])test(`focused bank identity preserves confidence and write guards (resolved=${resolved})`,async t=>{
 const f=fixture(t,{bank:true}),ask=f.services.ask;verifiedBank(f);let focused=0;
 f.services.ask=async(packet,options)=>{
  if(options.node==='opening.bank_identity.v1'){
   focused++;assert.deepEqual(Object.keys(packet.questions),['bank']);assert.equal(packet.state.equity,undefined);
   assert.equal(packet.state.verifiedStatements[0].eventId,'verified-bank');assert.equal(packet.state.openingInputs.bankDebitCanonical,50000);assert.match(packet.questions.bank.instructions,/EARLIEST CHRONOLOGICAL/);
   return {answers:{bank:{choice:resolved?'bank_10':'AMBIGUOUS',confidence:resolved ? .94 : .99}}};
  }
  const answer=await ask(packet,options);if(options.node==='opening.native_selection.v2')answer.answers.bank.confidence=.61;return answer;
 };
 await f.run();const event=listEvents(f.registry,{kind:'opening_balance.received'})[0];
 assert.equal(focused,1);assert.equal(event.bucket,resolved?'finalized':'failed');assert.equal(f.creates,resolved?1:0);assert.equal(f.posts,resolved?1:0);
});


test('uncertain opening waits for verified statement evidence and wakes without changing subscriptions',async t=>{
 const f=fixture(t,{bank:true}),ask=f.services.ask;
 f.services.ask=async(packet,options)=>{
  if(options.node==='opening.bank_identity.v1')return {answers:{bank:{choice:'bank_10',confidence:.99}}};
  const result=await ask(packet,options);if(options.node==='opening.native_selection.v2')result.answers.bank.confidence=.61;return result;
 };
 await f.run();const before=listEvents(f.registry,{kind:'opening_balance.received'})[0];assert.equal(before.bucket,'replayable');assert.equal(before.reason,'opening_verified_statement_evidence_required');assert.equal(f.creates,0);
 verifiedBank(f);f.services.runId='later';await f.run();const after=getEvent(f.registry,before.id);assert.equal(after.bucket,'finalized');assert.deepEqual(after.dependencies,before.dependencies);assert.deepEqual(after.tags,before.tags);
 const outcome=listEvents(f.registry,{kind:'opening_balance.recorded'})[0];assert.ok(outcome.tags.unblocked_by.some(e=>e.eventId==='verified-bank'));assert.equal(f.creates,1);
});
