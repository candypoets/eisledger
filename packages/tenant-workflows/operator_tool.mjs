// Tenant-local publication/replay adapter. It never schedules nested handlers.
import {readFileSync,appendFileSync} from 'node:fs';
import {dirname,join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {Registry,upsertEvent,getEvent,replayEvent} from '../workflow-runtime/index.mjs';
import {hash,textHash} from '../workflow-runtime/registry.mjs';
import {tenantRpc} from './accounting_rpc.mjs';
import {eventCatalog} from './event_catalog.mjs';

export function respectOperatorResolution(handler){
 return async ctx=>{
  // Native ledger proof cannot replace source dating and its archive facets.
  // This stage must publish its own successor (or preserve its precise blocker).
  if(ctx.event.kind==='document.period_required'){await handler(ctx);return;}
  const outcome=ctx.registry.all("SELECT id,content FROM domain_events WHERE kind='accounting.operator_recorded' AND bucket='finalized'")
   .find(row=>(JSON.parse(row.content).resolvedEventIds??[]).includes(ctx.event.id));
  if(outcome){ctx.finalize({reason:'resolved_by_verified_operator_outcome',detail:{outcomeId:outcome.id}});return;}
  await handler(ctx);
 };
}

export async function publishOperatorRecords({registry,job,payload,rpc,ctx}){
 const records=payload.records;
 if(!Array.isArray(records)||!records.length)throw Error('Verified record publication requires records');
 const mailId='mail:'+textHash(job.message.external_message_id);
 if(!getEvent(registry,mailId))throw Error('Register this intake through the batch tool before publishing');
 const events=registry.all('SELECT id FROM domain_events').map(row=>getEvent(registry,row.id));
 const outcomes=[];
 for(const record of records){
  if(typeof record.model!=='string'||!Number.isSafeInteger(record.id)||record.id<1)throw Error('Native model and record ID required');
  const sources=(record.source_hashes??[]).map(sha=>{
   const source=registry.get('SELECT document_id FROM extractions WHERE source_hash=?',sha);
   if(!source)throw Error('Source hash is absent from this tenant evidence');
   return {documentId:source.document_id,sha256:sha};
  });
  const fields=record.model==='account.move'?['id','ref','name','move_type','state','company_id','amount_total','amount_tax','amount_residual','payment_state','currency_id','line_ids','write_date']:
   record.model==='res.company'?['id','name','vat','company_registry','write_date']:
   record.model==='account.bank.statement.line'?['id','company_id','is_reconciled','payment_ref','amount','write_date']:['id','display_name','write_date'];
  const [native]=await rpc(record.model,'read',[[record.id],fields]);
  if(!native||native.id!==record.id)throw Error('Native record read-back failed');
  if(native.company_id&&native.company_id[0]!==registry.identity.companyId)throw Error('Native record belongs to a different company');
  if(record.model==='res.company'&&record.id!==registry.identity.companyId)throw Error('Company identity mismatch');
  const alreadyResolvedEventIds=[];
  const resolved=(record.resolved_keys??[]).map(key=>{
   const matches=events.filter(e=>e.id===key||textHash(e.id).slice(0,12)===key);
   if(matches.length!==1)throw Error('Resolution must reference a retained event');
   if(!sources.length)throw Error('Resolving an accounting exception requires retained source references');
   // Ordinary dispatch may finish an exception between enqueue and publication.
   // Preserve that reference without reopening it or failing verified records.
   if(matches[0].bucket==='finalized'){alreadyResolvedEventIds.push(matches[0].id);return null;}
   if(!['failed','replayable','ready'].includes(matches[0].bucket))throw Error('Resolution stage is currently executing');
   if(record.model==='account.move'&&native.state!=='posted')throw Error('A draft cannot resolve a posted-accounting exception');
   if(record.model==='account.bank.statement.line'&&native.is_reconciled!==true)throw Error('Unreconciled native line cannot resolve reconciliation');
   return matches[0].id;
  }).filter(Boolean);
  outcomes.push({records:[{model:record.model,...native}],evidence:sources,resolvedEventIds:resolved,
   ...(alreadyResolvedEventIds.length?{alreadyResolvedEventIds}:{}),note:record.note??null});
 }
 {
  for(const content of outcomes){
   for(const evidence of content.evidence){
    // An earlier publication owns this immutable source archive envelope.
    // Later native outcomes retain their own current-run provenance below.
    const archiveId=`operator:archive:${evidence.documentId}:${evidence.sha256}`;
    if(getEvent(registry,archiveId))continue;
    const row=registry.get('SELECT id FROM extractions WHERE document_id=? ORDER BY rowid DESC',evidence.documentId);
    const source=row?registry.extraction(row.id):null;
    if(source?.provenance?.sourcePath&&ctx.services.archive){
     const extension=source.provenance.sourcePath.match(/\.[a-zA-Z0-9]{1,10}$/)?.[0]??'.bin';
     const archive=await ctx.services.archive.copy({documentId:evidence.documentId,
      sourcePath:source.provenance.sourcePath,sourceHash:evidence.sha256,
      archivePath:`archive/supporting_documents/undated/${evidence.documentId}${extension}`});
     ctx.enqueue('document.archived',{documentId:evidence.documentId,category:'supporting_documents',...archive},
      {id:archiveId,caseId:mailId,tags:{run_id:job.id}});
    }
   }
   const id=`run:${hash(job.id)}:operator:${hash(content)}`;
   ctx.enqueue('accounting.operator_recorded',content,{id,caseId:mailId,tags:{run_id:job.id,unblocked_by:content.evidence}});
   const kind=content.records[0].model==='res.company'?'accounting.configuration_updated':'accounting.ledger_adjusted';
   ctx.enqueue(kind,content,{id:id+':changed',caseId:mailId,tags:{run_id:job.id,unblocked_by:content.evidence}});
   if(content.records[0].model==='res.company')ctx.enqueue('invoice.company_updated',{company:content.records[0]},
    {id:id+':company',caseId:mailId,tags:{run_id:job.id,unblocked_by:content.evidence}});
  }
 }
 return {published:outcomes.length,instructions:'Run the batch tool to drain these ordinary events and refresh affected vault artifacts.'};
}

export async function operatorUpdateRequested(ctx){
 await publishOperatorRecords({registry:ctx.registry,job:ctx.services.job,payload:ctx.event.content,rpc:ctx.services.rpc,ctx});
 ctx.finalize();
}

async function main(){
 const request=JSON.parse(readFileSync(process.argv[2],'utf8')),config=request.config;
 const job=JSON.parse(readFileSync(config.jobPath,'utf8'));
 if(job.tenant.id!==config.identity.tenantId)throw Error('Operator job tenant mismatch');
 const registry=new Registry({path:join(config.workspace,'internal/workflows/registry.sqlite'),...config.identity});
 try{
  const rpc=tenantRpc({identity:config.identity,audit:{append:event=>
   appendFileSync(join(config.workspace,'internal/workflows/operator-odoo.jsonl'),JSON.stringify(event)+'\n',{mode:0o600})}});
  if(await rpc('ir.config_parameter','get_param',['database.uuid'])!==config.identity.ledgerId)throw Error('Ledger incarnation mismatch');
  const result=await registry.withJob(async()=>{
   if(request.command==='record'){
    const mailId='mail:'+textHash(job.message.external_message_id);
    if(!getEvent(registry,mailId))throw Error('Register this intake through the batch tool first');
    upsertEvent(registry,{id:`run:${hash(job.id)}:operator-request:${hash(request.payload)}`,kind:'accounting.operator_update_requested',
     caseId:mailId,parentId:mailId,content:request.payload,tags:{run_id:job.id}},{actor:'job:'+job.id,catalog:eventCatalog});
    return {queued:true,instructions:'Run the batch tool to verify native records, publish outcomes and refresh affected vault artifacts.'};
   }
   if(request.command==='replay'){
    const event=getEvent(registry,request.payload.eventId);
    if(!event||!['failed','replayable'].includes(event.bucket))throw Error('Replay requires an unresolved stage');
    replayEvent(registry,event.id,{actor:'job:'+job.id,reason:'Hybrid accounting operator: changed evidence/configuration'});
    return {key:textHash(event.id).slice(0,12),state:'ready',instructions:'Run the batch tool to execute the replay.'};
   }
   throw Error('Unknown operator command');
  });
  process.stdout.write(JSON.stringify(result)+'\n');
 }finally{registry.close();}
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url))await main();
