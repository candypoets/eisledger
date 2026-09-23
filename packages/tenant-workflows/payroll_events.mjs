import {stageServices,sourceDocument,tenantDocuments,requireRpc,ensureAccountingCase} from './accounting_services.mjs';
import * as execution from './payroll_execution.mjs';
import {payrollMonths,payrollRegisterScope} from './payroll_scope.mjs';
import {getEvent} from '../workflow-runtime/index.mjs';
export const payrollDependencies=Object.freeze(['document.classified','document.archived','payroll.prepared','accounting.configuration_updated','payroll.identity_resolved','payroll.register_routed']);
const supportKinds=new Set(['company_information','tax_card','employer','acd_employer','aaa_notice']);
function inputs(ctx){const primary=sourceDocument(ctx),all=tenantDocuments(ctx.registry),contractId=ctx.event.content.employeeEventId?getEvent(ctx.registry,ctx.event.content.employeeEventId)?.content.documentId:null;
 const documents=[primary,...all.filter(d=>d.id!==primary.id&&(d.id===contractId||supportKinds.has(d.kind)))];
 for(const d of documents)ctx.registry.linkCases(d.intakeCaseId,ctx.event.caseId,'accounting_source');return documents;}
const checkpointOwners=new Set(['payroll.configuration_resolved','payroll.payslip_requested']);
function checkpoint(ctx){
 const {checkpoint:direct,checkpointEventId}=ctx.event.content;
 if(!checkpointEventId)return direct;
 const owner=getEvent(ctx.registry,checkpointEventId);
 if(direct||!owner||owner.bucket!=='finalized'||!checkpointOwners.has(owner.kind)||owner.caseId!==ctx.event.caseId||owner.content.documentId!==ctx.event.content.documentId||owner.content.sourceHash!==ctx.event.content.sourceHash||!owner.content.checkpoint)
  ctx.fail('payroll_checkpoint_reference_invalid',{owner:'internal_review'});
 return owner.content.checkpoint;
}
function args(ctx,node){requireRpc(ctx);const retained=checkpoint(ctx);return {...stageServices(ctx,node),...ctx.event.content,checkpoint:retained,documents:inputs(ctx),tenant:ctx.registry.identity.tenantId,companyId:ctx.registry.identity.companyId,workspace:ctx.services.workspace};}
function stop(ctx,result){
 const reason=result.reason??'payroll_native_preparation_requires_resolution';
 // Attachment fan-out is concurrent. A contract can reach identity matching
 // before the company profile has been archived; this is a dependency wait,
 // not an employee-identity failure. The fixed document.archived subscription
 // wakes it once the support source arrives.
 if(reason==='employee_identity_missing'&&!result.state?.documents?.some(d=>d.kind==='company_information')&&
    result.state?.handoffs?.some(h=>h.node==='match:company'&&h.reason==='required_identity_or_scope_facts_missing'))
  ctx.park('payroll_company_source_pending',{owner:'internal_workflow',details:result});
 if(result.review)ctx.fail(reason,{owner:'internal_review',diagnostic:result});
 if(result.waitingForPeriod)ctx.park(reason,{owner:'internal_workflow',details:result});
 const intervention=result.state?.handoffs?.some(h=>['conflicting','unsupported'].includes(h.evidenceStatus)||['invalid_typed_response','packet_exceeds_context_budget','evaluator_error_stop'].includes(h.reason)||h.issues?.some(i=>i.reason==='AMBIGUOUS'));
 if(intervention)ctx.fail(reason,{owner:'internal_review',diagnostic:result});
 ctx.park(reason,{owner:'internal_workflow',details:result});
}
function usedEvidence(checkpoint){const selected=new Set(Object.values(checkpoint?.state?.facts??{}).filter(f=>f.usable).map(f=>f.source?.doc));return (checkpoint?.state?.documents??[]).filter(d=>selected.has(d.id)).map(d=>({documentId:d.sourceOccurrenceId,sha256:d.sourceSha256}));}
function resolutionTags(ctx,content){const runId=ctx.services.runId;if(!runId||ctx.event.tags?.run_id===runId)return null;return {run_id:runId,resolved_event_id:ctx.event.id,unblocked_by:usedEvidence(content.checkpoint??checkpoint(ctx)).map(d=>d.documentId)};}
async function next(ctx,kind,content){
 const output={...ctx.event.content,...content};
 const tags=resolutionTags(ctx,output);
 if(Object.hasOwn(content,'checkpoint'))delete output.checkpointEventId;
 else if(output.checkpoint&&checkpointOwners.has(ctx.event.kind)){
  // The parent and child disposition is atomic; children can only resolve this
  // immutable checkpoint after its owner has finalized. No mutable side store.
  delete output.checkpoint;output.checkpointEventId=ctx.event.id;
 }
 await ctx.enqueue(kind,output,{dependencies:payrollDependencies,...(tags?{tags}:{})});await ctx.finalize();
}
export async function payrollReceived(ctx){
 const document=sourceDocument(ctx);
 if(/\bcorrection\b/i.test(document.text)&&/\bEMP-[A-Z0-9]+\b/i.test(document.text)&&/\bbonus\b/i.test(document.text))
  ctx.park('payroll_correction_requires_period_recovery',{owner:'internal_workflow',sourceDocumentId:document.id,sourceHash:document.sourceSha256});
 // An amendment can identify its employee by a retained contract reference
 // without repeating the person's legal name or social identifier. Resolve
 // that reference against a previously verified employee event before asking
 // the ordinary new-contract extractor to establish a second identity.
 if(/\bcontract amendment\b/i.test(document.text)){
  const aliases=[...new Set(document.text.match(/\bEMP-[A-Z0-9]+\b/gi)??[])];
  if(aliases.length===1){
   const alias=aliases[0].toUpperCase(),documents=tenantDocuments(ctx.registry);
   const candidates=ctx.registry.all("SELECT id,content FROM domain_events WHERE kind='payroll.employee_recorded' AND bucket='finalized' ORDER BY rowid").flatMap(row=>{
    const content=JSON.parse(row.content),source=documents.find(d=>d.id===content.documentId),employee=content.checkpoint?.state?.records?.employee;
    return source&&employee?.id&&new RegExp(`\\b${alias}\\b`,'i').test(source.text)?[{eventId:row.id,employeeId:employee.id,contractDocumentId:source.id}]:[];
   });
   if(candidates.length===1){
    const native=await requireRpc(ctx)('hr.contract','search_read',[[['company_id','=',ctx.registry.identity.companyId],['employee_id','=',candidates[0].employeeId]]],{fields:['id','employee_id','company_id','date_start','date_end','state','wage'],limit:3});
    if(!native.length)ctx.park('payroll_amendment_awaits_base_contract',{owner:'internal_workflow',sourceDocumentId:document.id,sourceHash:document.sourceSha256,alias,...candidates[0]});
    ctx.fail('payroll_amendment_native_application_gap',{owner:'internal_review',sourceDocumentId:document.id,sourceHash:document.sourceSha256,alias,...candidates[0],nativeContractIds:native.map(row=>row.id)});
   }
  }
 }
 if(payrollMonths(document).length){
  const documents=tenantDocuments(ctx.registry),candidates=[...new Map(ctx.registry.all("SELECT id,content FROM domain_events WHERE kind='payroll.employee_recorded' ORDER BY rowid").map(row=>{
   const content=JSON.parse(row.content),employee=content.checkpoint?.state?.records?.employee,source=documents.find(d=>d.id===content.documentId);
   return employee?.id&&source?[employee.id,{key:'employee_'+employee.id,employeeId:employee.id,employeeName:employee.record?.name,eventId:row.id,source}]:[null,null];
  }).filter(([key])=>key!==null)).values()];
  const scope=await payrollRegisterScope({document,candidates,jev:stageServices(ctx,'payroll_register_scope').jev});
  if(scope.kind==='period'){
   if(!scope.period)ctx.park(scope.reason,{owner:'client',request:'Please identify the payroll period covered by this register.'});
   for(const candidate of scope.selected){
    const id=`${ctx.event.id}_employee_${candidate.employeeId}`;
    const caseId=ensureAccountingCase(ctx.registry,{kind:'payroll',caseId:`${ctx.event.caseId}:employee:${candidate.employeeId}`,sourceIds:[document.id,candidate.source.id],intakeCaseId:ctx.event.caseId});
    if(!getEvent(ctx.registry,id))await ctx.enqueue('payroll.employee_period_requested',{documentId:document.id,sourceHash:document.sourceSha256,employeeEventId:candidate.eventId,payrollScope:{...scope.period,contractDocumentId:candidate.source.id}},{id,caseId,dependencies:payrollDependencies,durable:true});
   }
   if(!scope.complete)ctx.park('payroll_register_employee_identity_required',{owner:'client',request:'Please provide employment identity evidence for the employees in this payroll register who cannot yet be linked to a retained employee record.'});
   await ctx.enqueue('payroll.register_routed',{documentId:document.id,sourceHash:document.sourceSha256,period:scope.period,employeeEventIds:scope.selected.map(c=>c.eventId)},{dependencies:[]});await ctx.finalize();return;
  }
  if(scope.kind==='correction')ctx.park('payroll_correction_requires_period_recovery',{owner:'internal_workflow'});
 }
 const result=await execution.payrollIdentity(args(ctx,'payroll_identity'));if(result.status!=='identity_resolved')stop(ctx,result);await next(ctx,'payroll.identity_resolved',{checkpoint:result.checkpoint,sourceHash:ctx.event.content.sourceHash??document.sourceSha256});
}
export async function payrollIdentityResolved(ctx){const result=await execution.payrollEmployee(args(ctx,'payroll_employee'));if(result.status!=='employee_recorded')stop(ctx,result);await next(ctx,'payroll.employee_recorded',{checkpoint:result.checkpoint});}
export async function payrollEmployeeRecorded(ctx){
 if(!ctx.event.content.checkpoint?.state?.facts?.period_start?.usable){
  const routed=ctx.registry.all("SELECT id,content FROM domain_events WHERE kind='payroll.register_routed' AND bucket='finalized'").map(row=>({...row,content:JSON.parse(row.content)})).find(row=>row.content.employeeEventIds.includes(ctx.event.id));
  if(routed){const employeeId=ctx.event.content.checkpoint.state.records.employee.id;
   await ctx.enqueue('payroll.employee_evidence_recorded',{employeeId,records:[{model:'hr.employee',id:employeeId}],periodWorkRoutedBy:routed.id},{dependencies:[],tags:{run_id:ctx.services.runId??ctx.event.tags.run_id,resolved_event_id:ctx.event.id,unblocked_by:[{eventId:routed.id,documentId:routed.content.documentId,sha256:routed.content.sourceHash}]}});await ctx.finalize();return;
  }
 }
 const result=await execution.payrollConfiguration(args(ctx,'payroll_configuration'));if(result.status!=='configuration_resolved')stop(ctx,result);await next(ctx,'payroll.configuration_resolved',{checkpoint:result.checkpoint,facts:result.facts,index:0});
}
export async function payrollEmployeePeriodRequested(ctx){
 const employee=getEvent(ctx.registry,ctx.event.content.employeeEventId);
 if(employee?.kind!=='payroll.employee_recorded'||!employee.content.checkpoint?.state?.records?.employee?.id)ctx.fail('payroll_retained_employee_unavailable',{owner:'internal_review'});
 const result=await execution.payrollConfiguration({...args(ctx,'payroll_configuration'),checkpoint:employee.content.checkpoint});
 if(result.status!=='configuration_resolved')stop(ctx,result);
 await next(ctx,'payroll.configuration_resolved',{checkpoint:result.checkpoint,facts:result.facts,index:0});
}
export async function payrollConfigurationResolved(ctx){
 const retained=checkpoint(ctx),{index=0}=ctx.event.content;
 if(!retained?.compiled?.rpcPlan?.steps)ctx.fail('payroll_source_configuration_unavailable',{owner:'internal_review'});
 const kind=index<retained.compiled.rpcPlan.steps.length?'payroll.input_requested':'payroll.posting_configuration_requested';await next(ctx,kind,{});
}
export async function payrollInputRequested(ctx){
 const result=await execution.payrollInputOperation(args(ctx,`payroll_input_${ctx.event.content.index}`)),index=ctx.event.content.index+1;
 await next(ctx,index<checkpoint(ctx).compiled.rpcPlan.steps.length?'payroll.input_requested':'payroll.posting_configuration_requested',{facts:result.facts,index});
}
export async function payrollPostingConfigurationRequested(ctx){const postingConfiguration=await execution.payrollPostingConfiguration(args(ctx,'payroll_posting_configuration'));await next(ctx,'payroll.period_requested',{postingConfiguration});}
export async function payrollPeriodRequested(ctx){const result=await execution.payrollPeriod(args(ctx,'payroll_period'));if(result.status!=='period_recorded')stop(ctx,result);await next(ctx,'payroll.payslip_requested',result);}
export async function payrollPayslipRequested(ctx){const result=await execution.payrollPayslip(args(ctx,'payroll_payslip'));await next(ctx,'payroll.preparation_requested',result);}
export async function payrollPreparationRequested(ctx){const result=await execution.payrollPrepare(args(ctx,'payroll_preparation'));if(result.status!=='prepared')stop(ctx,result);await next(ctx,'payroll.review_package_requested',{continuation:result});}
export async function payrollReviewPackageRequested(ctx){
 const result=await execution.payrollReviewPackage(args(ctx,'payroll_review_package'));if(result.status!=='prepared')stop(ctx,result);
 const records=(result.continuation.finalInspection?.cases??[]).flatMap(c=>c.payslip?[{model:'hr.payslip',id:c.payslip.id,state:c.payslip.state},{model:'eisledger.lu.payroll.case',id:c.id,state:c.preparation_state}]:[]);
 await ctx.enqueue('payroll.prepared',{documentId:ctx.event.content.documentId,sourceHash:ctx.event.content.sourceHash,result,records,artifactRequirements:['payslip','payroll_review_package'],evidence:usedEvidence(checkpoint(ctx))},{dependencies:[]});await ctx.finalize();
}
export const payrollCatalog={
 'payroll.employee_period_requested':{version:'2',handler:payrollEmployeePeriodRequested,dependencies:payrollDependencies,description:'Prepare one register month for one previously verified employee.'},
 'payroll.register_routed':{terminal:true,description:'Register scope resolved into independently scheduled employee periods; not a payroll calculation outcome.'},
 'payroll.employee_evidence_recorded':{terminal:true,description:'Retained employee identity is linked to separate period work.'},
 'payroll_inputs.received':{version:'4',handler:payrollReceived,dependencies:payrollDependencies,description:'Resolve source-backed payroll company and employee identity.'},
 'payroll.identity_resolved':{version:'2',handler:payrollIdentityResolved,dependencies:payrollDependencies,description:'Record and verify employee identity.'},
 'payroll.employee_recorded':{version:'2',handler:payrollEmployeeRecorded,dependencies:payrollDependencies,description:'Resolve contract, tax card and source configuration.'},
 'payroll.configuration_resolved':{version:'3',handler:payrollConfigurationResolved,dependencies:payrollDependencies,description:'Publish the first source-backed native input operation.'},
 'payroll.input_requested':{version:'2',handler:payrollInputRequested,dependencies:payrollDependencies,description:'Execute one source-backed input mutation with durable recovery and native read-back.'},
 'payroll.posting_configuration_requested':{version:'3',handler:payrollPostingConfigurationRequested,dependencies:payrollDependencies,description:'Resolve and verify payroll posting accounts and journal.'},
 'payroll.period_requested':{version:'2',handler:payrollPeriodRequested,dependencies:payrollDependencies,description:'Validate source period inputs and establish native payroll case identity.'},
 'payroll.payslip_requested':{version:'2',handler:payrollPayslipRequested,dependencies:payrollDependencies,description:'Record or recover and verify native payslip source inputs.'},
 'payroll.preparation_requested':{version:'2',handler:payrollPreparationRequested,dependencies:payrollDependencies,description:'Ask Odoo to calculate and verify the preparation attempt.'},
 'payroll.review_package_requested':{version:'2',handler:payrollReviewPackageRequested,dependencies:payrollDependencies,description:'Build and verify the native payroll review package.'},
 'payroll.prepared':{terminal:true,description:'Verified native payroll preparation; generated files are exported in the vault phase.'},
};
