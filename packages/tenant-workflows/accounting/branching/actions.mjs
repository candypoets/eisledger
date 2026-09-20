// Action nodes use injected tenant-bound RPC, then publish only read-back-verified IDs.
export function employeeTask({rpc}){return {
 id:'ensure_employee',kind:'write',requires:['company.id','employee.inputs'],produces:['employee.id'],
 async run(facts){const company=facts['company.id'],values=facts['employee.inputs'];
  if(!Number.isInteger(company)||company<1||!values.name||!/^\d{13}$/.test(values.lu_ccss_matricule))throw Error('Incomplete employee inputs');
  const matches=await rpc('hr.employee','search_read',[[['company_id','=',company],['lu_ccss_matricule','=',values.lu_ccss_matricule]]],{fields:['id','name','birthday','company_id','lu_ccss_matricule'],limit:2});
  if(matches.length>1)throw Error('Duplicate identity');
  if(matches.length&&matches[0].name!==values.name)throw Error('Identity conflict');
  const id=matches.length?matches[0].id:await rpc('hr.employee','create',[{...values,company_id:company}],{});
  if(!Number.isInteger(id)||id<=0)throw Error('Invalid returned employee ID');
  return {'employee.id':id};
 },
 async verify(output,input){const id=output['employee.id'],expected=input['employee.inputs'];
  const fields=['id','company_id',...Object.keys(expected)];const records=await rpc('hr.employee','read',[[id],fields],{});if(records.length!==1)return false;const r=records[0];
  return r.id===id&&r.company_id?.[0]===input['company.id']&&Object.entries(expected).every(([k,v])=>r[k]===v);
 }
};}
export function dependentContextTask({kind,context,tenant}){return {
 id:`refresh_${kind}_context`,kind:'read',requires:['company.id','employee.id'],produces:[`${kind}.context`],
 async run(facts){return {[`${kind}.context`]:await context.fetch(kind,{tenant,companyId:facts['company.id'],employeeId:facts['employee.id']})};}
};}
export function recordTask({id,model,rpc,inputKey,outputKey,requires=[],relate={}}){return {
 id,kind:'write',requires:[inputKey,...requires],produces:[outputKey],
 async run(facts){const values={...facts[inputKey],...Object.fromEntries(Object.entries(relate).map(([field,key])=>[field,facts[key]]))};const result=await rpc(model,'create',[values],{});if(!Number.isInteger(result)||result<1)throw Error('Invalid created ID');return {[outputKey]:result};},
 async verify(output,input){const expected={...input[inputKey],...Object.fromEntries(Object.entries(relate).map(([field,key])=>[field,input[key]]))};const rows=await rpc(model,'read',[[output[outputKey]],['id',...Object.keys(expected)]],{});if(rows.length!==1||rows[0].id!==output[outputKey])return false;
  return Object.entries(expected).every(([k,v])=>{const actual=Array.isArray(rows[0][k])?rows[0][k][0]:rows[0][k];return actual===v;});}
};}

