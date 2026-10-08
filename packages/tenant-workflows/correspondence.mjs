import {eventAttempts,getEvent} from '../workflow-runtime/index.mjs';
import {hash} from '../workflow-runtime/registry.mjs';

// A read view built inside the final correspondence handler. It is never an
// execution state machine or a separately scheduled summary task.
export function correspondenceSnapshot(registry,{job,mailCaseId,currentCaseIds=[]}){
 const events=registry.all('SELECT id FROM domain_events ORDER BY rowid').map(r=>getEvent(registry,r.id));
 const touched=new Set(registry.all('SELECT DISTINCT event_id FROM event_attempts WHERE actor=?',`job:${job.id}`).map(r=>r.event_id));
 const current=events.filter(e=>e.tags?.run_id===job.id||touched.has(e.id));
 const latest=new Map();
 for(const e of events)if(['document.received','document.classified','email.evidence_import','bank.unmatched_finding'].includes(e.kind))latest.set(`${e.kind}:${e.kind==='bank.unmatched_finding'?'account':e.caseId}`,e.id);
 const resolvedByOperator=new Set(events.filter(e=>e.kind==='accounting.operator_recorded'&&e.bucket==='finalized').flatMap(e=>e.content.resolvedEventIds??[]));
 const active=e=>(e.kind==='document.period_required'||!resolvedByOperator.has(e.id))&&(e.kind!=='document.review_required'||latest.get(`document.classified:${e.caseId}`)===e.parentId)&&(!latest.has(`${e.kind}:${e.kind==='bank.unmatched_finding'?'account':e.caseId}`)||latest.get(`${e.kind}:${e.kind==='bank.unmatched_finding'?'account':e.caseId}`)===e.id);
 const pending=events.filter(e=>e.bucket==='replayable'&&active(e));
 const failed=events.filter(e=>e.bucket==='failed'&&active(e)&&e.kind!=='correspondence.requested');
 const clientRequests=pending.filter(e=>e.detail?.owner==='client'&&typeof e.detail.request==='string').map(e=>({caseId:e.caseId??e.id,nodeId:e.id,request:e.detail.request,eventId:e.id}));
 // Historical findings remain evidence, but only this run's latest completed
 // review may request documents. A failed refresh cannot reissue stale requests.
 const review=events.filter(e=>e.kind==='vault.unmatched_review'&&e.tags.run_id===job.id).at(-1);
 const unmatched=review?.bucket==='finalized'?events.filter(e=>e.kind==='bank.unmatched_finding'&&e.bucket==='finalized'&&e.parentId===review.id).at(-1):null;
 const missingSupport=(unmatched?.content.findings??[]).filter(f=>!f.owner||f.owner==='client');
 if(missingSupport.length)clientRequests.push({caseId:unmatched.caseId??unmatched.id,nodeId:unmatched.id,eventId:unmatched.id,
  request:'Please provide supporting documents or clarify the nature of the remaining unmatched bank transactions. They may include invoice payments, fees, transfers, or other items.',findings:missingSupport});
 const records=[...new Map(current.flatMap(e=>e.content.records??e.content.output?.records??[]).map(r=>[`${r.model}:${r.id}`,r])).values()];
 const reconciliations=current.filter(e=>e.kind.endsWith('.reconciled')&&e.bucket==='finalized').map(e=>{
  const value=e.content,fee=value.reconciliation?.settlement_fee;
  const posted=events.find(p=>p.kind.endsWith('.posted')&&p.content.result?.posted?.id===value.moveId)?.content.result.posted;
  return {eventId:e.id,moveId:value.moveId,invoiceRef:value.invoiceRef??value.settled?.ref??posted?.ref??null,
   bankLineId:value.bankLineId??null,status:value.status??value.reconciliation?.status??null,
   paymentState:value.settled?.payment_state??null,residual:value.settled?.amount_residual??null,
   ...(value.reconciliation?.settlement_allocation?{settlementAllocation:value.reconciliation.settlement_allocation}:{}),
   ...(fee?{feeAllocation:{accountId:fee.account_id,amount:fee.amount,currencyId:fee.currency_id},evidenceEventIds:fee.evidence.map(h=>h.eventId)}:{})};
 });
 const payrollCases=current.filter(e=>e.kind==='payroll.prepared').flatMap(e=>e.content.result?.continuation?.finalInspection?.cases??[]);
 const published=events.filter(e=>e.kind==='vault.artifact_published'&&e.bucket==='finalized');
 const byScope=new Map();for(const e of published)byScope.set(e.content.preparedEventId??hash(e.content.request??{event:e.id}),e);
 const artifacts=[...new Map([...byScope.values()].flatMap(e=>e.content.artifacts??[]).map(a=>[a.path,a])).values()];
 const routing=events.find(e=>e.kind==='email.routed'&&e.content.messageId===mailCaseId)?.content??getEvent(registry,mailCaseId)?.result??null;
 const mailInterpretation=events.findLast(e=>e.kind==='email.interpreted'&&e.content.source?.mailEventId===mailCaseId&&e.bucket==='finalized')?.content??null;
 const hints=events.filter(e=>['hint.recorded','hint.company_researched','hint.company_existing'].includes(e.kind)&&e.bucket==='finalized').map(e=>e.content);
 const sourceInventory=events.filter(e=>e.kind==='email.received'&&e.bucket==='finalized').flatMap(e=>
  (e.content.message?.attachments??[]).map(a=>({mailEventId:e.id,filename:a.filename,sha256:a.sha256,
    received:true,archived:events.some(x=>x.kind==='document.archived'&&x.bucket==='finalized'&&x.content.sha256===a.sha256)})));
 // Retain the failure context for final-agent judgment, without mutating the
 // blocked envelope or pretending a provider/classifier failure is client-owned.
 const blockedCases=[...pending,...failed].filter(e=>!e.kind.startsWith('correspondence.')).map(e=>{
  const sourceIds=[...new Set([e.content.documentId,...((e.caseId?registry.case(e.caseId).data?.sourceIds:[])??[])].filter(Boolean))];
  const sourceEventIds=events.filter(source=>source.id===e.id||(e.caseId&&source.caseId===e.caseId)||sourceIds.includes(source.caseId)||source.id===e.rootId).map(source=>source.id);
  const sources=sourceIds.flatMap(documentId=>registry.all('SELECT id FROM extractions WHERE document_id=? ORDER BY created_at,id',documentId)
   .map(row=>registry.extraction(row.id)).map(source=>({documentId,sourceHash:source.source_hash,text:source.text,provenance:source.provenance})));
  return {eventId:e.id,caseId:e.caseId??e.id,kind:e.kind,status:e.bucket,reason:e.reason,
   owner:e.detail?.owner??'internal_workflow',content:e.content,detail:e.detail,sourceEventIds,sources,
   accountingDiagnostics:e.caseId?registry.history(e.caseId).filter(item=>
    ['accounting_rpc_rejected','accounting_rpc_uncertain','read_failed'].includes(item.type)||
    (item.type==='read_completed'&&item.payload.descriptor?.method==='read'&&
     ['res.company','res.partner','account.move'].includes(item.payload.descriptor.model)))
    .map(item=>({type:item.type,payload:item.payload})):[]};
 });
 const internalBlockers=failed.map(e=>({caseId:e.caseId??e.id,nodeId:e.id,status:'failed',reason:e.reason,owner:e.detail?.owner??'internal_workflow',diagnosticEventId:e.id,detail:e.detail}));
 const accountingFollowUp=(unmatched?.content.findings??[]).filter(f=>f.owner==='internal_workflow');
 if(accountingFollowUp.length)internalBlockers.push({caseId:unmatched.caseId??unmatched.id,nodeId:unmatched.id,status:'pending',reason:'unmatched_bank_accounting_followup',owner:'internal_workflow',diagnosticEventId:unmatched.id,findings:accountingFollowUp});
 const cases=registry.all('SELECT id,workflow,version,revision FROM cases ORDER BY created_at,id').map(c=>({...c,nodes:events.filter(e=>e.caseId===c.id&&active(e)).map(e=>({id:e.id,branch:e.kind,status:e.bucket==='finalized'?'completed':e.bucket==='replayable'?'blocked':e.bucket,reason:e.reason,output:e.bucket==='finalized'?e.content:null})),events:events.filter(e=>e.caseId===c.id).map(e=>({id:e.id,kind:e.kind,bucket:e.bucket,reason:e.reason,dependencies:e.dependencies,tags:e.tags}))}));
 return {schemaVersion:2,tenantId:registry.identity.tenantId,jobId:job.id,mailCaseId,currentCaseIds,routing,cases,
  events:events.map(e=>({id:e.id,caseId:e.caseId,kind:e.kind,content:e.content,detail:e.detail,dependencies:e.dependencies,tags:e.tags,bucket:e.bucket,reason:e.reason,parentId:e.parentId})),
  attempts:current.flatMap(e=>eventAttempts(registry,e.id).map(a=>({...a,detail:a.detail}))),
  resolvedEarlier:current.filter(e=>e.tags?.resolved_event_id&&getEvent(registry,e.tags.resolved_event_id)?.tags?.run_id!==job.id).map(e=>({eventId:e.id,resolvedEventId:e.tags.resolved_event_id,evidence:e.tags.unblocked_by??[]})),
  administrativeCorrespondence:current.filter(e=>e.kind==='administrative_correspondence.interpreted'&&e.bucket==='finalized').map(e=>({eventId:e.id,...e.content})),
  clientRequests,internalBlockers,blockedCases,replayable:pending.map(e=>({eventId:e.id,caseId:e.caseId,kind:e.kind,reason:e.reason,dependencies:e.dependencies,tags:e.tags})),
  unmatchedFinding:unmatched?.content??null,accounting:{records,reconciliations,artifacts,payrollCases},mailInterpretation,hints,sourceInventory,
  archived:current.filter(e=>e.kind==='document.archived'&&e.bucket==='finalized').map(e=>({caseId:e.caseId,...e.content})),
  accountingComplete:!current.some(e=>['replayable','failed','ready'].includes(e.bucket)&&!e.kind.startsWith('correspondence.')),
  conversation:{messageId:job.message.external_message_id,subject:job.message.subject??'',body:job.message.body??'',
   sender:job.message.sender??null,senderDisplayName:job.message.sender_display_name??null},
  previousCorrespondence:events.filter(e=>e.kind==='correspondence.drafted').map(e=>e.content),previousDeliveries:job.previous_correspondence??[],
  delivery:routing?.route==='spam'?'suppress_spam':'reply',status:clientRequests.length?'needs_client_input':'bookkeeping_in_progress'};
}
export const SUPERSEDING_KINDS=new Set(['email.evidence_import','document.received','document.classified']);

export function currentCase(registry,caseId){
 const item=registry.case(caseId),events=registry.all('SELECT id FROM domain_events WHERE case_id=? ORDER BY rowid',caseId).map(r=>getEvent(registry,r.id));
 const nodes=new Map();
 for(const e of events){
  const id=e.kind==='document.received'?'classify':e.kind==='document.archived'?'archive':['document.classified','document.review_required','document.period_required','document.period_resolved'].includes(e.kind)?'readiness':e.kind;
  let output=e.content;
  if(id==='classify')output=events.find(x=>x.parentId===e.id&&x.kind==='document.classified')?.content.classification??e.result;
  nodes.set(id,{id,branch:e.kind,status:e.bucket==='finalized'?'completed':e.bucket==='replayable'?'blocked':e.detail?.statusHint??'failed',reason:e.reason,revision:item.revision,output:e.bucket==='finalized'?output:null,owner:e.detail?.owner??'internal_review',request:e.detail?.request??null});
  if(e.kind==='document.review_required')nodes.set(e.kind,{...nodes.get(id),id:e.kind});
 }
 return {...item,nodes:[...nodes.values()]};
}

// Validate provenance and shape, not accounting judgment. The final model owns
// the evidence-based conclusion that a client fact is missing.
export function validateClarificationRequests(reply,snapshot){
 const requests=reply.clarification_requests??[];
 if(!Array.isArray(requests)||requests.length>8)throw Error('Invalid clarification requests');
 const blocked=new Map((snapshot.blockedCases??[]).map(item=>[item.eventId,item]));
 const evidence=new Set((snapshot.events??[]).map(item=>item.id));
 const seen=new Set();
 for(const item of requests){
  if(!item||typeof item!=='object'||Object.keys(item).sort().join(',')!=='event_id,evidence_event_ids,missing_fact,question,why_needed'||
   !blocked.has(item.event_id)||!['missing_fact','question','why_needed'].every(key=>typeof item[key]==='string'&&item[key].trim()&&item[key].length<=1000)||
   !Array.isArray(item.evidence_event_ids)||!item.evidence_event_ids.length||item.evidence_event_ids.length>16||
   !item.evidence_event_ids.every(id=>evidence.has(id))||!reply.body.includes(item.question))throw Error('Invalid clarification request provenance');
  const key=JSON.stringify([item.event_id,item.missing_fact]);
  if(seen.has(key))throw Error('Duplicate clarification request');seen.add(key);
 }
 return requests;
}
