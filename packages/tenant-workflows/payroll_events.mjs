import {stageServices,sourceDocument,tenantDocuments,requireRpc} from './accounting_services.mjs';
import * as execution from './payroll_execution.mjs';
export const payrollDependencies=Object.freeze(['document.classified','document.archived','payroll.prepared','accounting.configuration_updated']);
const supportKinds=new Set(['company_information','tax_card','employer','acd_employer','aaa_notice']);
function inputs(ctx){const primary=sourceDocument(ctx),documents=[primary,...tenantDocuments(ctx.registry).filter(d=>supportKinds.has(d.kind))];for(const d of documents)ctx.registry.linkCases(d.intakeCaseId,ctx.event.caseId,'accounting_source');return documents;}
function args(ctx,node){requireRpc(ctx);return {...stageServices(ctx,node),...ctx.event.content,documents:inputs(ctx),tenant:ctx.registry.identity.tenantId,companyId:ctx.registry.identity.companyId,workspace:ctx.services.workspace};}
function stop(ctx,result){
 const reason=result.reason??'payroll_native_preparation_requires_resolution';
 if(result.waitingForPeriod)ctx.park(reason,{owner:'internal_workflow',details:result});
 const intervention=result.state?.handoffs?.some(h=>['conflicting','unsupported'].includes(h.evidenceStatus)||['invalid_typed_response','packet_exceeds_context_budget','evaluator_error_stop'].includes(h.reason)||h.issues?.some(i=>i.reason==='AMBIGUOUS'));
 if(intervention)ctx.fail(reason,{owner:'internal_review',diagnostic:result});
 ctx.park(reason,{owner:'internal_workflow',details:result});
}
function usedEvidence(checkpoint){const selected=new Set(Object.values(checkpoint?.state?.facts??{}).filter(f=>f.usable).map(f=>f.source?.doc));return (checkpoint?.state?.documents??[]).filter(d=>selected.has(d.id)).map(d=>({documentId:d.sourceOccurrenceId,sha256:d.sourceSha256}));}
function resolutionTags(ctx,content){const runId=ctx.services.runId;if(!runId||ctx.event.tags?.run_id===runId)return null;return {run_id:runId,resolved_event_id:ctx.event.id,unblocked_by:usedEvidence(content.checkpoint).map(d=>d.documentId)};}
async function next(ctx,kind,content){const output={...ctx.event.content,...content};await ctx.enqueue(kind,output,{dependencies:payrollDependencies,...(resolutionTags(ctx,output)?{tags:resolutionTags(ctx,output)}:{})});await ctx.finalize();}
export async function payrollReceived(ctx){const result=await execution.payrollIdentity(args(ctx,'payroll_identity'));if(result.status!=='identity_resolved')stop(ctx,result);await next(ctx,'payroll.identity_resolved',{checkpoint:result.checkpoint,sourceHash:ctx.event.content.sourceHash??sourceDocument(ctx).sourceSha256});}
export async function payrollIdentityResolved(ctx){const result=await execution.payrollEmployee(args(ctx,'payroll_employee'));if(result.status!=='employee_recorded')stop(ctx,result);await next(ctx,'payroll.employee_recorded',{checkpoint:result.checkpoint});}
export async function payrollEmployeeRecorded(ctx){const result=await execution.payrollConfiguration(args(ctx,'payroll_configuration'));if(result.status!=='configuration_resolved')stop(ctx,result);await next(ctx,'payroll.configuration_resolved',{checkpoint:result.checkpoint,facts:result.facts,index:0});}
export async function payrollConfigurationResolved(ctx){
 const {checkpoint,index=0}=ctx.event.content;
 if(!checkpoint?.compiled?.rpcPlan?.steps)ctx.fail('payroll_source_configuration_unavailable',{owner:'internal_review'});
 const kind=index<checkpoint.compiled.rpcPlan.steps.length?'payroll.input_requested':'payroll.posting_configuration_requested';await next(ctx,kind,{});
}
export async function payrollInputRequested(ctx){
 const result=await execution.payrollInputOperation(args(ctx,`payroll_input_${ctx.event.content.index}`)),index=ctx.event.content.index+1;
 await next(ctx,index<ctx.event.content.checkpoint.compiled.rpcPlan.steps.length?'payroll.input_requested':'payroll.posting_configuration_requested',{facts:result.facts,index});
}
export async function payrollPostingConfigurationRequested(ctx){const postingConfiguration=await execution.payrollPostingConfiguration(args(ctx,'payroll_posting_configuration'));await next(ctx,'payroll.period_requested',{postingConfiguration});}
export async function payrollPeriodRequested(ctx){const result=await execution.payrollPeriod(args(ctx,'payroll_period'));if(result.status!=='period_recorded')stop(ctx,result);await next(ctx,'payroll.payslip_requested',result);}
export async function payrollPayslipRequested(ctx){const result=await execution.payrollPayslip(args(ctx,'payroll_payslip'));await next(ctx,'payroll.preparation_requested',result);}
export async function payrollPreparationRequested(ctx){const result=await execution.payrollPrepare(args(ctx,'payroll_preparation'));if(result.status!=='prepared')stop(ctx,result);await next(ctx,'payroll.review_package_requested',{continuation:result});}
export async function payrollReviewPackageRequested(ctx){
 const result=await execution.payrollReviewPackage(args(ctx,'payroll_review_package'));if(result.status!=='prepared')stop(ctx,result);
 const records=(result.continuation.finalInspection?.cases??[]).flatMap(c=>c.payslip?[{model:'hr.payslip',id:c.payslip.id,state:c.payslip.state},{model:'eisledger.lu.payroll.case',id:c.id,state:c.preparation_state}]:[]);
 await ctx.enqueue('payroll.prepared',{documentId:ctx.event.content.documentId,sourceHash:ctx.event.content.sourceHash,result,records,artifactRequirements:['payslip','payroll_review_package'],evidence:usedEvidence(ctx.event.content.checkpoint)},{dependencies:[]});await ctx.finalize();
}
export const payrollCatalog={
 'payroll_inputs.received':{version:'3',handler:payrollReceived,dependencies:payrollDependencies,description:'Resolve source-backed payroll company and employee identity.'},
 'payroll.identity_resolved':{version:'2',handler:payrollIdentityResolved,dependencies:payrollDependencies,description:'Record and verify employee identity.'},
 'payroll.employee_recorded':{version:'1',handler:payrollEmployeeRecorded,dependencies:payrollDependencies,description:'Resolve contract, tax card and source configuration.'},
 'payroll.configuration_resolved':{version:'2',handler:payrollConfigurationResolved,dependencies:payrollDependencies,description:'Publish the first source-backed native input operation.'},
 'payroll.input_requested':{version:'1',handler:payrollInputRequested,dependencies:payrollDependencies,description:'Execute one source-backed input mutation with durable recovery and native read-back.'},
 'payroll.posting_configuration_requested':{version:'1',handler:payrollPostingConfigurationRequested,dependencies:payrollDependencies,description:'Resolve and verify payroll posting accounts and journal.'},
 'payroll.period_requested':{version:'1',handler:payrollPeriodRequested,dependencies:payrollDependencies,description:'Validate source period inputs and establish native payroll case identity.'},
 'payroll.payslip_requested':{version:'1',handler:payrollPayslipRequested,dependencies:payrollDependencies,description:'Record or recover and verify native payslip source inputs.'},
 'payroll.preparation_requested':{version:'1',handler:payrollPreparationRequested,dependencies:payrollDependencies,description:'Ask Odoo to calculate and verify the preparation attempt.'},
 'payroll.review_package_requested':{version:'1',handler:payrollReviewPackageRequested,dependencies:payrollDependencies,description:'Build and verify the native payroll review package.'},
 'payroll.prepared':{terminal:true,description:'Verified native payroll preparation; generated files are exported in the vault phase.'},
};
