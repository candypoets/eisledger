import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {Registry} from '../workflow-runtime/index.mjs';
import {executionServices} from './accounting_services.mjs';
for(const changed of [false,true])test(`uncertain filing metadata write ${changed?'holds mismatched readback':'recovers exact committed values'}`,async t=>{
 const workspace=mkdtempSync(join(tmpdir(),'report-recovery-'));
 const registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'t',ledgerId:'l',companyId:1});
 registry.createCase({caseId:'c',workflow:'test',version:'1',data:{}});
 t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 let native,writes=0;
 const ctx={registry,case:registry.case('c'),services:{workspace},read:async(_q,fn)=>fn(),review:reason=>{throw Error(reason);}};
 const rpc=async(_model,method,args)=>{if(method==='write'){writes++;native={id:1,...args[1]};throw Error('Response lost after commit');}return [native];};
 const make=()=>executionServices(ctx,rpc,async(_key,fn)=>fn(),'filing-inputs');
 await assert.rejects(make().rpc('res.company','write',[[1],{l10n_lu_ecdf_interface:'ABCDEF'}]),/Response lost/);
 if(changed)native.l10n_lu_ecdf_interface='CHANGED';
 const read=make().rpc('res.company','read',[[1],['l10n_lu_ecdf_interface']]);
 if(changed)await assert.rejects(read,/require_reconciliation/);else assert.equal((await read)[0].l10n_lu_ecdf_interface,'ABCDEF');
 assert.equal(writes,1);
});

for(const discarded of [false,true])test(`invoice create checkpoint ${discarded?'recreates an explicitly deleted trial draft':'does not duplicate an existing draft'}`,async t=>{
 const workspace=mkdtempSync(join(tmpdir(),'invoice-create-recovery-'));
 const registry=new Registry({path:join(workspace,'registry.sqlite'),tenantId:'t',ledgerId:'l',companyId:1});
 registry.createCase({caseId:'c',workflow:'test',version:'1',data:{}});t.after(()=>{registry.close();rmSync(workspace,{recursive:true,force:true});});
 let creates=0;const records=new Set();
 const ctx={registry,case:registry.case('c'),services:{workspace},read:async(_q,fn)=>fn(),review:reason=>{throw Error(reason);}};
 const native=async(_model,method,args)=>{if(method==='create'){creates++;records.add(creates);return creates;}if(method==='unlink'){records.delete(args[0][0]);return true;}throw Error(method);};
 const make=()=>executionServices(ctx,native,async(_key,fn)=>fn(),'invoice-record');
 const values={company_id:1,move_type:'in_invoice',ref:'INV-1'};
 assert.equal(await make().rpc('account.move','create',[values]),1);
 if(discarded)assert.equal(await make().rpc('account.move','unlink',[[1]]),true);
 assert.equal(await make().rpc('account.move','create',[values]),discarded?2:1);
 assert.equal(await make().rpc('account.move','create',[values]),discarded?2:1);
 assert.equal(creates,discarded?2:1);assert.equal(records.size,1);
});
