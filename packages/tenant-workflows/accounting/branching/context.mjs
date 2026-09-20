// Read-only Odoo context boundary. Transport is injected; the demo uses retained records.
export const SLICES = {
 configuration:{model:'res.company',fields:['id','lu_payroll_journal_id','lu_salary_expense_account_id','lu_employer_contribution_expense_account_id','lu_net_salary_payable_account_id','lu_withholding_payable_account_id','lu_social_security_payable_account_id','lu_benefit_clearing_account_id']},
 company:{model:'res.company',fields:['id','name','company_registry','vat','country_id','currency_id']},
 employee:{model:'hr.employee',fields:['id','name','company_id','lu_ccss_matricule','birthday']},
 contract:{model:'hr.contract',fields:['id','name','company_id','employee_id','date_start','date_end','state','wage','resource_calendar_id','struct_id']},
 tax_card:{model:'eisledger.lu.tax.card',fields:['id','company_id','employee_id','valid_from','valid_to','state','mode','tax_class','source_sha256']},
 structure:{model:'hr.payroll.structure',fields:['id','name','code','company_id']},
 calendar:{model:'resource.calendar',fields:['id','name','company_id','hours_per_day','active']},
 journal:{model:'account.journal',fields:['id','name','code','type','company_id']},
};
export function queryFor(kind,{companyId,employeeId},limit=30){
 const slice=SLICES[kind];if(!slice||!Number.isInteger(companyId)||companyId<=0)throw Error('Invalid scoped context query');
 const domain=['company','configuration'].includes(kind)?[['id','=',companyId]]:[['company_id','=',companyId]];
 if(['contract','tax_card'].includes(kind)){
  if(!Number.isInteger(employeeId)||employeeId<=0)throw Error('Employee ID required for dependent Odoo query');
  domain.push(['employee_id','=',employeeId]);
 }
 return {model:slice.model,method:'search_read',args:[domain],kwargs:{fields:slice.fields,limit:limit+1,order:'id'},limit};
}
export class ReadOnlyContext {
 constructor({tenant,transport,limit=30}){this.tenant=tenant;this.transport=transport;this.limit=limit;this.audit=[];}
 async fetch(kind,scope){
  if(scope.tenant!==this.tenant)throw Error('Tenant mismatch');
  if(['contract','tax_card'].includes(kind)&&scope.employeeNew){return {records:[],complete:true,origin:'logical pre-state: employee has not been created; cannot have existing dependent records',query:null};}
  const query=queryFor(kind,scope,this.limit);
  const result=await this.transport(query,this.tenant);
  if(!Array.isArray(result.records)||typeof result.complete!=='boolean')throw Error('Context adapter must report completeness');
  const records=result.records.slice(0,this.limit).map(r=>{
   if(r.tenant&&r.tenant!==this.tenant)throw Error('Cross-tenant record');
   const company=Array.isArray(r.company_id)?r.company_id[0]:r.company_id;
   if(!['company','configuration'].includes(kind)&&company!==scope.companyId)throw Error('Cross-company or unscoped record');
   if(['company','configuration'].includes(kind)&&r.id!==scope.companyId)throw Error('Wrong company');
   if(['contract','tax_card'].includes(kind)&&(Array.isArray(r.employee_id)?r.employee_id[0]:r.employee_id)!==scope.employeeId)throw Error('Wrong employee');
   return {key:`${kind}_${r.id}`,...Object.fromEntries(query.kwargs.fields.filter(f=>Object.hasOwn(r,f)).map(f=>[f,r[f]]))};
  });
  const output={query,records,complete:result.complete&&result.records.length<=this.limit,origin:result.origin};this.audit.push(output);return output;
 }
}
export function retainedTransport(fixture){return async(query,tenant)=>{
 if(tenant!==fixture.tenant)throw Error('Tenant mismatch');
 const records=fixture.records.filter(r=>r.model===query.model).filter(r=>query.args[0].every(([field,op,value])=>{
  if(op!=='=')throw Error('Unsupported retained query');const actual=Array.isArray(r[field])?r[field][0]:r[field];return actual===value;
 }));
 const complete=query.model==='hr.employee'?fixture.recordScope.employeesComplete:query.model==='hr.contract'?fixture.recordScope.contractsComplete:query.model==='eisledger.lu.tax.card'?fixture.recordScope.taxCardsComplete:true;
 return {records:records.slice(0,query.kwargs.limit),complete:complete&&records.length<=query.limit,origin:'retained pre-operation fixture; no live Odoo request'};
};}

