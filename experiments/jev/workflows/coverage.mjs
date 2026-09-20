import {readFileSync,writeFileSync} from 'node:fs';
import {workflows,validateWorkflow} from './catalog.mjs';

export function coverage(source,installed){
 const assigned=new Set();
 const families=workflows.map(flow=>({...flow,...validateWorkflow(flow),
  status:'contract_defined_adapters_incomplete',
  nodes:flow.nodes.map(node=>{
   if(!node.model)return {...node,status:'decision_contract_defined'};
   const key=`${node.model}.${node.method}`;assigned.add(key);
   const definitions=source.models[node.model]?.methods[node.method]??[];
   const fields=installed.fields[node.model];
   return {...node,status:!fields?'model_not_inspected':definitions.length?'source_method_found':'inherited_method_requires_review',
    source:definitions.map(({path,line})=>({path,line})),
    requiredFields:Object.entries(fields??{}).filter(([,v])=>v.required&&!v.readonly).map(([k])=>k)};
  })}));
 const unassigned=[];
 for(const [model,entry] of Object.entries(source.models))for(const [method,defs] of Object.entries(entry.methods)){
  if(!method.startsWith('_')&&!['create','write','unlink','copy','default_get','name_get','fields_get','message_post'].includes(method)&&!assigned.has(`${model}.${method}`))
   unassigned.push({model,method,source:defs.map(({path,line})=>({path,line})),status:'discovered_not_implemented'});
 }
 return {schemaVersion:1,sourceCommit:source.source_commit,
  installedModuleVersions:installed.modules,families,unassigned,
  limitations:['No end-to-end coverage claim follows from a discovered method or defined graph.',
   'Current installed schema and pinned worktree source are separate evidence; method parity is not assumed.',
   'Configuration existence does not establish tax applicability or effective legal coverage.',
   'External submissions, payments and real messages are not execution branches.']};
}
if(process.argv[1]&&import.meta.url===new URL(`file://${process.argv[1]}`).href){
 const [directory,out]=process.argv.slice(2);
 const result=coverage(JSON.parse(readFileSync(`${directory}/source.json`)),JSON.parse(readFileSync(`${directory}/installed.json`)));
 writeFileSync(out,JSON.stringify(result,null,2)+'\n',{flag:'wx'});
 console.log(JSON.stringify({families:result.families.length,nodes:result.families.reduce((n,f)=>n+f.nodes.length,0),unassigned:result.unassigned.length}));
}
