import test from 'node:test';
import assert from 'node:assert/strict';
import {rmSync} from 'node:fs';
import * as execution from './payroll_execution.mjs';
import {tenant,companyId,documents,makeJev,makeRpc,makeWorkspace} from './payroll_fixture.mjs';
for(const mode of ['absent','ambiguous','weak','required','upgraded'])test(`tax card end source: ${mode}`,async t=>{
 const workspace=makeWorkspace();t.after(()=>rmSync(workspace,{recursive:true,force:true}));
 let identityComplete=false;
 const native=makeRpc(),base=makeJev();
 const rpc=async(model,method,...args)=>model==='eisledger.lu.tax.card'&&method==='fields_get'?{valid_to:{type:'date',required:mode==='required'||mode==='upgraded'&&!identityComplete}}:native.rpc(model,method,...args);
 const jev={ask:async(packet,options)=>{
  const result=await base.ask(packet,options);
  if(result.answers.card_to){const choice=mode==='ambiguous'?'AMBIGUOUS':'NONE';result.answers.card_to={choice,probabilities:{[choice]:mode==='weak'?.5:1}};}
  return result;
 }};
 const f={workspace,tenant,companyId,documents,jev,rpc,save(){},audit:{append(){}}};
 const identity=await execution.payrollIdentity(f);identityComplete=true;const employee=await execution.payrollEmployee({...f,checkpoint:identity.checkpoint}),configuration=await execution.payrollConfiguration({...f,checkpoint:employee.checkpoint});
 if(mode==='absent'||mode==='upgraded'){
  assert.ok(configuration.checkpoint,JSON.stringify(configuration));
  const step=configuration.checkpoint.compiled.rpcPlan.steps.find(s=>s.id==='card_apply');
  assert.ok(step);assert.equal(step.args[2].valid_to,false);
 }else assert.equal(configuration.reason,'payroll_identity_or_contract_unresolved');
});
