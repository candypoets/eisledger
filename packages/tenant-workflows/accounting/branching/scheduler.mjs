import {openSync,writeSync,fsyncSync,closeSync} from 'node:fs';
// A run journal is exclusive. An interrupted write is never automatically replayed.
export function journal(path){const fd=openSync(path,'wx',0o600);return {append(event){writeSync(fd,JSON.stringify({...event,at:new Date().toISOString()})+'\n');fsyncSync(fd);},close(){closeSync(fd);}};}
export async function schedule(tasks,{initial={},audit={append(){}},readConcurrency=4}={}){
 if(!Number.isInteger(readConcurrency)||readConcurrency<1)throw Error('Invalid concurrency');
 const ids=new Set(),producers=new Map();
 for(const t of tasks){if(ids.has(t.id)||!t.id||!['read','write','decision'].includes(t.kind)||!Array.isArray(t.requires)||!Array.isArray(t.produces)||typeof t.run!=='function')throw Error('Invalid task');ids.add(t.id);for(const key of t.produces){if(producers.has(key)||Object.hasOwn(initial,key))throw Error('Duplicate fact producer');producers.set(key,t.id);}}
 // Reject cycles before any effect. Missing external facts become explicit blocked tasks.
 const visiting=new Set(),done=new Set(),byId=new Map(tasks.map(t=>[t.id,t]));
 function visit(id){if(visiting.has(id))throw Error('Dependency cycle');if(done.has(id))return;visiting.add(id);for(const r of byId.get(id).requires){const p=producers.get(r);if(p)visit(p);}visiting.delete(id);done.add(id);}
 for(const t of tasks)visit(t.id);
 const facts=structuredClone(initial),status=Object.fromEntries(tasks.map(t=>[t.id,'pending'])),errors=[];
 async function execute(t){status[t.id]='running';const input=Object.fromEntries(t.requires.map(k=>[k,structuredClone(facts[k])]));audit.append({event:'intent',task:t.id,kind:t.kind,input});
  try{const output=await t.run(input);if(!output||typeof output!=='object'||Object.keys(output).length!==t.produces.length||t.produces.some(k=>!Object.hasOwn(output,k)))throw Error('Invalid task output');
   if(t.kind==='write'&&typeof t.verify!=='function')throw Error('Write task requires verification');
   if(t.verify&&await t.verify(output,input)!==true)throw Error('Verification failed');
   audit.append({event:'verified',task:t.id,output});Object.assign(facts,structuredClone(output));status[t.id]='complete';
  }catch{status[t.id]=t.kind==='write'?'reconciliation_required':'needs_sol';errors.push({task:t.id,reason:status[t.id]});audit.append({event:'failure',task:t.id,status:status[t.id],retry:false});}
 }
 // Verification must exist before a write is dispatched.
 for(const t of tasks)if(t.kind==='write'&&typeof t.verify!=='function')throw Error('Write task requires verification');
 while(true){const ready=tasks.filter(t=>status[t.id]==='pending'&&t.requires.every(k=>Object.hasOwn(facts,k)));if(!ready.length)break;
  const reads=ready.filter(t=>t.kind!=='write');if(reads.length){await Promise.all(reads.slice(0,readConcurrency).map(execute));}
  else{await execute(ready[0]);if(status[ready[0].id]==='reconciliation_required')break;}
 }
 const blocked=tasks.filter(t=>status[t.id]==='pending').map(t=>({task:t.id,requires:t.requires.filter(k=>!Object.hasOwn(facts,k))}));
 audit.append({event:'finished',status,blocked,errors});return {facts,status,blocked,errors};
}

