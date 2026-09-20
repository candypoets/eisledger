import {resultDependencies} from './dependencies.mjs';
function resolveRefs(value,facts){if(!value||typeof value!=='object')return value;if(value.$ref){let r=facts['result.'+value.$ref];for(const key of value.path??[])r=r[key];return r;}if(Array.isArray(value))return value.map(v=>resolveRefs(v,facts));return Object.fromEntries(Object.entries(value).map(([k,v])=>[k,resolveRefs(v,facts)]));}
function same(actual,expected){if(Array.isArray(actual)&&typeof expected==='number')return actual[0]===expected;
 if(typeof expected==='string'&&typeof actual==='number'&&/^-?\d+(\.\d+)?$/.test(expected)){const canonical=s=>s.replace(/(\.\d*?)0+$/,'$1').replace(/\.$/,'');return canonical(String(actual))===canonical(expected);}
 return actual===expected;
}

export function rpcTasks(plan,{rpc,context,audit,tenant,companyId}){const m={tenant,companyId};
  const tasks=plan.steps.map(step=>{
   const requires=resultDependencies(step);
   if(step.id==='contract')requires.push('context.contract');if(step.id==='card_evidence')requires.push('context.tax_card');
   return {id:step.id,kind:step.method==='read'?'read':'write',requires:[...new Set(requires)],produces:['result.'+step.id],
    async run(facts){if(step.id==='contract'||step.id==='card_evidence'){const slice=facts[step.id==='contract'?'context.contract':'context.tax_card'];if(!slice?.complete||slice.records.length)throw Error('Existing or incomplete dependent context requires selection; do not blindly create');audit.append({event:'branch_transition',task:step.id,decision:'NEW',reason:'Fresh verified employee and complete empty dependent record query',context:slice});}
     const args=resolveRefs(step.args,facts),kwargs=resolveRefs(step.kwargs,facts);return {['result.'+step.id]:await rpc(step.model,step.method,args,kwargs)};},
    async verify(output,facts){const result=output['result.'+step.id],args=resolveRefs(step.args,facts);let model=step.model,ids,expected={};
     if(step.method==='read')return Array.isArray(result)&&result.length===1&&result[0].state==='recorded';
     if(step.method==='ingest_document'){ids=[result];expected={company_id:m.companyId,source_sha256:args[0].source_sha256,archive_path:args[0].archive_path,state:'draft'};}
     else if(step.method==='create'){ids=[result];expected=args[0];}
     else if(step.method==='write'){if(result!==true)return false;ids=args[0];expected=args[1];}
     else if(step.method==='record_and_apply'){if(result?.model!==args[1]||!Array.isArray(result.ids))return false;model=args[1];ids=result.ids;expected=args[2];const docs=await rpc('eisledger.authority.document','read',[args[0],['state','company_id']],{});if(docs.length!==args[0].length||docs.some(d=>d.state!=='recorded'||d.company_id?.[0]!==m.companyId))return false;}
     else if(step.method==='action_record'){ids=args[0];expected={state:'recorded',company_id:m.companyId};}
     else return false;
     if(!ids.every(id=>Number.isInteger(id)&&id>0))return false;const rows=await rpc(model,'read',[ids,['id',...Object.keys(expected)]],{});
     return rows.length===ids.length&&rows.every(r=>ids.includes(r.id)&&Object.entries(expected).every(([key,value])=>same(r[key],value)));
    }};
  });
  // These queries cannot run until employee creation AND read-back verification publish its ID.
  for(const kind of ['contract','tax_card'])tasks.push({id:'refresh_'+kind,kind:'read',requires:['result.employee'],produces:['context.'+kind],async run(facts){return {['context.'+kind]:await context.fetch(kind,{tenant:m.tenant,companyId:m.companyId,employeeId:facts['result.employee']})};}});

return tasks;
}

