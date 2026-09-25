import {spawn} from 'node:child_process';
import {appendFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {semaphore} from './accounting/workflows/concurrency.mjs';

// Invoice and account interpreters each have their own queue, but run in one
// resource-bounded worker. Share admission so their native CLI thread pools do
// not together exhaust the container's process limit and starve Odoo RPCs.
const admitProcess=semaphore(2);

// CLI launchers may wrap Node and a native process. Own the entire process
// group so a timed-out wrapper cannot leave its interpretation running.
export function runInterpretationProcess({executable,args,env,prompt,directory,timeoutMs}){
 return admitProcess(()=>new Promise((resolve,reject)=>{
  const grouped=process.platform!=='win32',started=performance.now();
  const child=spawn(executable,args,{env,detached:grouped,stdio:['pipe','pipe','pipe']});
  let timedOut=false,launchFailed=false,killTimer;
  const kill=signal=>{
   if(!child.pid)return;
   try{if(grouped)process.kill(-child.pid,signal);else child.kill(signal);}catch(error){if(error.code!=='ESRCH')child.kill(signal);}
  };
  const timer=setTimeout(()=>{timedOut=true;kill('SIGTERM');killTimer=setTimeout(()=>kill('SIGKILL'),2000);},timeoutMs);
  child.stdout.on('data',data=>appendFileSync(join(directory,'events.jsonl'),data,{mode:0o600}));
  child.stderr.on('data',data=>appendFileSync(join(directory,'stderr.log'),data,{mode:0o600}));
  child.stdin.on('error',()=>{});
  child.on('error',()=>{launchFailed=true;clearTimeout(timer);clearTimeout(killTimer);kill('SIGKILL');});
  child.on('close',(code,signal)=>{
   clearTimeout(timer);clearTimeout(killTimer);
   // Also terminate descendants that closed inherited pipes before their parent.
   if(grouped||timedOut)kill('SIGKILL');
   try{writeFileSync(join(directory,'process.json'),JSON.stringify({exitCode:code,signal,timedOut,launchFailed,timeoutMs,elapsedMs:performance.now()-started})+'\n',{mode:0o600,flag:'wx'});}catch(error){reject(error);return;}
   if(launchFailed)reject(Object.assign(Error('Interpretation process could not start'),{code:'interpretation_launch_failed'}));
   else if(code===0&&!timedOut)resolve();
   else reject(Object.assign(Error(timedOut?'Interpretation process timed out':'Interpretation process failed'),{code:timedOut?'interpretation_timeout':'interpretation_process_failed'}));
  });
  child.stdin.end(prompt);
 }));
}
