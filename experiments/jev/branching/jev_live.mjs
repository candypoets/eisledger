import {readFileSync,writeFileSync,mkdirSync,copyFileSync,readdirSync} from 'node:fs';import {resolve,dirname,join} from 'node:path';import {fileURLToPath} from 'node:url';
import {materializeSources} from './sources.mjs';
import {payrollContinuation} from './payroll_continuation.mjs';
import {PayrollMachine} from './machine.mjs';import {ReadOnlyContext} from './context.mjs';import {jevEvaluator} from './jev.mjs';import {odooTransport} from './transport.mjs';import {schedule,journal} from './scheduler.mjs';import {employeeTask} from './actions.mjs';import {planBuilder} from './plan.mjs';import {rpcTasks} from './rpc_actions.mjs';import {hash} from '../mapping/packet.mjs';
const here=dirname(fileURLToPath(import.meta.url)),lab=resolve(here,'..'),read=p=>JSON.parse(readFileSync(p));
async function main(){
 if(!process.argv[2])throw Error('Explicit run configuration required');const runConfig=read(resolve(process.argv[2]));
 const m=read(runConfig.manifest??join(lab,'runs/branching-write-tenant.json'));if(m.phase!=='ready'||m.createdBy!=='jev-branching-lab')throw Error('Fresh disposable tenant required');
 const out=resolve(runConfig.out);mkdirSync(out,{mode:0o700});const startedAt=new Date().toISOString(),started=performance.now();const audit=journal(join(out,'odoo-events.jsonl'));const save=(name,x)=>writeFileSync(join(out,name),JSON.stringify(x,null,2)+'\n',{flag:'wx',mode:0o600,flush:true});
 const prior=read(runConfig.priorReport).budget;
 const jev=await jevEvaluator({out,maxCalls:runConfig.maxCalls,priorReserved:prior.reserved,priorCalls:prior.priorDispatchReservations+prior.calls,maxTotalCalls:runConfig.maxTotalCalls,maxTotalReserved:runConfig.maxTotalReserved}),{rpc,context:transport}=odooTransport({python:'/root/code/eisledger/.venv/bin/python',secret:m.secret,tenant:m.tenant,database:m.database,companyId:m.companyId,audit}),context=new ReadOnlyContext({tenant:m.tenant,transport});
 const fixture=read(join(lab,'runs/mapping-frozen-v5/fixtures.json'))[0],metadata=read(join(lab,'runs/mapping-frozen-v5/metadata.json'));
 fixture.sources=fixture.sources.filter(d=>d.view==='ocr').map(d=>({...d,primary:true}));
 save('manifest.json',{tenant:m.tenant,database:m.database,sourceSelection:'live Jev with retained Tesseract OCR only; no embedded text, labels, scripted answers, PDFs or images',retention:'TypeSafe provider retention, synthetic only',codeHashes:Object.fromEntries(readdirSync(here).filter(f=>f.endsWith('.mjs')).map(f=>[f,hash(readFileSync(join(here,f)))])),sourceHashes:fixture.sources.filter(d=>d.primary).map(d=>d.sourceSha256)});
 const machine=new PayrollMachine({tenant:m.tenant,companyId:m.companyId,documents:fixture.sources.filter(d=>d.primary).map(({role,...d})=>d),metadata,context,evaluate:jev.ask});let employeeRun,writeRun,finalContext,continuation;
 try{
  materializeSources(fixture.sources.filter(d=>d.primary),{sourceWorkspace:'/srv/eisledger-test/tenants/tnt_62ba41ea504158d0a20f/workspace',targetWorkspace:m.workspace,audit});
  // Jev sees current installed field metadata, never retained accounting outcomes.
  for(const model of ['hr.employee','hr.contract','eisledger.lu.tax.card','res.company','hr.payslip'])metadata.fields[model]=await rpc(model,'fields_get',[],{attributes:['type','required','relation','selection','help']});
  await machine.classify();await machine.extractFacts();await machine.match('company');await machine.match('employee',['company']);
  if(!machine.state.stopped&&machine.state.records.employee?.choice==='NEW'){
   const keys=['employee_name','employee_ccss','employee_birth'];if(keys.every(k=>machine.state.facts[k]?.usable)){
    const f=machine.state.facts,values={name:f.employee_name.value,lu_ccss_matricule:f.employee_ccss.value,birthday:f.employee_birth.value,lu_identity_evidence_reference:f.employee_ccss.source.sourcePath,lu_identity_evidence_sha256:f.employee_ccss.source.sourceSha256};
    employeeRun=await schedule([employeeTask({rpc})],{initial:{'company.id':m.companyId,'employee.inputs':values},audit});
    if(employeeRun.errors.length)throw Error('Employee operation requires reconciliation');
    const id=employeeRun.facts['employee.id'];const row=(await rpc('hr.employee','read',[[id],['id','name','company_id','birthday','lu_ccss_matricule']],{}))[0];machine.state.records.employee={choice:`employee_${id}`,id,record:row};
    audit.append({event:'employee_published_to_jev_context',id});
   }
  }
  // These Jev questions now receive fresh Odoo queries, including the ID written above.
  await machine.match('contract',['company','employee']);await machine.match('tax_card',['company','employee']);await machine.match('structure',['company']);await machine.match('calendar',['company']);await machine.configuration();
  if(!machine.state.stopped){
   const records=context.audit.flatMap(s=>s.records.map(r=>({...r,model:s.query.model,tenant:m.tenant,origin:'current live Odoo query'})));
   const er=machine.state.records.employee;if(er?.id)records.push({...er.record,key:`employee_${er.id}`,model:'hr.employee',tenant:m.tenant,origin:'verified live write'});
   const current={...fixture,tenant:m.tenant,records,recordScope:{...fixture.recordScope,company:m.companyId}};
   const compiled=planBuilder(current,metadata)(machine.state);save('compiled.json',compiled);
   if(er?.id){
    const oldWorkspace='/srv/eisledger-test/tenants/tnt_62ba41ea504158d0a20f/workspace';
    for(const f of compiled.filePreconditions){const source=resolve(oldWorkspace,f.source),dest=resolve(m.workspace,f.destination);if(!source.startsWith(oldWorkspace+'/')||!dest.startsWith(m.workspace+'/archive/'))throw Error('Archive boundary');const bytes=readFileSync(source);if(hash(bytes)!==f.sha256)throw Error('Source integrity');mkdirSync(dirname(dest),{recursive:true});copyFileSync(source,dest);if(hash(readFileSync(dest))!==f.sha256)throw Error('Archive integrity');}
    writeRun=await schedule(rpcTasks(compiled.rpcPlan,{rpc,context,audit,tenant:m.tenant,companyId:m.companyId}).reverse(),{initial:{'result.employee':er.id},audit,readConcurrency:2});
    if(writeRun.errors.some(e=>e.reason==='reconciliation_required'))throw Error('Write requires reconciliation');
    finalContext={};for(const kind of ['employee','contract','tax_card'])finalContext[kind]=await context.fetch(kind,{tenant:m.tenant,companyId:m.companyId,employeeId:er.id});
    const r=await machine.ask('post_write_context',{companyId:m.companyId,employeeId:er.id,currentOdoo:finalContext,payrollConfiguration:await context.fetch('configuration',{tenant:m.tenant,companyId:m.companyId}),pendingNodes:machine.state.pendingNodes,periodFacts:Object.fromEntries(Object.entries(machine.state.facts).filter(([k])=>k.startsWith('period_')))}, {next:{type:'choice',instructions:'Using these current records and period facts, what should happen next? This question cannot authorize calculation or payment.',criteria:{resolve_configuration:'Check or resolve payroll journal/account configuration and native Odoo preparation requirements',resolve_identity:'Employee, contract or tax-card identity/applicability is unresolved',resolve_period:'Required period inputs are missing or conflicting',unsupported:'Another unresolved situation needs Sol'}}});
    if(r)save('post-write-decision.json',r);
    if(!machine.state.stopped)continuation=await payrollContinuation({rpc,jev,audit,save,state:machine.state,finalContext,companyId:m.companyId});
   }
  }
 }catch{machine.state.failure='run_stopped_requires_review';}
 finally{save('report.json',{budget:jev.budget,startedAt,elapsedMs:performance.now()-started,state:machine.state,employeeRun,writeRun,finalContext,continuation,contextQueries:context.audit,arithmetic:'Odoo only; see continuation for calculation and artifact status'});audit.close();console.log(JSON.stringify({out,calls:jev.budget.calls,cost:jev.budget.reportedCost,providerStopped:jev.budget.stopped,writeStatus:writeRun?.status,failure:machine.state.failure,handoffs:machine.state.handoffs.map(h=>({node:h.node,reason:h.reason}))}));}
}
main().catch(()=>{console.error('Live lab stopped; inspect retained evidence, then clean up the owned tenant.');process.exitCode=1;});
