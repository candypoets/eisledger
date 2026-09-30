import {documentArchive} from './document_archive.mjs';
import {createHash,randomUUID} from 'node:crypto';
import {mkdirSync,writeFileSync,readFileSync,existsSync,renameSync} from 'node:fs';
import {join} from 'node:path';
import {hash,json} from '../workflow-runtime/registry.mjs';
import {correspondenceSnapshot,validateClarificationRequests} from './correspondence.mjs';

export async function correspondenceRequested(ctx){
 const {job,mailCaseId,currentCaseIds}=ctx.event.content;
 const interpreter=ctx.registry.get("SELECT bucket FROM domain_events WHERE id=?",`${mailCaseId}:interpret`);
 if(interpreter?.bucket!=='finalized'&&interpreter)
  ctx.fail('mail_interpretation_incomplete',{owner:'internal_workflow'});
 // Read directly from account buckets and immutable events at draft time.
 const snapshot=correspondenceSnapshot(ctx.registry,{job,mailCaseId,currentCaseIds});
 const directory=join(ctx.services.workspace,'internal/correspondence');mkdirSync(directory,{recursive:true,mode:0o700});
 const snapshotPath=join(directory,`${createHash('sha256').update(job.id).digest('hex')}.state.json`);
 writeFileSync(snapshotPath,json(snapshot)+'\n',{mode:0o600,flush:true});
 const path=join(directory,`${createHash('sha256').update(job.id).digest('hex')}.reply.json`);
 let reply;
 if(snapshot.delivery==='suppress_spam')reply={outcome:'suppressed',subject:'No reply',body:'Unsolicited spam retained; no reply scheduled.',addressed_requests:[]};
 else if(existsSync(path))reply=JSON.parse(readFileSync(path,'utf8'));
 else{
  if(typeof ctx.services.draftReply!=='function')ctx.fail('correspondence_provider_unavailable',{owner:'internal_workflow'});
  reply=await ctx.services.draftReply({snapshot,snapshotPath,job,workspace:ctx.services.workspace});
  if(reply?.outcome!=='drafted'||typeof reply.subject!=='string'||!reply.subject.trim()||typeof reply.body!=='string'||!reply.body.trim())ctx.fail('correspondence_invalid_reply',{owner:'internal_workflow'});
  const expected=snapshot.clientRequests.map(r=>`${r.caseId}/${r.nodeId}`).sort();
  if(!Array.isArray(reply.addressed_requests)||JSON.stringify([...new Set(reply.addressed_requests)].sort())!==JSON.stringify([...new Set(expected)]))ctx.fail('correspondence_request_mismatch',{owner:'internal_workflow'});
 }
 if(reply.outcome==='drafted'){
  try{validateClarificationRequests(reply,snapshot);}catch(error){ctx.fail('correspondence_clarification_invalid',{owner:'internal_workflow',reason:error.message});}
 }
 if(!existsSync(path)){const temp=`${path}.${randomUUID()}.tmp`;writeFileSync(temp,json(reply)+'\n',{mode:0o600,flag:'wx',flush:true});renameSync(temp,path);}
 const archive=reply.outcome==='drafted'?documentArchive(ctx.services.workspace).publishText(`archive/correspondence/undated/draft-${hash(job.id)}.txt`,`Draft correspondence — not sent\nSubject: ${reply.subject}\n\n${reply.body}\n`):null;
 ctx.enqueue('correspondence.drafted',{archive,runId:job.id,clarificationRequests:reply.clarification_requests??[],replyPath:path,sha256:createHash('sha256').update(readFileSync(path)).digest('hex'),delivery:snapshot.delivery,snapshotPath},{tags:{run_id:job.id}});
 ctx.finalize();
}
export const correspondenceCatalog={
 'correspondence.requested':{handler:correspondenceRequested,version:'2',phase:'correspondence'},
 'correspondence.drafted':{terminal:true,phase:'correspondence'},
};
