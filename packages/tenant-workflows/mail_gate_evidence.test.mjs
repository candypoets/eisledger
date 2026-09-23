import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {Registry,defineEventCatalog,upsertEvent,runEventLoop,getEvent} from '../workflow-runtime/index.mjs';
import {accountingRequested} from './mail_events.mjs';

const decisions={accountingWork:null,accountingQuestion:null,evidenceReply:null,correctExistingRecords:false,tvaPreparation:false,yearEndPreparation:false,financialReports:false};
const dependencies=['document.classified','document.archived','invoice.posted','bank_statement.completed','payroll.prepared'];
const fixture=t=>{
 const root=mkdtempSync(join(tmpdir(),'mail-gate-evidence-'));const registry=new Registry({path:join(root,'registry.sqlite'),tenantId:'test',ledgerId:'test',companyId:1});
 t.after(()=>{registry.close();rmSync(root,{recursive:true,force:true});});
 const catalog=defineEventCatalog({'email.received':{terminal:true},'email.accounting_requested':{handler:accountingRequested},
  'document.received':{terminal:true},'document.classified':{terminal:true},'document.archived':{terminal:true},
  'document.relationship_required':{handler:ctx=>ctx.park('companion_required')}});
 registry.createCase({caseId:'mail',workflow:'mail',version:'1'});
 registry.createCase({caseId:'document',workflow:'document',version:'1'});
 upsertEvent(registry,{id:'mail',kind:'email.received',caseId:'mail',content:{message:{attachments:[{filename:'status.pdf'}]}}},{catalog});
 upsertEvent(registry,{id:'document',kind:'document.received',parentId:'mail',caseId:'document',content:{documentId:'document'}},{catalog});
 upsertEvent(registry,{id:'gate',kind:'email.accounting_requested',parentId:'mail',caseId:'mail',content:{route:'accounting',decisions},dependencies},{catalog});
 const run=()=>runEventLoop(registry,catalog,{actor:'test',services:{rpc:async()=>[]}});
 return {registry,catalog,run};
};

test('evidence-only mail gate accepts a fully classified and archived supporting document',async t=>{
 const f=fixture(t);
 upsertEvent(f.registry,{id:'classified',kind:'document.classified',parentId:'document',caseId:'document',content:{classification:{kind:'supporting',reason:null}}},{catalog:f.catalog});
 upsertEvent(f.registry,{id:'archived',kind:'document.archived',parentId:'classified',caseId:'document',content:{documentId:'document'}},{catalog:f.catalog});
 await f.run();assert.equal(getEvent(f.registry,'gate').bucket,'finalized');
});

test('mail gate waits for supporting-source relationship and wakes on a new classification',async t=>{
 const f=fixture(t);
 upsertEvent(f.registry,{id:'uncertain',kind:'document.classified',parentId:'document',caseId:'document',content:{classification:{kind:'supporting',reason:'uncertain_classification'}}},{catalog:f.catalog});
 upsertEvent(f.registry,{id:'relationship',kind:'document.relationship_required',parentId:'uncertain',caseId:'document',content:{}},{catalog:f.catalog});
 await f.run();const before=getEvent(f.registry,'gate');assert.equal(before.bucket,'replayable');assert.equal(before.reason,'supporting_document_relationship_pending');
 upsertEvent(f.registry,{id:'resolved',kind:'document.classified',parentId:'relationship',caseId:'document',content:{classification:{kind:'supporting',reason:null}}},{catalog:f.catalog});
 upsertEvent(f.registry,{id:'resolved-archive',kind:'document.archived',parentId:'resolved',caseId:'document',content:{documentId:'document'}},{catalog:f.catalog});
 await f.run();const after=getEvent(f.registry,'gate');assert.equal(after.bucket,'finalized');assert.deepEqual(after.dependencies,before.dependencies);
});
