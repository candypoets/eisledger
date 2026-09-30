import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync,readFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {Registry,defineEventCatalog,upsertEvent,runEventLoop,getEvent,listEvents} from '../workflow-runtime/index.mjs';
import {correspondenceSnapshot,validateClarificationRequests} from './correspondence.mjs';
import {correspondenceRequested} from './correspondence_events.mjs';

const question='Which currency is invoice 028 issued in?';
const clarification={event_id:'invoice',missing_fact:'Invoice currency',why_needed:'Required to create the bill',question,evidence_event_ids:['invoice','source']};

test('final correspondence receives blocked evidence and saves new clarification without rerunning accounting',async t=>{
 const workspace=mkdtempSync(join(tmpdir(),'correspondence-clarification-'));
 const registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'test',ledgerId:'test',companyId:1});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 registry.createCase({caseId:'mail',workflow:'mail',version:'1'});
 registry.createCase({caseId:'document',workflow:'document',version:'1'});
 registry.createCase({caseId:'invoice-case',workflow:'invoice',version:'1',data:{sourceIds:['document']}});
 registry.addExtraction({documentId:'document',sourceHash:'a'.repeat(64),text:'Invoice 028\nSupplier Example\nAmount 100',provenance:{sourcePath:'source.pdf'}});
 registry.event('invoice-case','accounting_rpc_rejected',{model:'res.company',method:'write',reason:'Invalid VAT number'});
 let executions=0,drafts=0;
 const diagnostic={unresolved:[{stage:'tax',reason:'tax_treatment_ambiguous',decision:{confidence:.6,probabilities:{AMBIGUOUS:.6,t_51:.4}}}],decisionContext:{company:{name:'Tenant'},facts:{reference:{value:'028'},total:{value:'100'}},taxContext:{supplyKind:'services'}}};
 const catalog=defineEventCatalog({'email.received':{terminal:true},'document.archived':{terminal:true},'invoice.extracted':{handler:ctx=>{executions++;ctx.fail('invoice_jev_assessment_unresolved',{owner:'internal_review',diagnostic});}},'correspondence.requested':{handler:correspondenceRequested},'correspondence.drafted':{terminal:true}});
 const add=event=>upsertEvent(registry,{...event,tags:{run_id:'run'}},{catalog,actor:'test'});
 const job={id:'run',message:{external_message_id:'test-message',body:'Please record this invoice.',subject:'Invoice'}};
 add({id:'mail',caseId:'mail',kind:'email.received',content:{message:job.message}});
 add({id:'source',caseId:'document',kind:'document.archived',content:{documentId:'document'}});
 add({id:'invoice',caseId:'invoice-case',parentId:'mail',kind:'invoice.extracted',content:{documentId:'document',facts:{reference:{value:'028'}}}});
 await runEventLoop(registry,catalog,{actor:'job:run',services:{workspace}});
 const before=getEvent(registry,'invoice');
 const snapshot=correspondenceSnapshot(registry,{job,mailCaseId:'mail',currentCaseIds:['mail','invoice-case']});
 assert.deepEqual(snapshot.events.find(e=>e.id==='invoice').detail.diagnostic,diagnostic);
 assert.deepEqual(snapshot.attempts.find(a=>a.eventId==='invoice'&&a.outcome==='failed').detail.diagnostic,diagnostic);
 assert.match(snapshot.blockedCases[0].sources[0].text,/Amount 100/);
 assert.equal(snapshot.blockedCases[0].accountingDiagnostics[0].payload.reason,'Invalid VAT number');
 assert.equal(snapshot.blockedCases[0].detail.diagnostic.unresolved[0].decision.confidence,.6);
 assert.deepEqual(snapshot.clientRequests,[]);
 add({id:'reply',caseId:'mail',kind:'correspondence.requested',content:{job,mailCaseId:'mail',currentCaseIds:['mail','invoice-case']}});
 const services={workspace,draftReply:async({snapshot})=>{
  drafts++;assert.equal(snapshot.blockedCases[0].detail.diagnostic.decisionContext.taxContext.supplyKind,'services');
  return {outcome:'drafted',subject:'Your invoice',body:question,addressed_requests:[],goal_document_requests:[],clarification_requests:[clarification]};
 }};
 await runEventLoop(registry,catalog,{actor:'job:run',services});
 assert.equal(getEvent(registry,'reply').bucket,'finalized');
 assert.deepEqual(getEvent(registry,'invoice'),before);
 const [draft]=listEvents(registry,{kind:'correspondence.drafted'});
 assert.deepEqual(draft.content.clarificationRequests,[clarification]);
 assert.deepEqual(JSON.parse(readFileSync(draft.content.replyPath)).clarification_requests,[clarification]);
 await runEventLoop(registry,catalog,{actor:'job:run',services});
 assert.equal(executions,1);assert.equal(drafts,1);
});

test('clarification validation rejects invented/resolved case references and hidden questions',()=>{
 const snapshot={blockedCases:[{eventId:'invoice'}],events:[{id:'invoice'},{id:'source'},{id:'posted'}]};
 const reply={body:question,clarification_requests:[clarification]};
 assert.deepEqual(validateClarificationRequests(reply,snapshot),[clarification]);
 for(const change of [{event_id:'posted'},{evidence_event_ids:['invented']},{question:'A different question?'},{missing_fact:''}]){
  assert.throws(()=>validateClarificationRequests({...reply,clarification_requests:[{...clarification,...change}]},snapshot),/provenance/);
 }
 assert.throws(()=>validateClarificationRequests({...reply,clarification_requests:[clarification,clarification]},snapshot),/Duplicate/);
 assert.deepEqual(validateClarificationRequests({body:'Internal processing remains incomplete',clarification_requests:[]},snapshot),[]);
});
