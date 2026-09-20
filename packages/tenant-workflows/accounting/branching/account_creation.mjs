// Reusable configuration fallback: select a chart group, then allocate a vacant
// code in that group's namespace. This is identifier allocation, not accounting math.
export function candidateCode(prefix,existing){
 if(typeof prefix!=='string'||!/^\d+$/.test(prefix))return null;
 const same=existing.filter(code=>typeof code==='string'&&code.startsWith(prefix));
 const width=Math.max(prefix.length,...same.map(code=>code.length));
 const base=prefix.padEnd(width,'0');if(!existing.includes(base))return base;
 for(let n=1;n<1000;n++){const suffix=String(n),code=prefix+suffix.padStart(Math.max(0,width-prefix.length),'0');if(code.length===width&&!existing.includes(code))return code;}
 return null;
}
export async function createConfigurationAccount({rpc,jev,audit,companyId,role,definition,installedField,groups,candidateAccounts}){
 const schema=await rpc('account.account','fields_get',[],{attributes:['type']});
 const scope=schema.company_id?'company_id':'company_ids';
 const accounts=await rpc('account.account','search_read',[[[scope,scope==='company_id'?'=':'in',scope==='company_id'?companyId:[companyId]]]],{fields:['id','code','name','account_type','group_id'],limit:2001});
 if(accounts.length>2000)return {status:'unresolved',reason:'incomplete_chart'};
 const focused=candidateAccounts.filter(a=>definition.types.includes(a.account_type));
 const templates=groups.filter(g=>g.code_prefix_start===g.code_prefix_end&&focused.some(a=>a.code.startsWith(g.code_prefix_start))).map(g=>({key:`group_${g.id}`,group:g,code:candidateCode(g.code_prefix_start,accounts.map(a=>a.code))})).filter(g=>g.code);
 if(!templates.length||templates.length+2>255)return {status:'unresolved',reason:'chart_group_namespace_unavailable'};
 const packet={state:{task:`Resolve missing ${installedField.string}: ${definition.meaning}`,companyId,
  installedField,existingAccounts:focused,templates,
  operation:'If no existing account fits, the accounting operator may create an internal posting account in a supplied chart group. This establishes configuration, not a new source fact or tax rule. Select NONE or AMBIGUOUS if the supplied hierarchy cannot justify the purpose. Do not infer an external mandate.',
  newAccountName:installedField.string},questions:{group:{type:'choice',instructions:'Select the chart group for a new account covering the ENTIRE required purpose; no existing narrower account is silently redefined.',criteria:{NONE:'Creation is not supported by this context',AMBIGUOUS:'Chart group/purpose requires additional interpretation',...Object.fromEntries(templates.map(t=>[t.key,`${t.group.code_prefix_start}: ${t.group.name}; vacant code ${t.code}`]))}},type:{type:'choice',instructions:'Select the accounting type for the new account using the full role and chart purpose.',criteria:{NONE:'No supported type',...Object.fromEntries(definition.types.map(t=>[t,t]))}}}};
 if(Buffer.byteLength(JSON.stringify(packet))>40000)return {status:'unresolved',reason:'context_requires_further_retrieval'};
 const answer=await jev.ask(packet,{node:`configuration_new_account:${role}`});
 const selected=templates.find(t=>t.key===answer.answers.group?.choice),type=answer.answers.type?.choice;
 if(!selected||!definition.types.includes(type))return {status:'unresolved',packet,answer};
 // Re-query the namespace immediately before create; no blind mutation retries.
 const duplicate=await rpc('account.account','search_read',[[[scope,scope==='company_id'?'=':'in',scope==='company_id'?companyId:[companyId]],['code','=',selected.code]]],{fields:['id'],limit:2});
 if(duplicate.length)return {status:'unresolved',reason:'account_code_changed_since_selection',packet,answer};
 const values={name:installedField.string,code:selected.code,account_type:type,...(scope==='company_id'?{company_id:companyId}:{company_ids:[[6,0,[companyId]]]})};
 const id=await rpc('account.account','create',[values]);
 const row=(await rpc('account.account','read',[[id],['name','code','account_type',scope,'group_id']]))[0];
 const companies=scope==='company_id'?[row?.company_id?.[0]]:row?.company_ids;
 if(row?.code!==values.code||row.name!==values.name||row.account_type!==type||!companies?.includes(companyId))throw Error('New account read-back mismatch');
 let groupId=row.group_id?.[0],matched=false;
 for(let depth=0;groupId&&depth<12;depth++){if(groupId===selected.group.id){matched=true;break;}const g=(await rpc('account.group','read',[[groupId],['parent_id']]))[0];groupId=g.parent_id?.[0];}
 if(!matched)throw Error('Created account is outside selected chart hierarchy');
 if(await rpc('res.company','write',[[companyId],{[definition.field]:id}])!==true)throw Error('Company configuration write failed');
 const company=(await rpc('res.company','read',[[companyId],[definition.field]]))[0];if(company[definition.field]?.[0]!==id)throw Error('Company configuration read-back mismatch');
 audit.append({event:'configuration_account_verified',role,id,groupId:selected.group.id,code:selected.code});
 return {status:'configured',id,values,group:selected.group,packet,answer};
}

