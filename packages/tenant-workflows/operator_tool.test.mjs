import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync,mkdirSync,writeFileSync,readFileSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry,upsertEvent,getEvent,runEventLoop,defineEventCatalog} from '../workflow-runtime/index.mjs';
import {textHash} from '../workflow-runtime/registry.mjs';
import {operatorUpdateRequested,respectOperatorResolution} from './operator_tool.mjs';
import {correspondenceSnapshot} from './correspondence.mjs';
import {vaultPlan} from './vault_events.mjs';
import {documentArchive} from './document_archive.mjs';
import {registerDocument} from './document_intake.mjs';

test('verified company enrichment refreshes case context while retaining source evidence',t=>{
 const root=mkdtempSync(join(tmpdir(),'hybrid-context-'));
 const registry=new Registry({path:join(root,'registry.sqlite'),tenantId:'tenant',ledgerId:'ledger',companyId:1});
 t.after(()=>{registry.close();rmSync(root,{recursive:true,force:true});});
 const source={messageId:'<mail>',sourcePath:'inbox/invoice.pdf',sourceHash:textHash('invoice'),text:'invoice',company:{name:'Example'}};
 const id=registerDocument(registry,source);const evidence=registry.evidence(id),revision=registry.case(id).revision;
 assert.throws(()=>registerDocument(registry,{...source,company:{name:'Example',vat:'LU123'}}),/context migration/);
 registerDocument(registry,{...source,company:{name:'Example',vat:'LU123'},allowCompanyRefresh:true});
 assert.equal(registry.case(id).data.company.vat,'LU123');
 assert.deepEqual(registry.evidence(id),evidence);
 assert.equal(registry.case(id).revision,revision+1);
});

test('vault requests keep legacy identity and refresh after operator changes',async()=>{
 const emitted=[];
 const ctx={registry:{all:()=>[]},event:{content:{}},services:{runId:'job',job:{vault_requests:[{kind:'vat',policy:'ledger_activity'}]}},
  enqueue:(kind,content,options)=>emitted.push({kind,content,...options}),finalize:()=>{},fail:reason=>{throw Error(reason);}};
 await vaultPlan(ctx);const legacy=emitted.at(-1).id;
 ctx.services.operatorPlan={receipt_revision:'first'};await vaultPlan(ctx);const first=emitted.at(-1).id;
 ctx.services.operatorPlan={receipt_revision:'changed'};await vaultPlan(ctx);const changed=emitted.at(-1).id;
 assert.notEqual(first,legacy);assert.notEqual(changed,first);
 delete ctx.services.operatorPlan;await vaultPlan(ctx);assert.equal(emitted.at(-1).id,legacy);
});

test('operator native read-back publishes a new outcome without rewriting the blocked envelope',async t=>{
 const root=mkdtempSync(join(tmpdir(),'hybrid-operator-'));
 const registry=new Registry({path:join(root,'registry.sqlite'),tenantId:'tenant',ledgerId:'ledger',companyId:1});
 t.after(()=>{registry.close();rmSync(root,{recursive:true,force:true});});
 const job={id:'job',message:{external_message_id:'<example>',attachments:[]}};
 const mail='mail:'+textHash('<example>');registry.createCase({caseId:mail,workflow:'mail',version:'1'});
 const sha=textHash('Margin sale source');
 mkdirSync(join(root,'inbox'));writeFileSync(join(root,'inbox/source.pdf'),'Margin sale source');
 const extraction=registry.addExtraction({sourceHash:sha,text:'Margin sale source',provenance:{sourcePath:'inbox/source.pdf'}});
 const catalog=defineEventCatalog({'email.received':{terminal:true},'invoice.extracted':{handler:ctx=>ctx.park('unsupported_margin')},
  'document.archived':{terminal:true},'accounting.operator_update_requested':{handler:operatorUpdateRequested},'accounting.operator_recorded':{terminal:true},
  'accounting.ledger_adjusted':{terminal:true},'accounting.configuration_updated':{terminal:true},'invoice.company_updated':{terminal:true}});
 upsertEvent(registry,{id:mail,kind:'email.received',caseId:mail,content:{message:job.message}},{catalog});
 upsertEvent(registry,{id:'invoice',kind:'invoice.extracted',caseId:mail,tags:{run_id:'older'},content:{documentId:extraction.documentId}},{catalog});
 await runEventLoop(registry,catalog,{actor:'setup'});const original=getEvent(registry,'invoice');
 upsertEvent(registry,{id:'operator',kind:'accounting.operator_update_requested',caseId:mail,parentId:mail,tags:{run_id:job.id},
  content:{records:[{model:'account.move',id:7,source_hashes:[sha],resolved_keys:[textHash('invoice').slice(0,12)]}]}},{catalog});
 const services={job,archive:documentArchive(root),rpc:async(model,method,args)=>[{id:7,company_id:[1,'Example'],state:'posted',amount_total:12500,amount_tax:435.90,write_date:'native'}]};
 await runEventLoop(registry,catalog,{actor:'job:job',services});
 const after=getEvent(registry,'invoice');
 assert.deepEqual(after.content,original.content);assert.deepEqual(after.tags,original.tags);assert.equal(after.bucket,'replayable');
 const outcome=registry.all("SELECT content FROM domain_events WHERE kind='accounting.operator_recorded'").map(r=>JSON.parse(r.content))[0];
 const archived=registry.all("SELECT content FROM domain_events WHERE kind='document.archived'").map(r=>JSON.parse(r.content))[0];
 assert.equal(readFileSync(join(root,archived.path),'utf8'),'Margin sale source');
 assert.equal(archived.sha256,sha);
 assert.equal(outcome.records[0].amount_tax,435.90);assert.deepEqual(outcome.resolvedEventIds,['invoice']);
 const snapshot=correspondenceSnapshot(registry,{job,mailCaseId:mail});
 assert.equal(snapshot.blockedCases.some(c=>c.eventId==='invoice'),false);
 assert.equal(snapshot.accounting.records[0].id,7);
 let reran=false;
 await respectOperatorResolution(()=>{reran=true;})({registry,event:after,finalize:()=>{}});
 assert.equal(reran,false,'Resolved exceptions must not repeat native writes after dependency wakeups');
 const period={...after,kind:'document.period_required'};
 let periodOutput=null;
 await respectOperatorResolution(ctx=>{ctx.enqueue('document.period_resolved',{documentId:extraction.documentId});ctx.finalize();})({
  registry,event:period,enqueue:(kind,content)=>{periodOutput={kind,content};},finalize:()=>{}});
 assert.equal(periodOutput.kind,'document.period_resolved','Native posting cannot bypass source-period propagation');
 // The next email can reference this source again without replacing its envelope.
 const laterJob={id:'later-job',message:{external_message_id:'<later>'}};
 const laterMail='mail:'+textHash('<later>');
 registry.createCase({caseId:laterMail,workflow:'mail',version:'1'});
 upsertEvent(registry,{id:laterMail,kind:'email.received',caseId:laterMail,content:{}},{catalog});
 const archiveId=`operator:archive:${extraction.documentId}:${sha}`;
 const originalArchive=getEvent(registry,archiveId);
 upsertEvent(registry,{id:'later-publication',kind:'accounting.operator_update_requested',caseId:laterMail,
  content:{records:[{model:'account.move',id:7,source_hashes:[sha]}]}},{catalog});
 await runEventLoop(registry,catalog,{actor:'job:later-job',services:{...services,job:laterJob}});
 assert.equal(getEvent(registry,'later-publication').bucket,'finalized');
 assert.deepEqual(getEvent(registry,archiveId),originalArchive);
 const laterOutcome=registry.all("SELECT tags FROM domain_events WHERE kind='accounting.operator_recorded' AND case_id=?",laterMail);
 assert.equal(laterOutcome.length,1);
 assert.equal(JSON.parse(laterOutcome[0].tags).run_id,'later-job');
});

test('publication tolerates an exception completed by ordinary dispatch before read-back',async t=>{
 const root=mkdtempSync(join(tmpdir(),'hybrid-publication-race-'));
 const registry=new Registry({path:join(root,'registry.sqlite'),tenantId:'tenant',ledgerId:'ledger',companyId:1});
 t.after(()=>{registry.close();rmSync(root,{recursive:true,force:true});});
 const job={id:'job',message:{external_message_id:'<completed>'}};
 const mail='mail:'+textHash('<completed>');registry.createCase({caseId:mail,workflow:'mail',version:'1'});
 const sha=textHash('invoice');registry.addExtraction({sourceHash:sha,text:'invoice',provenance:{sourcePath:'inbox/invoice.pdf'}});
 const catalog=defineEventCatalog({'email.received':{terminal:true},'invoice.completed':{terminal:true},
  'accounting.operator_update_requested':{handler:operatorUpdateRequested},'accounting.operator_recorded':{terminal:true},'accounting.ledger_adjusted':{terminal:true}});
 upsertEvent(registry,{id:mail,kind:'email.received',caseId:mail,content:{}},{catalog});
 upsertEvent(registry,{id:'finished',kind:'invoice.completed',caseId:mail,content:{}},{catalog});
 await runEventLoop(registry,catalog,{actor:'setup'});
 upsertEvent(registry,{id:'publish',kind:'accounting.operator_update_requested',caseId:mail,
  content:{records:[{model:'account.move',id:7,source_hashes:[sha],resolved_keys:['finished']}]}},{catalog});
 await runEventLoop(registry,catalog,{actor:'job',services:{job,rpc:async()=>[{id:7,company_id:[1,'Tenant'],state:'posted'}]}});
 assert.equal(getEvent(registry,'publish').bucket,'finalized');
 const outcome=registry.all("SELECT content FROM domain_events WHERE kind='accounting.operator_recorded'").map(r=>JSON.parse(r.content))[0];
 assert.deepEqual(outcome.resolvedEventIds,[]);assert.deepEqual(outcome.alreadyResolvedEventIds,['finished']);
 assert.equal(getEvent(registry,'finished').bucket,'finalized');
});
