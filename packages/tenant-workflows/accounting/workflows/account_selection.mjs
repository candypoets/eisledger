// Chart semantics and candidate IDs are retrieved from the tenant, not encoded here.
const rid=v=>Array.isArray(v)?v[0]:v;
const question=(instructions,criteria)=>({type:'choice',instructions,criteria:{NONE:'No supported choice',AMBIGUOUS:'Evidence is insufficient',...criteria}});
export async function selectAccount({rpc,ask,companyId,purpose,context,types}){
 const groups=await rpc('account.group','search_read',[[]],{fields:['name','code_prefix_start','parent_id'],limit:2001});
 if(groups.length>2000)return null;
 let parent=false,group;
 for(let depth=0;depth<12;depth++){
  const children=groups.filter(g=>(rid(g.parent_id)||false)===parent);
  if(!children.length){group=parent;break;}
  if(children.length>250)return null;
  const a=await ask('settlement_account_group:'+depth,{...context,purpose,parent:groups.find(g=>g.id===parent)??null,children},{group:question(purpose,{...(parent?{CURRENT:'Inspect current group accounts'}:{}),...Object.fromEntries(children.map(g=>['id_'+g.id,g.code_prefix_start+' '+g.name]))})});
  if(a.group.choice==='CURRENT'){group=parent;break;}
  const found=children.find(g=>'id_'+g.id===a.group.choice);if(!found)return null;parent=found.id;
 }
 if(!group)return null;
 const candidates=await rpc('account.account','search_read',[[['company_id','=',companyId],['group_id','child_of',group],['deprecated','=',false],['account_type','in',types]]],{fields:['name','code','company_id','account_type','reconcile'],limit:251});
 if(candidates.length>250||!candidates.length)return null;
 const a=await ask('settlement_account',{...context,purpose,candidates},{account:question(purpose,Object.fromEntries(candidates.map(c=>['id_'+c.id,c.code+' '+c.name])))});
 return candidates.find(c=>'id_'+c.id===a.account.choice)??null;
}

