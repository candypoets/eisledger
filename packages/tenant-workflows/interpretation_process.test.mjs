import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,writeFileSync,readFileSync,existsSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createAccountInterpreter} from './account_interpreter.mjs';
const input={primaryInvoice:{id:'source',text:'Office services'},supportingEvidence:[],accounts:[{id:1,meaning:'External services'}]};
const output={decision:'selected',account_id:1,rationale:'Source states the service',blocker:null,evidence:[{document_id:'source',passage_id:'d0_p0'}]};
function setup(t,script){
 const root=mkdtempSync(join(tmpdir(),'interpretation-process-'));t.after(()=>rmSync(root,{recursive:true,force:true}));
 const executable=join(root,'fake-codex.mjs');writeFileSync(executable,`#!${process.execPath}\n${script}`,{mode:0o700});return {root,executable};
}
test('actual CLI wrapper accepts completed source-bound output and records process disposition',async t=>{
 const {root,executable}=setup(t,`import {writeFileSync} from 'node:fs';const args=process.argv.slice(2);writeFileSync(args[args.indexOf('--output-last-message')+1],${JSON.stringify(JSON.stringify(output))});console.log(JSON.stringify({type:'turn.completed',usage:{input_tokens:5,cached_input_tokens:0,output_tokens:2}}));`);
 const interpret=createAccountInterpreter({out:root,executable,timeoutMs:5000});assert.equal((await interpret(input)).account_id,1);
 const state=JSON.parse(readFileSync(join(root,interpret.budget.attempt,'call-0/process.json')));
 assert.equal(state.exitCode,0);assert.equal(state.timedOut,false);assert.equal(interpret.budget.inFlight,0);assert.equal(interpret.budget.reportedUsage.calls,1);
});
test('deadline kills launcher descendants and never accepts their late valid output',{skip:process.platform==='win32'},async t=>{
 const grandchild=`process.on('SIGTERM',()=>{});setTimeout(()=>require('node:fs').writeFileSync(process.argv[1],${JSON.stringify(JSON.stringify(output))}),500);setInterval(()=>{},100);`;
 const {root,executable}=setup(t,`import {spawn} from 'node:child_process';import {writeFileSync} from 'node:fs';import {dirname,join} from 'node:path';const args=process.argv.slice(2),out=args[args.indexOf('--output-last-message')+1];process.on('SIGTERM',()=>{});const child=spawn(process.execPath,['-e',${JSON.stringify(grandchild)},out],{stdio:'inherit'});writeFileSync(join(dirname(out),'pids.json'),JSON.stringify([process.pid,child.pid]));setInterval(()=>{},100);`);
 const interpret=createAccountInterpreter({out:root,executable,timeoutMs:300,maxTimeoutRetries:0});const start=performance.now();
 await assert.rejects(interpret(input),error=>error.cause?.code==='interpretation_timeout');assert.ok(performance.now()-start<5000);
 const directory=join(root,interpret.budget.attempt,'call-0');
 assert.equal(existsSync(join(directory,'validated.json')),false);assert.equal(interpret.budget.failed,1);assert.equal(interpret.budget.inFlight,0);
 assert.equal(JSON.parse(readFileSync(join(directory,'failure.json'))).code,'interpretation_timeout');
 for(const pid of JSON.parse(readFileSync(join(directory,'pids.json')))){
  try{const status=readFileSync(`/proc/${pid}/status`,'utf8');assert.match(status,/State:\s+Z/,`Process ${pid} remains live`);}catch(error){if(error.code!=='ENOENT')throw error;}
 }
});
test('spawn failure has a diagnostic code without returning private process details',async t=>{
 const root=mkdtempSync(join(tmpdir(),'interpretation-launch-'));t.after(()=>rmSync(root,{recursive:true,force:true}));
 const interpret=createAccountInterpreter({out:root,executable:join(root,'absent'),timeoutMs:300});
 await assert.rejects(interpret(input),error=>error.cause?.code==='interpretation_launch_failed');
 assert.equal(interpret.budget.failed,1);assert.equal(interpret.budget.inFlight,0);
 assert.equal(JSON.parse(readFileSync(join(root,interpret.budget.attempt,'call-0/process.json'))).launchFailed,true);
});
