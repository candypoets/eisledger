import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry,upsertEvent,runEventLoop,replayEvent,getEvent,listEvents} from '../workflow-runtime/index.mjs';
import {registerDocument,digest} from './document_intake.mjs';
import {documentArchive} from './document_archive.mjs';
import {mutexes} from './accounting/workflows/concurrency.mjs';
import {eventCatalog} from './event_catalog.mjs';

for(const lostReply of [false,true])test(`posted POS revenue correction ${lostReply?'recovers a lost write reply':'changes only the source-backed account'}`,async t=>{
 const workspace=mkdtempSync(join(tmpdir(),'pos-account-correction-'));t.after(()=>rmSync(workspace,{force:true,recursive:true}));mkdirSync(join(workspace,'inbox'));
 const text='POS-05-4 bicycle accessory purchased for resale. VAT charged 17%.';writeFileSync(join(workspace,'inbox/receipt.txt'),text);
 const registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'test-tenant',ledgerId:'test-ledger',companyId:1});t.after(()=>registry.close());
 const documentCase=registerDocument(registry,{messageId:'message',sourcePath:'inbox/receipt.txt',sourceHash:digest(text),text,company:{name:'Shop SARL'}});
 const extraction=registry.evidence(documentCase)[0];registry.createCase({caseId:'account-correction',workflow:'account-correction',version:'1',data:{}});
 const content={moveId:10,lineId:20,expectedAccountId:30,targetAccountId:40,targetCode:'706100',sourceReference:'POS-05-4',documentId:extraction.document_id,extractionId:extraction.id,sourcePath:'inbox/receipt.txt',sourceHash:digest(text),expectedLine:{id:20,debit:0,credit:100,taxIds:[50]},originalTreatmentEventId:'old-treatment',interpretation:{decision:'selected',account_id:40,blocker:null,rationale:'The receipt says purchased for resale; 706100 is the native merchandise account.',evidence:[{document_id:extraction.document_id,quote:'bicycle accessory purchased for resale'}]}};
 upsertEvent(registry,{id:'correction',kind:'pos_receipt.account_reclassification_requested',caseId:'account-correction',content,tags:{run_id:'repair-run'}},{catalog:eventCatalog});
 const immutable=getEvent(registry,'correction');let account=30,writes=0,lose=lostReply;
 const rpc=async(model,method,args)=>{
  if(model==='account.move'&&method==='read')return [{id:10,company_id:[1,'Shop'],state:'posted',move_type:'out_receipt',ref:'POS-05-4',amount_total:117}];
  if(model==='account.account'&&method==='read')return args[0].map(id=>({id,company_id:[1,'Shop'],code:id===40?'706100':'702100',name:id===40?'Sales of merchandise':'Sales of finished goods',account_type:'income',deprecated:false}));
  if(model==='account.move.line'&&method==='read')return [{id:20,move_id:[10,'POS-05-4'],company_id:[1,'Shop'],account_id:[account,'Revenue'],debit:0,credit:100,tax_ids:[50],matched_debit_ids:[],matched_credit_ids:[]}];
  if(model==='account.move.line'&&method==='write'){
   writes++;assert.deepEqual(args,[[20],{account_id:40}]);account=40;
   if(lose){lose=false;throw Error('Transport response lost after native commit');}
   return true;
  }
  throw Error(`Unexpected ${model}.${method}`);
 };
 const services={workspace,runId:'repair-run',archive:documentArchive(workspace),rpc,withLock:mutexes()};
 await runEventLoop(registry,eventCatalog,{actor:'job:repair-run',services});
 if(lostReply){assert.equal(getEvent(registry,'correction').bucket,'failed');replayEvent(registry,'correction',{actor:'test',reason:'verified native recovery'});await runEventLoop(registry,eventCatalog,{actor:'job:repair-run',services});}
 assert.equal(writes,1);assert.equal(account,40);assert.equal(getEvent(registry,'correction').bucket,'finalized');
 for(const key of ['id','timestamp','kind','content','dependencies','tags'])assert.deepEqual(getEvent(registry,'correction')[key],immutable[key]);
 const outcome=listEvents(registry,{kind:'pos_receipt.account_reclassified'})[0];assert.equal(outcome.bucket,'finalized');assert.equal(outcome.content.accountCode,'706100');assert.equal(outcome.tags.resolved_event_id,'old-treatment');
});
