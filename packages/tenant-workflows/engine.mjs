import {recoveryCandidates} from './accounting_recovery.mjs';
import {documentClassificationDependencies} from './document_events.mjs';
import { readFileSync, mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { upsertEvent, runEventLoop, getEvent, replayEvent, enqueueAtFixedPoint } from "../workflow-runtime/index.mjs";
import { json, hash } from "../workflow-runtime/registry.mjs";
import { documentsFromManifest } from "./document_manifest.mjs";
import { registerDocument, digest } from "./document_intake.mjs";
import { documentArchive } from "./document_archive.mjs";
import { mutexes, semaphore } from "./accounting/workflows/concurrency.mjs";
import { eventCatalog } from "./event_catalog.mjs";
import { projectLegacyExecution } from "./legacy_projection.mjs";
import { correspondenceSnapshot } from "./correspondence.mjs";
import {readFileSync as readReply,existsSync} from "node:fs";

export async function runTenantJob({ registry, jobPath, workspace, company, ask, rpc, simulationMode = false, concurrency = 8, draftReply = null, recoverAccounting = null, interpretAccount = null, interpretTax = null, interpretInvoiceTaxes = null, interpretMail = null, interpretInvoice = null, interpretInvoiceStructure = null, resolveCompanyHint = null, resolveBankRelationship = null, interpretInvoiceSettlement = null, interpretPayment = null, interpretDocument = null, companyResearch = null, maxDispatches = 1024, maxHandoffs = 8, operatorPlan = null, finalizeCorrespondence = true }) {
  const job = JSON.parse(readFileSync(jobPath, "utf8"));
  if (job.tenant?.id !== registry.identity.tenantId) throw Error("Tenant workflow identity mismatch");
  const archive = documentArchive(workspace);
  const mailCaseId = `mail:${digest(job.message.external_message_id)}`;
  return registry.withJob(async () => {
    const actor = `job:${job.id}`;
    projectLegacyExecution(registry, { actor });
    const data = { company, message: { subject: job.message.subject ?? "", body: job.message.body ?? "",
      attachments: (job.message.attachments ?? []).map(({ filename, sha256, content_type }) => ({ filename, sha256, contentType: content_type ?? null })) } };
    if (!registry.get("SELECT id FROM cases WHERE id=?", mailCaseId))
      registry.createCase({ caseId: mailCaseId, workflow: "mail-intake", version: "1", data });
    else if (json(registry.case(mailCaseId).data.message) !== json(data.message))
      throw Error("Message identity reused with changed content");
    // Evidence import and document registration are the intake data layer;
    // execution happens only through events below.
    const currentCaseIds = [mailCaseId];
    let manifestError = null;
    const registered = [];
    try {
      const documents = documentsFromManifest({ job, workspace, jobDirectory: dirname(jobPath) });
      for (const document of documents) {
        const evidenceContext = documents.filter((d) => d !== document && d.status === "processed" && !d.warnings.length)
          .map((d) => ({ sourceHash: d.sourceHash, text: d.text }));
        // The bound is explicit: never silently truncate a related source.
        const context = Buffer.byteLength(JSON.stringify(evidenceContext)) <= 6000 ? evidenceContext : [];
        const caseId = registerDocument(registry, { ...document, evidenceContext: context, receivedAt: job.message.received_at, company,
          allowCompanyRefresh:operatorPlan!==null });
        const extraction = registry.evidence(caseId).find((e) => e.role === "document");
        if(!operatorPlan?.document_hashes||operatorPlan.document_hashes.includes(document.sourceHash))
          registered.push({ documentId: caseId.slice("document:".length), caseId, sourcePath: document.sourcePath,
            sourceHash: document.sourceHash, extractionId: extraction?.id ?? null });
        registry.linkCases(mailCaseId, caseId, "supplied_evidence");
        currentCaseIds.push(caseId);
      }
    } catch (error) {
      manifestError = error.message;
    }
    const failureId = `${mailCaseId}:evidence-import`;
    const priorImport = registry.get("SELECT id FROM cases WHERE id=?", failureId);
    if (manifestError || priorImport) {
      if (!priorImport) registry.createCase({ caseId: failureId, workflow: "evidence-import-review", version: "1", data: { error: manifestError } });
      currentCaseIds.push(failureId);
    }
    const existingMail = getEvent(registry, mailCaseId);
    upsertEvent(registry, { id: mailCaseId, kind: "email.received", caseId: mailCaseId,
      timestamp: job.message.received_at ?? undefined,
      tags: existingMail?.tags??{run_id:job.id},
      // Message identity is checked above. Extraction repairs are new evidence,
      // never corrections to the original email envelope.
      content: existingMail?.content ?? { ...data, documents: registered } }, { actor, catalog: eventCatalog });
    if(operatorPlan&&existingMail){
      const interpretationId=`${mailCaseId}:operator-interpret:${hash({goal:operatorPlan.goal,hints:operatorPlan.hints})}`;
      upsertEvent(registry,{id:interpretationId,kind:'email.interpret_requested',caseId:mailCaseId,parentId:mailCaseId,
        content:{},tags:{run_id:job.id}},{actor,catalog:eventCatalog});
    }
    if (currentCaseIds.includes(failureId))
      // Each distinct import state is its own immutable event; the latest one
      // supersedes earlier import blockers in the snapshot read model.
      upsertEvent(registry, { id: `${failureId}:${hash({ error: manifestError }).slice(0, 16)}`,
        kind: "email.evidence_import", caseId: failureId,
        parentId: mailCaseId, tags:getEvent(registry,`${failureId}:${hash({error:manifestError}).slice(0,16)}`)?.tags??{run_id:job.id}, content: { error: manifestError } }, { actor, catalog: eventCatalog });
    // First-pass document.received events come from the email.received
    // handler (spam never classifies). A later re-extraction of an already
    // routed document is new information and gets its own event here.
    let newlyRegisteredExtraction=false;
    const publishCurrentDocuments = () => {
      const row=registry.all("SELECT content FROM domain_events WHERE kind='email.routed' AND root_id=? ORDER BY rowid DESC",mailCaseId)[0];
      const route=row?JSON.parse(row.content).route:getEvent(registry,mailCaseId)?.result?.route;
      const interpreted=registry.get("SELECT id FROM domain_events WHERE kind='email.interpreted' AND root_id=?",mailCaseId);
      if(interpretMail&&!interpreted)return;
      if (route && route !== "spam")
      for (const document of registered) {
        if(!getEvent(registry,`${document.caseId}:${document.extractionId}`))newlyRegisteredExtraction=true;
        upsertEvent(registry, { id: `${document.caseId}:${document.extractionId}`,
          kind: "document.received", caseId: document.caseId, parentId: mailCaseId,
          dependencies:getEvent(registry,`${document.caseId}:${document.extractionId}`)?.dependencies??documentClassificationDependencies,
          tags:getEvent(registry,`${document.caseId}:${document.extractionId}`)?.tags??{run_id:job.id},
          content: { documentId: document.documentId, extractionId: document.extractionId } },
          { actor, catalog: eventCatalog });
      }
    };
    publishCurrentDocuments();
    // A repaired extraction is new evidence for this same immutable email.
    // Reassess only the failed routing gate that lacked a supported path; its
    // broad document-kind subscriptions remain unchanged.
    const requestGate=getEvent(registry,`${mailCaseId}:requested-work`);
    if(existingMail&&newlyRegisteredExtraction&&requestGate?.bucket==='failed'&&
       requestGate.reason==='request_requires_supported_accounting_path')
      replayEvent(registry,requestGate.id,{actor,reason:'New source extraction for the same email'});
    const contextContent={identity:registry.identity,company};
    const contextId=`tenant-context:${hash(contextContent)}`;
    upsertEvent(registry,{id:contextId,kind:'tenant.context_verified',caseId:mailCaseId,parentId:mailCaseId,
      content:contextContent,tags:getEvent(registry,contextId)?.tags??{run_id:job.id}},{actor,catalog:eventCatalog});
    const services={ask,rpc,archive,workspace,company,simulationMode:simulationMode===true,withLock:mutexes(),rowAdmission:semaphore(concurrency),concurrency,
      receivedHistory:job.previous_correspondence??[],runId:job.id,job,draftReply,recoverAccounting,interpretAccount,interpretTax,interpretInvoiceTaxes,interpretMail,interpretInvoiceStructure,resolveCompanyHint,resolveBankRelationship,interpretInvoiceSettlement,interpretPayment,interpretDocument,companyResearch,operatorPlan};
    const execution={accounting:[],vault:[],correspondence:null,complete:false,stopped:null};
    let remaining=maxDispatches,handoffs=0,plannedHandoff=0;
    const dispatch=async(phase,extra={})=>{
      if(remaining<1)return {complete:false,stopped:'max_dispatches',dispatched:0};
      const result=await runEventLoop(registry,eventCatalog,{actor,services,concurrency:phase==='vault'?1:concurrency,
        phase,maxDispatches:remaining,onOutcome:event=>{if(event.id===mailCaseId)publishCurrentDocuments();},...extra});
      remaining-=result.dispatched;return result;
    };
    const accountingReady=()=>registry.all("SELECT kind FROM domain_events WHERE bucket='ready' OR claim IS NOT NULL").some(e=>(eventCatalog.spec(e.kind)?.phase??'accounting')==='accounting');
    const settledId=`run:${hash(job.id)}:accounting-settled${operatorPlan?':'+hash(operatorPlan):''}`;
    for(;;){
      const accounting=await dispatch('accounting');execution.accounting.push(accounting);
      if(!accounting.complete){execution.stopped=accounting.stopped;break;}
      const routing=registry.get("SELECT content FROM domain_events WHERE kind='email.routed' AND root_id=? ORDER BY rowid DESC",mailCaseId);
      // An upstream repair can expose a new downstream failure. Review those
      // new stages in the same session without repeating unchanged cases.
      const reviewed=new Set(registry.all("SELECT content,tags FROM domain_events WHERE kind='accounting.recovery_requested'")
        .filter(row=>JSON.parse(row.tags).run_id===job.id).flatMap(row=>JSON.parse(row.content).eventIds??[]));
      const candidates=recoverAccounting&&(!routing||JSON.parse(routing.content).route!=='spam')?recoveryCandidates(registry,job.id).filter(event=>!reviewed.has(event.id)):[];
      const recoveryId=`run:${hash(job.id)}:accounting-recovery:${hash(candidates.map(event=>event.id))}`;
      if(candidates.length&&!getEvent(registry,recoveryId)){
        upsertEvent(registry,{id:recoveryId,kind:'accounting.recovery_requested',caseId:mailCaseId,parentId:mailCaseId,content:{eventIds:candidates.map(e=>e.id)},tags:{run_id:job.id}},{actor,catalog:eventCatalog});
        continue;
      }
      const settled=enqueueAtFixedPoint(registry,eventCatalog,{id:settledId,kind:'accounting.settled',caseId:mailCaseId,
        parentId:mailCaseId,content:{runId:job.id,mailEventId:mailCaseId},tags:{run_id:job.id}},{actor,phase:'accounting'});
      if(!settled.complete)continue;
      if(handoffs>plannedHandoff){
        for(const [kind,suffix,content] of [['vault.plan','plan',{runId:job.id,mailEventId:mailCaseId}],['vault.unmatched_review','unmatched',{runId:job.id}]])
          upsertEvent(registry,{id:`${settledId}_${suffix}_${handoffs}`,kind,caseId:mailCaseId,parentId:settledId,content,tags:{run_id:job.id}},{actor,catalog:eventCatalog});
        plannedHandoff=handoffs;
      }
      const vault=await dispatch('vault',{yieldWhen:accountingReady});execution.vault.push(vault);
      if(vault.stopped==='phase_handoff'){
        if(++handoffs>maxHandoffs){execution.stopped='max_phase_handoffs';break;}
        continue;
      }
      if(!vault.complete){execution.stopped=vault.stopped;break;}
      if(accountingReady())continue;
      const vaultSettled=enqueueAtFixedPoint(registry,eventCatalog,{id:`run:${hash(job.id)}:vault-settled${operatorPlan?':'+hash(operatorPlan):''}`,kind:'vault.settled',
        caseId:mailCaseId,parentId:settledId,content:{runId:job.id},tags:{run_id:job.id}},{actor,phases:['accounting','vault']});
      if(!vaultSettled.complete)continue;
      execution.complete=true;break;
    }
    // A new message can wake work rooted in an older message. Include the
    // cases actually attempted by this job, retaining unrelated history only
    // in the tenant-wide case trail rather than the current response results.
    for (const id of registry.all(`SELECT DISTINCT e.case_id FROM domain_events e
      WHERE e.case_id LIKE 'accounting:%' AND (e.root_id=? OR EXISTS (
        SELECT 1 FROM event_attempts a WHERE a.event_id=e.id AND a.actor=?
      ))`, mailCaseId, actor).map((r) => r.case_id))
      if (!currentCaseIds.includes(id)) currentCaseIds.push(id);
    const correspondenceId=`run:${hash(job.id)}:correspondence`;
    if(execution.complete&&finalizeCorrespondence){
      const existing=getEvent(registry,correspondenceId);
      upsertEvent(registry,{id:correspondenceId,kind:'correspondence.requested',caseId:mailCaseId,parentId:mailCaseId,
        content:existing?.content??{job,mailCaseId,currentCaseIds},dependencies:[],tags:{run_id:job.id}},{actor,catalog:eventCatalog});
      // Draft failure is retryable independently; neither finalized accounting
      // nor finalized vault events are replayed by this operation.
      if(existing?.bucket==='failed')replayEvent(registry,correspondenceId,{actor,reason:'Retry final correspondence only'});
      execution.correspondence=await dispatch('correspondence',{eventIds:[correspondenceId]});
    }
    const snapshot=correspondenceSnapshot(registry,{job,mailCaseId,currentCaseIds});
    const destination=join(workspace,'internal/correspondence');mkdirSync(destination,{recursive:true,mode:0o700});
    const snapshotPath=join(destination,`${digest(job.id)}.state.json`);
    // The compatibility output is a read view, never registered as an outcome.
    writeFileSync(snapshotPath,json(snapshot)+'\n',{mode:0o600,flush:true});
    const replyPath=join(destination,`${digest(job.id)}.reply.json`);
    const finalEvent=getEvent(registry,correspondenceId);
    return {snapshot,snapshotPath,execution,replyPath:finalEvent?.bucket==='finalized'&&existsSync(replyPath)?replyPath:null,
      reply:finalEvent?.bucket==='finalized'&&existsSync(replyPath)?JSON.parse(readReply(replyPath,'utf8')):null};
  }, {concurrency});
}
