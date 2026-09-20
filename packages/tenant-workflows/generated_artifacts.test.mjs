import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync,readFileSync,statSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {exportPayrollArtifacts} from './generated_artifacts.mjs';
import {hash} from './accounting/mapping/packet.mjs';

test('native payroll artifacts retain exact bytes, ownership and immutable replay',async t=>{
 const workspace=mkdtempSync(join(tmpdir(),'payroll-artifacts-'));t.after(()=>rmSync(workspace,{recursive:true,force:true}));
 const pdf=Buffer.from('%PDF-1.7\nnative test artifact'),declaration=Buffer.from('native declaration\n');
 const result={continuation:{finalInspection:{cases:[{id:9,period:{from:'2025-03-01',to:'2025-03-31'},payslip:{id:6,payslip_pdf:{attachment_id:8,digest_matches:true,recorded_sha256:hash(pdf)},declaration_artifacts:[{id:4,state:'prepared',artifact:{attachment_id:10,sha256:hash(declaration),mimetype:'text/plain'}}]}}]}}};
 let bad=false;
 const rpc=async(model,method,args)=>{assert.equal(model,'ir.attachment');assert.equal(method,'read');return args[0][0]===8?[{datas:pdf.toString('base64'),res_model:'hr.payslip',res_id:bad?99:6,mimetype:'application/pdf'}]:[{datas:declaration.toString('base64'),res_model:'eisledger.lu.payroll.export',res_id:4,mimetype:'text/plain'}];};
 const exported=await exportPayrollArtifacts({rpc,result,workspace});assert.equal(exported.length,2);
 assert.deepEqual(readFileSync(join(workspace,exported[0].path)),pdf);
 const before=statSync(join(workspace,exported[0].path)).mtimeMs;
 await exportPayrollArtifacts({rpc,result,workspace});assert.equal(statSync(join(workspace,exported[0].path)).mtimeMs,before);
 bad=true;await assert.rejects(exportPayrollArtifacts({rpc,result,workspace}),/integrity failure/);
});
