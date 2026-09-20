import {readFileSync,writeFileSync,mkdirSync,copyFileSync} from 'node:fs';import {resolve,dirname,join} from 'node:path';import {fileURLToPath} from 'node:url';
import {resultDependencies} from './dependencies.mjs';
import {schedule,journal} from './scheduler.mjs';import {odooTransport} from './transport.mjs';import {ReadOnlyContext} from './context.mjs';import {hash} from '../mapping/packet.mjs';
const lab=resolve(dirname(fileURLToPath(import.meta.url)),'..'),read=p=>JSON.parse(readFileSync(p));
function refs(value,found=new Set()){if(value&&typeof value==='object'){if(value.$ref)found.add(value.$ref);else Object.values(value).forEach(v=>refs(v,found));}return found;}
function resolveRefs(value,facts){if(!value||typeof value!=='object')return value;if(value.$ref){let r=facts['result.'+value.$ref];for(const key of value.path??[])r=r[key];return r;}if(Array.isArray(value))return value.map(v=>resolveRefs(v,facts));return Object.fromEntries(Object.entries(value).map(([k,v])=>[k,resolveRefs(v,facts)]));}
function same(actual,expected){if(Array.isArray(actual)&&typeof expected==='number')return actual[0]===expected;
 if(typeof expected==='string'&&typeof actual==='number'&&/^-?\d+(\.\d+)?$/.test(expected)){const canonical=s=>s.replace(/(\.\d*?)0+$/,'$1').replace(/\.$/,'');return canonical(String(actual))===canonical(expected);}
 return actual===expected;
}
async function main(){const m=read(join(lab,'runs/branching-write-tenant.json'));if(m.phase!=='ready')throw Error('Disposable tenant is not ready');
 const out=resolve(process.argv[2]??join(lab,'runs/branching-write-v1'));mkdirSync(out,{mode:0o700});const audit=journal(join(out,'events.jsonl'));
 const {rpc,context:transport}=odooTransport({python:'/root/code/eisledger/.venv/bin/python',secret:m.secret,tenant:m.tenant,database:m.database,companyId:m.companyId,audit});const context=new ReadOnlyContext({tenant:m.tenant,transport});
 try{
  const original=read(join(lab,'runs/branching-offline-v2/original.json')),plan=original.plan.compiled.rpcPlan;
  // Source copying is constrained to the known synthetic fixture and owned disposable workspace.
  const oldWorkspace='/srv/eisledger-test/tenants/tnt_62ba41ea504158d0a20f/workspace';
  for(const f of original.plan.compiled.filePreconditions){const source=resolve(oldWorkspace,f.source),dest=resolve(m.workspace,f.destination);if(!source.startsWith(oldWorkspace+'/')||!dest.startsWith(m.workspace+'/archive/'))throw Error('Archive scope');const bytes=readFileSync(source);if(hash(bytes)!==f.sha256)throw Error('Archive source mismatch');mkdirSync(dirname(dest),{recursive:true,mode:0o700});copyFileSync(source,dest);if(hash(readFileSync(dest))!==f.sha256)throw Error('Archive copy mismatch');audit.append({event:'archive_verified',sourceSha256:f.sha256,destination:f.destination});}
  const company=await context.fetch('company',{tenant:m.tenant,companyId:m.companyId});if(company.records.length!==1||company.records[0].name!=='Synthetic Focus Payroll Month SARL')throw Error('Fresh company mismatch');
  const employeePre=await context.fetch('employee',{tenant:m.tenant,companyId:m.companyId});if(employeePre.records.some(r=>r.lu_ccss_matricule==='1990010112345'))throw Error('Fresh employee pre-state expected');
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
  // Deliberately scramble declaration order: readiness, not attachment order, schedules operations.
  const result=await schedule(tasks.reverse(),{audit,readConcurrency:2});
  const finalContext={};if(result.facts['result.employee'])for(const kind of ['contract','tax_card'])finalContext[kind]=await context.fetch(kind,{tenant:m.tenant,companyId:m.companyId,employeeId:result.facts['result.employee']});
  const report={driver:'Real disposable Odoo writes; scripted source-selection fixture, NOT a new Jev inference run',tenant:m.tenant,database:m.database,paidCalls:0,accountingCalculations:0,...result,finalContext,contextQueries:context.audit};writeFileSync(join(out,'report.json'),JSON.stringify(report,null,2)+'\n',{flag:'wx',mode:0o600});console.log(JSON.stringify({out,status:result.status,errors:result.errors,contextCounts:Object.fromEntries(Object.entries(finalContext).map(([k,v])=>[k,v.records.length]))}));
 }finally{audit.close();}
}
main().catch(()=>{console.error('Write demonstration stopped; retained journal requires inspection. No automatic replay.');process.exitCode=1;});
