import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {PayrollMachine} from './accounting/branching/machine.mjs';
import {ReadOnlyContext} from './accounting/branching/context.mjs';
import {schedule} from './accounting/branching/scheduler.mjs';
import {employeeTask} from './accounting/branching/actions.mjs';
import {planBuilder} from './accounting/branching/plan.mjs';
import {rpcTasks} from './accounting/branching/rpc_actions.mjs';
import {payrollContinuation} from './accounting/branching/payroll_continuation.mjs';
import {hash} from './accounting/mapping/packet.mjs';

const roles={payroll_inputs:'contract-and-period',tax_card:'tax-card',employer:'employer',acd_employer:'acd-employer-notice',aaa_notice:'aaa-notice'};
export async function runPayroll({documents,rpc,jev,audit,save,tenant,companyId,workspace}){
 const primary=documents.filter(d=>d.kind==='payroll_inputs');
 if(primary.length!==1)return {status:'unresolved',reason:'payroll_employee_period_decomposition_required'};
 const metadata={fields:{},evidenceContracts:{},message:{id:primary[0].messageId,receivedAt:primary[0].receivedAt}};
 for(const model of ['hr.employee','hr.contract','eisledger.lu.tax.card','res.company','hr.payslip'])metadata.fields[model]=await rpc(model,'fields_get',[],{attributes:['type','required','relation','selection','help']});
 for(const [key,model] of [['company','res.company'],['taxCard','eisledger.lu.tax.card']])metadata.evidenceContracts[key]=await rpc('eisledger.authority.document','describe_application',[model]);
 const context=new ReadOnlyContext({tenant,transport:async q=>{const records=await rpc(q.model,q.method,q.args,q.kwargs);return {records,complete:records.length<=q.limit,origin:'current tenant Odoo'};}});
 // Packet-local aliases keep candidate IDs compact. Original occurrence IDs,
 // source hashes and exact spans remain pinned in the local manifest and audit.
 const sources=documents.map((d,index)=>({...d,id:`source_${index}`,sourceOccurrenceId:d.id,primary:true,role:roles[d.kind],origin:'tenant source'}));
 save('source-aliases.json',sources.map(d=>({id:d.id,sourceOccurrenceId:d.sourceOccurrenceId,sourceSha256:d.sourceSha256,textSha256:d.textSha256,sourcePath:d.sourcePath})));
 const machine=new PayrollMachine({tenant,companyId,documents:sources,metadata,context,evaluate:jev.ask});
 machine.state.documents=sources; // Reuse audited intake roles, no second document classification.
 machine.state.sourceMessageId=primary[0].messageId;
 const unresolved=reason=>({status:'unresolved',reason,state:machine.state});
 await machine.extractFacts();await machine.match('company');await machine.match('employee',['company']);
 if(machine.state.stopped)return unresolved('payroll_evaluator_stopped');
 if(machine.state.records.employee?.choice==='NEW'){
  const f=machine.state.facts;
  if(['employee_name','employee_ccss','employee_birth'].some(k=>!f[k]?.usable))return unresolved('employee_identity_missing');
  const values={name:f.employee_name.value,lu_ccss_matricule:f.employee_ccss.value,birthday:f.employee_birth.value,lu_identity_evidence_reference:f.employee_ccss.source.sourcePath,lu_identity_evidence_sha256:f.employee_ccss.source.sourceSha256};
  const run=await schedule([employeeTask({rpc})],{initial:{'company.id':companyId,'employee.inputs':values},audit});
  if(run.errors.length)return unresolved('employee_reconciliation_required');
  const id=run.facts['employee.id'],record=(await rpc('hr.employee','read',[[id],['id','name','company_id','birthday','lu_ccss_matricule']]))[0];
  machine.state.records.employee={choice:`employee_${id}`,id,record};
 }
 for(const kind of ['contract','tax_card','structure','calendar'])await machine.match(kind,['company',...(['contract','tax_card'].includes(kind)?['employee']:[])]);
 await machine.configuration();
 if(machine.state.stopped||['company','employee','contract','tax_card','structure','calendar'].some(k=>!machine.state.records[k]))return unresolved('payroll_identity_or_contract_unresolved');
 const records=context.audit.flatMap(s=>s.records.map(r=>({...r,model:s.query.model,tenant,origin:'current Odoo'})));
 const er=machine.state.records.employee;records.push({...er.record,key:`employee_${er.id}`,model:'hr.employee',tenant,origin:'verified employee'});
 const compiled=planBuilder({tenant,sources,records,recordScope:{company:companyId,employeesComplete:true,contractsComplete:true,taxCardsComplete:true}},metadata)(machine.state);
 save('compiled.json',compiled);
 for(const file of compiled.filePreconditions){
  if(!file.destination.startsWith('archive/')||file.destination.split('/').includes('..')||hash(readFileSync(join(workspace,file.destination)))!==file.sha256)throw Error('Payroll evidence must already be archived and verified');
 }
 const writeRun=await schedule(rpcTasks(compiled.rpcPlan,{rpc,context,audit,tenant,companyId}).reverse(),{initial:{'result.employee':er.id},audit,readConcurrency:2});
 if(writeRun.errors.length||writeRun.blocked.length)return {...unresolved('payroll_inputs_require_resolution'),writeRun};
 const finalContext={};
 for(const kind of ['employee','contract','tax_card']){
  finalContext[kind]=await context.fetch(kind,{tenant,companyId,employeeId:er.id});
  const selected=machine.state.records[kind]?.id;
  if(selected)finalContext[kind].records=finalContext[kind].records.filter(r=>r.id===selected);
 }
 const continuation=await payrollContinuation({rpc,jev,audit,save,state:machine.state,finalContext,companyId});
 for(const c of continuation.finalInspection?.cases??[]){
  if(c.latest_review_package?.id){
   const p=(await rpc('eisledger.lu.payroll.review.package','read',[[c.latest_review_package.id],['name','case_id','state','payload_sha256']]))[0];
   if((Array.isArray(p.case_id)?p.case_id[0]:p.case_id)!==c.id||p.payload_sha256!==c.latest_review_package.payload_sha256)throw Error('Payroll package identity mismatch');
   c.latest_review_package.reference=p.name;
  }
 }
 return {status:continuation.status,reason:continuation.reason??null,state:machine.state,continuation};
}
