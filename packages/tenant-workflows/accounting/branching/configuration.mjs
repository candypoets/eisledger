export const CONFIG_ROLES={
 journal:{field:'lu_payroll_journal_id',meaning:'Dedicated payroll general journal. Use NEW_JOURNAL when none is clearly designated for payroll; do not repurpose exchange-difference or cash-basis-tax journals.'},
 salary:{field:'lu_salary_expense_account_id',meaning:'Gross contractual base wages expense for an ordinary employee',types:['expense','expense_direct_cost']},
 employer:{field:'lu_employer_contribution_expense_account_id',meaning:'Single expense account for aggregated employer social contributions (including pension and other social contributions). A pension-only or non-pension-only account is narrower than this purpose; choose AMBIGUOUS if chart/policy cannot support one aggregate account.',types:['expense','expense_direct_cost']},
 net:{field:'lu_net_salary_payable_account_id',meaning:'Current net salary amounts payable to staff for the requested monthly payroll; not long-term staff debt',types:['liability_payable','liability_current']},
 withholding:{field:'lu_withholding_payable_account_id',meaning:'Current wage/salary withholding income tax payable to the tax authority, not withholding receivable',types:['liability_payable','liability_current']},
 social:{field:'lu_social_security_payable_account_id',meaning:'Current social-security contributions payable to CCSS, not social-security receivable',types:['liability_payable','liability_current']}
};
export async function loadConfiguration({rpc,companyId}){
 const schema=await rpc('account.account','fields_get',[],{attributes:['type','relation','help']});
 const companyField=schema.company_id?'company_id':schema.company_ids?'company_ids':null;if(!companyField)throw Error('Cannot scope account records');
 const types=[...new Set(Object.values(CONFIG_ROLES).flatMap(r=>r.types??[]))];const fields=['id','name','code','account_type','deprecated',companyField,...(schema.group_id?['group_id']:[])];const domain=[[companyField,companyField==='company_id'?'=':'in',companyField==='company_id'?companyId:[companyId]],['deprecated','=',false],['account_type','in',types]];
 const accounts=[];for(let offset=0;offset<2000;offset+=200){const page=await rpc('account.account','search_read',[domain],{fields,offset,limit:200,order:'code,id'});accounts.push(...page);if(page.length<200)break;if(offset===1800)throw Error('Incomplete account directory');}
 const journals=await rpc('account.journal','search_read',[[['company_id','=',companyId],['type','=','general']]],{fields:['id','name','code','type','company_id'],limit:100});if(journals.length===100)throw Error('Incomplete journal directory');
 const groupIds=[...new Set(accounts.flatMap(a=>a.group_id?[a.group_id[0]]:[]))];const groupSchema=groupIds.length?await rpc('account.group','fields_get',[],{attributes:['type']}):{};
 const groups=groupIds.length?await rpc('account.group','read',[groupIds,['id','name',...['code_prefix_start','code_prefix_end','parent_id'].filter(k=>groupSchema[k])]],{}):[];
 for(let depth=0;depth<12;depth++){const known=new Set(groups.map(g=>g.id)),parents=[...new Set(groups.flatMap(g=>g.parent_id&&!known.has(g.parent_id[0])?[g.parent_id[0]]:[]))];if(!parents.length)break;groups.push(...await rpc('account.group','read',[parents,['id','name','code_prefix_start','code_prefix_end','parent_id']],{}));if(depth===11)throw Error('Group ancestry too deep');}
 const groupMap=new Map(groups.map(g=>[g.id,g]));function ancestry(a){const list=[];let g=groupMap.get(a.group_id?.[0]);while(g){list.push(g);g=groupMap.get(g.parent_id?.[0]);}return list;}
 const relevant=/personnel|staff|wages|salar|social.security|tax authorities|taxes and/i;
 const focused=accounts.filter(a=>relevant.test(a.name)||ancestry(a).some(g=>relevant.test(g.name)));
 const groupKeep=new Set(focused.flatMap(a=>ancestry(a).map(g=>g.id)));
 const current=(await rpc('res.company','read',[[companyId],['id','name','resource_calendar_id',...Object.values(CONFIG_ROLES).map(r=>r.field)]],{}))[0];
 const installed=await rpc('res.company','fields_get',[Object.values(CONFIG_ROLES).map(r=>r.field)],{attributes:['type','relation','domain','help','string']});
 return {companyId,companyField,accounts:focused,journals,groups:groups.filter(g=>groupKeep.has(g.id)),current,installed,complete:true,retrieval:{totalTypeValidAccounts:accounts.length,focusedAccounts:focused.length,rule:relevant.source,note:"Focused by account/group vocabulary, never evaluator labels; NONE may require broader retrieval."}};
}
export function configPacket(context,{groups=false}={}){
 const questions={};for(const [key,role] of Object.entries(CONFIG_ROLES)){
  const list=key==='journal'?context.journals:context.accounts.filter(a=>role.types.includes(a.account_type));
  if(list.length+3>255)throw Error('Need narrower candidate retrieval');
  questions[key]={type:'choice',instructions:`Select a supplied candidate for ${role.meaning}. Read installed field constraints and the supplied chart labels. Do not compute or infer an unprovided company policy.`,criteria:{NONE:'No applicable supplied candidate',AMBIGUOUS:'More context or an explicit accounting policy is needed',...(key==='journal'?{NEW_JOURNAL:'Create the supplied dedicated general payroll journal template'}:{}),...Object.fromEntries(list.map(r=>['id_'+r.id,`${r.code} ${r.name} (${r.account_type??r.type})`]))}};
 }
 return {state:{task:'Configure the supplied synthetic company payroll posting links using actual installed records. This is configuration selection, not a tax calculation.',company:context.current,installedFields:context.installed,accounts:context.accounts,journals:context.journals,...(groups?{accountGroups:context.groups}:{}),policy:{journal:'Lab workflow may create a dedicated Payroll journal, code PAY, type general, if none exists. This is an explicit lab configuration policy, not a source document fact.',accounts:'No company preference or aggregate employer-expense policy is supplied. Preserve ambiguity rather than treating field-type validity as semantic suitability.',benefitClearing:'Source fixture states no benefits in kind; this optional field is outside this six-link test.'},newJournal:{name:'Payroll',code:'PAY',type:'general',company_id:context.companyId}},questions};
}
export function validateSelection(context,answers){const values={},unresolved=[];let createJournal=false;
 for(const [key,role] of Object.entries(CONFIG_ROLES)){const choice=answers[key]?.choice;if(['NONE','AMBIGUOUS'].includes(choice)){unresolved.push({role:key,choice});continue;}if(key==='journal'&&choice==='NEW_JOURNAL'){createJournal=true;continue;}
  if(!/^id_\d+$/.test(choice??''))throw Error('Unknown record selection');const id=Number(choice.slice(3)),record=(key==='journal'?context.journals:context.accounts).find(r=>r.id===id);if(!record)throw Error('Invented record');
  const companies=key==='journal'||context.companyField==='company_id'?[record.company_id?.[0]]:record.company_ids;
  if(!companies?.includes(context.companyId))throw Error('Wrong company');if(key==='journal'?record.type!=='general':record.deprecated||!role.types.includes(record.account_type))throw Error('Invalid account/journal type');values[role.field]=id;
 }
 return {values,unresolved,createJournal};
}

// Readiness is a deterministic null/relationship check, not a semantic model question.
export function configurationReadiness(record){const missing=Object.values(CONFIG_ROLES).filter(r=>!Array.isArray(record[r.field])||!Number.isInteger(record[r.field][0])||record[r.field][0]<=0).map(r=>r.field);return {ready:missing.length===0,missing};}

