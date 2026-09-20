// Publish only the reviewed static staging directory. No application deployment.
import {cp,mkdir,readdir,readFile,copyFile,rename,stat} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {join,relative} from 'node:path';
const here=fileURLToPath(new URL('.',import.meta.url));
const stage=join(here,'.build'),live=join(here,'dist');
const snapshot=JSON.parse(await readFile(join(stage,'snapshot.json'),'utf8'));
for(const [path,expected] of Object.entries(snapshot.sources)){
 const actual=createHash('sha256').update(await readFile(join(here,'..',path))).digest('hex');
 if(actual!==expected)throw Error(`Source changed since reviewed build: ${path}. Rebuild and verify first.`);
}
const stamp=new Date().toISOString().replace(/[:.]/g,'-');
const backup=join(here,'.releases',stamp);
await mkdir(backup,{recursive:true});
try{await cp(live,join(backup,'dist'),{recursive:true});}catch(e){if(e.code!=='ENOENT')throw e;}
await mkdir(live,{recursive:true});
async function files(dir){const result=[];for(const item of await readdir(dir,{withFileTypes:true})){const p=join(dir,item.name);if(item.isSymbolicLink())throw Error('No symlinks in static release');if(item.isDirectory())result.push(...await files(p));else if(item.isFile())result.push(p);else throw Error('Unsupported release entry');}return result;}
const entries=await files(stage);
// Existing clients keep working: retain previous hashed assets; switch documents
// and entry pages using rename inside the stable Docker bind-mounted directory.
for(const file of entries.filter(p=>!p.endsWith('.html'))){const target=join(live,relative(stage,file));await mkdir(join(target,'..'),{recursive:true});await copyFile(file,target+'.next');await rename(target+'.next',target);}
for(const name of ['reference.html','index.html']){const target=join(live,name);await copyFile(join(stage,name),target+'.next');await rename(target+'.next',target);}
await stat(join(live,'index.html'));
console.log(JSON.stringify({published:snapshot.contentHash,workflows:snapshot.workflowCount,rollback:join(backup,'dist')},null,2));
