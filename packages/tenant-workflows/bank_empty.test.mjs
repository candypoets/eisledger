import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry,defineEventCatalog,upsertEvent,runEventLoop,getEvent,listEvents,replayEvent} from '../workflow-runtime/index.mjs';
import {bankCatalog,BANK_DEPENDENCIES} from './bank_events.mjs';
import {executionServices} from './accounting_services.mjs';

function fixture(t,{nativeEnd=300,confidence=1,sourceText}={}){
 const workspace=mkdtempSync(join(tmpdir(),'empty-bank-')),registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'test',ledgerId:'test',companyId:1});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 registry.createCase({caseId:'source',workflow:'bank-statement',version:'1'});
 const text=sourceText??'Bank statement\nHolder: Example SARL\nAccount: TEST-USD\nCurrency: USD\nPeriod: 2025-05-01 to 2025-05-31\nNo movements in this period.\nOpening balance: 300.00 USD\nClosing balance: 300.00 USD\n';
 const extraction=registry.addExtraction({documentId:'source',sourceHash:'a'.repeat(64),text,provenance:{sourcePath:'inbox/statement.txt'}});
 registry.attachEvidence('source',{...extraction,role:'document',expectedRevision:registry.case('source').revision});
 const catalog=defineEventCatalog({...bankCatalog,'document.classified':{terminal:true},'document.archived':{terminal:true}});
 upsertEvent(registry,{id:'classified',kind:'document.classified',caseId:'source',content:{classification:{sourceId:extraction.extractionId,sourceHash:'a'.repeat(64),scope:'tenant',kind:'bank_statement',category:'bank_statements'}}},{catalog});
 upsertEvent(registry,{id:'archived',kind:'document.archived',caseId:'source',parentId:'classified',content:{documentId:'source',category:'bank_statements'}},{catalog});
 upsertEvent(registry,{id:'empty',kind:'bank_statement.received',caseId:'source',content:{documentId:'source',sourceHash:'a'.repeat(64)},dependencies:BANK_DEPENDENCIES,tags:{run_id:'first'}},{catalog});
 let statement;const calls=[];
 const company={id:1,name:'Example SARL',currency_id:[1,'EUR'],partner_id:[2,'Example SARL']};
 const journal={id:7,company_id:[1,'Example SARL'],currency_id:[3,'USD'],bank_account_id:[6,'TEST-USD'],type:'bank',default_account_id:[8,'Bank']};
 const rpc=async(model,method,args)=>{
  calls.push({model,method,args});
  if(model==='res.company')return [company];
  if(model==='res.currency')return [{id:3,name:'USD'}];
  if(model==='res.partner.bank'&&method==='fields_get')return {acc_number:{},company_id:{},partner_id:{},currency_id:{}};
  if(model==='res.partner.bank')return [{id:6,partner_id:[2,'Example SARL'],acc_number:'TEST-USD',currency_id:[3,'USD']}];
  if(model==='account.journal')return [journal];
  if(model==='account.bank.statement'){
   if(method==='create'){statement={id:9,...args[0],eisledger_empty_journal_id:[7,'Bank'],company_id:[1,'Example SARL'],journal_id:[7,'Bank'],date:args[0].eisledger_empty_date_to,line_ids:[],balance_end:nativeEnd,is_complete:false,is_valid:true};return 9;}
   if(['read','search_read'].includes(method))return statement?[statement]:[];
  }
  throw Error(`Unexpected RPC ${model}.${method}`);
 };
 const ask=async(packet,{node})=>({answers:Object.fromEntries(Object.entries(packet.questions).map(([key,q])=>{
  let choice;
  if(node==='bank_document_role')choice='no_movements';
  if(node==='empty_statement_source_period')choice=Object.entries(q.criteria).find(([,label])=>label.startsWith(({dateFrom:'2025-05-01:',dateTo:'2025-05-31:',currency:'USD:'})[key]))?.[0];
  if(node==='bank_account_source_identity')choice=key==='kind'?'bank':key==='owner'?'yes':packet.state.context.candidates.find(s=>s.text==='TEST-USD').id;
  if(node==='bank_statement_source_balances')choice=Object.entries(q.criteria).find(([,label])=>label.startsWith('300.00:')&&label.includes(key==='opening'?'Opening':'Closing'))?.[0];
  assert.ok(choice,`${node}:${key}`);return [key,{choice,confidence,probabilities:{[choice]:confidence}}];
 }))});
 return {registry,catalog,calls,rpc,workspace,run:(overrides={})=>runEventLoop(registry,catalog,{actor:'test',services:{workspace,rpc,ask,runId:'test',...overrides}})};
}

for(const mode of ['exact','absent','duplicate','changed','foreign_account'])test(`bank handler recovers lost journal reply only with verified identity: ${mode}`,async t=>{
 const f=fixture(t);let journal,creates=0;
 const rpc=async(model,method,args,kwargs)=>{
  if(model==='account.journal'){
   if(method==='search_read')return journal?(mode==='duplicate'?[journal,{...journal,id:70}]:[journal]):[];
   if(method==='create'){creates++;journal=mode==='absent'?null:{id:7,...args[0],company_id:[1,'Example SARL'],currency_id:[args[0].currency_id,'USD'],bank_account_id:[args[0].bank_account_id,'TEST-USD'],default_account_id:[8,'Bank']};if(mode==='changed')journal.currency_id=99;throw Error('Lost native journal response');}
   if(method==='read')return journal?[journal]:[];
  }
  if(model==='account.account'&&method==='read')return [{id:8,company_id:[mode==='foreign_account'?2:1,'Company'],account_type:'asset_cash',deprecated:false}];
  return f.rpc(model,method,args,kwargs);
 };
 await f.run({rpc});const before=getEvent(f.registry,'empty');assert.equal(before.bucket,'failed');
 replayEvent(f.registry,'empty',{actor:'test',reason:'Verify native journal'});await f.run({rpc});
 assert.equal(creates,1,'Never repeat an uncertain journal creation');
 const after=getEvent(f.registry,'empty');
 assert.deepEqual(after.tags,before.tags);assert.deepEqual(after.dependencies,before.dependencies);assert.deepEqual(after.content,before.content);
 if(mode==='exact'){assert.equal(after.bucket,'finalized');assert.equal(listEvents(f.registry,{kind:'bank_statement.completed'}).length,1,JSON.stringify(listEvents(f.registry).map(e=>({kind:e.kind,bucket:e.bucket,reason:e.reason,detail:e.detail}))));}
 else{assert.equal(after.reason,'prior_accounting_mutations_require_reconciliation');assert.equal(listEvents(f.registry,{kind:'bank_statement.completed'}).length,0);}
});

test('actual no-movement bank handlers retain native header and source period without payments or reconciliation',async t=>{
 const f=fixture(t);await f.run();
 assert.equal(getEvent(f.registry,'empty').bucket,'finalized',JSON.stringify(getEvent(f.registry,'empty')));
 const completed=listEvents(f.registry,{kind:'bank_statement.completed'});assert.equal(completed.length,1);
 assert.deepEqual(completed[0].content.records,[]);assert.equal(completed[0].content.statement.readback.is_complete,false);
 assert.equal(completed[0].content.statement.readback.date,'2025-05-31');
 assert.equal(listEvents(f.registry,{kind:'payments.updated'}).length,0);
 assert.ok(f.calls.every(c=>c.model!=='account.bank.statement.line'));
 assert.equal(f.calls.filter(c=>c.method==='create').length,1);
 await f.run();assert.equal(f.calls.filter(c=>c.method==='create').length,1);
 assert.deepEqual(getEvent(f.registry,'empty').dependencies,[...BANK_DEPENDENCIES].sort());
});

test('native balance disagreement prevents empty statement completion',async t=>{
 const f=fixture(t,{nativeEnd:299});await f.run();
 assert.equal(listEvents(f.registry,{kind:'bank_statement.completed'}).length,0);
 assert.equal(listEvents(f.registry,{kind:'bank_statement.imported'})[0].reason,'bank_statement_verification_failed');
});

test('uncertain no-movement meaning produces no native statement',async t=>{
 const f=fixture(t,{confidence:.7});await f.run();
 assert.equal(getEvent(f.registry,'empty').reason,'empty_statement_assertion_uncertain');
 assert.equal(f.calls.filter(c=>c.method==='create').length,0);
});

test('complete source statement with an explicitly empty transaction table verifies despite low model confidence',async t=>{
 const sourceText='Bank statement\nHolder: Example SARL\nAccount: TEST-USD | Currency: USD\nPeriod 2025-05-01 through 2025-05-31\nOpening balance: 300.00 USD\nBooking date | Value date | Reference | Signed amount | Balance\n\nClosing balance: 300.00 USD\nComplete statement for this account and period.\n';
 const f=fixture(t,{confidence:.48,sourceText});await f.run();
 assert.equal(getEvent(f.registry,'empty').bucket,'finalized');
 assert.equal(listEvents(f.registry,{kind:'bank_statement.completed'}).length,1);
 assert.equal(listEvents(f.registry,{kind:'payments.updated'}).length,0);
});

for(const changed of [false,true])test(`lost empty statement creation requires exact native inputs on recovery (changed=${changed})`,async t=>{
 const f=fixture(t),values={name:'source:verified',balance_start:300,balance_end_real:300,eisledger_empty_source_hash:'a'.repeat(64),eisledger_empty_journal_id:7,eisledger_empty_date_from:'2025-05-01',eisledger_empty_date_to:'2025-05-31'};
 f.registry.event('source','accounting_rpc_intent',{node:'bank.import',operation:'lost',model:'account.bank.statement',method:'create',args:[values]});
 f.registry.event('source','accounting_rpc_uncertain',{operation:'lost'});
 const ctx={registry:f.registry,case:{id:'source',revision:1},services:{workspace:f.workspace},read:(_,fn)=>fn(),review:reason=>{throw Error(reason)}};
 const services=executionServices(ctx,async(model,method)=>{
  assert.ok(['read','search_read'].includes(method));
  return model==='account.bank.statement'?[{id:9,...values,balance_start:changed?301:300,company_id:[1,'Example'],line_ids:[],eisledger_empty_journal_id:[7,'Bank']}]:[];
 },null,'bank.import');
 if(changed)await assert.rejects(services.rpc('res.company','read',[[1],['name']]),/prior_accounting_mutations_require_reconciliation/);
 else await services.rpc('res.company','read',[[1],['name']]);
 assert.equal(f.registry.history('source').some(e=>e.type==='accounting_rpc_result'&&e.payload.recovered),!changed);
});
