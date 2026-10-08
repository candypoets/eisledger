import {verifyOpeningMove,verifyComparativeMove} from './opening_native.mjs';
import {verifySourceAllocation} from './accounting/workflows/imported_movement.mjs';
import {CURRENCY_RATE_DEPENDENCIES} from './currency_rates.mjs';
import {mkdirSync,writeFileSync,readFileSync,existsSync} from 'node:fs';
import {join} from 'node:path';
import {getEvent} from '../workflow-runtime/index.mjs';
import {hash} from '../workflow-runtime/registry.mjs';
import {extractBankPdf} from './bank_pdf.mjs';
import {currentBankHints} from './bank_hints.mjs';
export const EVIDENCE_DEPENDENCIES=['document.classified','document.archived','invoice.company_updated','hint.company','hint.company_researched','hint.company_updated',...CURRENCY_RATE_DEPENDENCIES];
const reads = new Set(["read", "search", "search_read", "fields_get", "search_count", "read_group", "inspect", "get_param", "describe_application", "inspect_coverage"]);
export const clean = (x) => JSON.parse(JSON.stringify(x));
export const rid = (v) => (Array.isArray(v) ? v[0] : v);

// Accounting dossiers remain the evidence/audit containers the shared
// executors already write to; the event envelope references them by id.
export function ensureAccountingCase(registry, { kind, caseId, sourceIds, intakeCaseId }) {
  if (!registry.get("SELECT id FROM cases WHERE id=?", caseId))
    registry.createCase({ caseId, workflow: `accounting-${kind}`, version: "1", data: { sourceIds } });
  if (intakeCaseId) registry.linkCases(intakeCaseId, caseId, "accounting_source");
  return caseId;
}

// Every tenant source with a durable archive publication: the same candidate
// set the former coordinator derived from intake node states (classification
// completed, tenant scope, archive completed; fiscal-period readiness never
// gated accounting candidacy). Uncapped by construction: a truncated query
// would silently drop accounting work.
export function tenantDocuments(registry) {
  const archived = registry.all(
    "SELECT * FROM domain_events WHERE kind='document.archived' AND bucket='finalized' ORDER BY rowid");
  const documents = new Map();
  for (const row of archived) {
    const content = JSON.parse(row.content);
    const classified = getEvent(registry, row.parent_id);
    const classification = classified?.content?.classification ?? (classified ? getEvent(registry, classified.parentId)?.result : null);
    if (!classification || classification.scope !== "tenant" || classification.reason) continue;
    // An archive publication attests to one exact extraction/classification.
    // Re-extraction replaces current case evidence, but historical archives
    // and conclusions remain immutable audit records, not current inputs.
    const extraction = registry.evidence(row.case_id).find((e) =>
      e.role === "document" && e.id === classification.sourceId);
    if (!extraction || extraction.source_hash !== classification.sourceHash ||
        content.documentId !== extraction.document_id || content.category !== classification.category) continue;
    documents.set(extraction.document_id, {
      id: extraction.document_id, intakeCaseId: row.case_id, text: extraction.text,
      sourceSha256: extraction.source_hash, textSha256: extraction.text_hash,
      sourcePath: extraction.provenance.sourcePath, archivePath: content.path ?? null,
      messageId: extraction.provenance.messageId, receivedAt: extraction.provenance.receivedAt,
      kind: classification.kind, classification, extraction: extraction.provenance.extractionContext,
    });
  }
  return [...documents.values()];
}

// Mutations have durable intent/result checkpoints. Recovery verifies known
// native outcomes before continuing; an unknown outcome never causes a blind
// retry. Readbacks run through ctx.read so the recovery evidence is durable too.
export function executionServices(ctx, rpc, withLock, node = "execute") {
  const { registry } = ctx;
  const workspace = ctx.services.workspace;
  const folder = join(workspace, "internal/accounting", hash(ctx.case.id), String(ctx.case.revision), node);
  mkdirSync(folder, { recursive: true, mode: 0o700 });
  const prior = new Map();
  for (const e of registry.history(ctx.case.id)) {
    if (e.type === "accounting_rpc_intent" && e.payload.node === node && !reads.has(e.payload.method))
      prior.set(e.payload.operation, { intent: e.payload });
    if(e.type==='accounting_rpc_rejected'&&prior.has(e.payload.operation)){
      prior.get(e.payload.operation).rejected=e.payload;
      prior.get(e.payload.operation).uncertain=false;
    }
    if (e.type === "accounting_rpc_result" && prior.has(e.payload.operation)) {
      prior.get(e.payload.operation).result = e.payload.result;
      prior.get(e.payload.operation).uncertain = false;
    }
    if (e.type === "accounting_rpc_uncertain" && prior.has(e.payload.operation))
      prior.get(e.payload.operation).uncertain = true;
  }
  // Discarded trial drafts must not be resurrected through a stale create
  // checkpoint. Only our confirmed unlink of that exact ID authorizes a fresh
  // create; an unexplained missing record remains an uncertain native outcome.
  const removedIds=new Set();
  const unlinkIntents=new Map();
  for(const event of registry.history(ctx.case.id)){
    if(event.type==='accounting_rpc_intent'&&event.payload.node===node&&event.payload.model==='account.move'&&event.payload.method==='unlink')unlinkIntents.set(event.payload.operation,event.payload.args?.[0]??[]);
    if(event.type==='accounting_rpc_result'&&event.payload.result===true&&unlinkIntents.has(event.payload.operation))for(const id of unlinkIntents.get(event.payload.operation))removedIds.add(id);
  }
  for(const [operation,completed] of prior)if(completed.intent.model==='account.move'&&completed.intent.method==='create'&&removedIds.has(completed.result))prior.delete(operation);
  const emit = (type, payload) => registry.atomic(() => registry.event(ctx.case.id, type, clean(payload)));
  const read = (model, method, args, kwargs = {}) =>
    ctx.read({ model, method, args, kwargs }, () => rpc(model, method, args, kwargs));
  let recovery;
  const recover = async () => {
    for (const op of prior.values()) {
      if(op.rejected||!op.uncertain&&"result" in op)continue;
      const { operation, model, method, args } = op.intent;
      let result;
      const reportInputFields = model === 'res.company'
        ? ['name','l10n_lu_ecdf_interface','l10n_lu_ecdf_file_prefix','l10n_lu_ecdf_matricule','company_registry','vat']
        : model === 'lu.annual.accounts'
          ? ['average_staff','average_staff_confirmed','small_entity_confirmed','xml_source_evidence_json'] : [];
      if(model==='account.tax'&&['eisledger_price_included','eisledger_price_excluded'].includes(method)&&args.length===1&&args[0]?.length===1){
        // Native operation is explicitly idempotent under a company row lock.
        result=await rpc(model,method,args);
      } else if(model==='res.partner'&&method==='create'&&args.length===1&&args[0]?.company_id===registry.identity.companyId&&
          typeof args[0].name==='string'&&args[0].name.trim()&&Object.keys(args[0]).every(key=>['name','company_id'].includes(key))){
        // Recover only the exact minimal counterparty identity this handler
        // creates. Missing, archived, foreign or duplicate matches remain
        // uncertain; never repeat an unconfirmed create.
        const found=await read(model,'search_read',[[['company_id','=',registry.identity.companyId],['name','=',args[0].name]]],
          {fields:['name','company_id','active'],limit:2,context:{active_test:false}});
        if(found.length===1&&Number.isSafeInteger(found[0].id)&&found[0].id>0&&found[0].active===true&&
            found[0].name===args[0].name&&rid(found[0].company_id)===registry.identity.companyId)result=found[0].id;
      } else if(model==='account.journal'&&method==='create'&&args.length===1&&args[0]?.company_id===registry.identity.companyId&&
          ['bank','cash','general'].includes(args[0].type)&&typeof args[0].name==='string'&&args[0].name.trim()&&typeof args[0].code==='string'&&args[0].code.trim()&&
          Object.keys(args[0]).every(key=>['company_id','name','code','type','bank_account_id','currency_id'].includes(key))){
        const values=args[0],fields=[...new Set([...Object.keys(values),'default_account_id'])];
        const found=await read(model,'search_read',[[['company_id','=',registry.identity.companyId],['code','=',values.code]]],{fields,limit:2});
        if(found.length===1&&Number.isSafeInteger(found[0].id)&&found[0].id>0&&Object.entries(values).every(([key,value])=>rid(found[0][key])===value)){
          let verified=values.type==='general';
          if(!verified&&rid(found[0].default_account_id)){
            const accounts=await read('account.account','read',[[rid(found[0].default_account_id)],['company_id','account_type','deprecated']]);
            verified=accounts.length===1&&accounts[0].id===rid(found[0].default_account_id)&&rid(accounts[0].company_id)===registry.identity.companyId&&accounts[0].account_type==='asset_cash'&&accounts[0].deprecated===false;
          }
          if(verified)result=found[0].id;
        }
      } else if(model==='account.move'&&method==='create'&&args[0]?.company_id===registry.identity.companyId&&args[0]?.ref?.startsWith('Eisledger opening ')){
        const matches=await read(model,'search_read',[[['company_id','=',registry.identity.companyId],['ref','=',args[0].ref]]],{fields:['id'],limit:2});
        if(matches.length===1&&await verifyOpeningMove(read,args[0],matches[0].id))result=matches[0].id;
      } else if(model==='account.move'&&method==='create'&&args[0]?.company_id===registry.identity.companyId&&args[0]?.ref?.startsWith('Eisledger comparative ')){
        const matches=await read(model,'search_read',[[['company_id','=',registry.identity.companyId],['ref','=',args[0].ref]]],{fields:['id'],limit:2});
        if(matches.length===1&&await verifyComparativeMove(read,args[0],matches[0].id))result=matches[0].id;
      } else if(model==='account.bank.statement'&&method==='create'&&args[0]?.eisledger_empty_source_hash&&args[0]?.eisledger_empty_journal_id){
        const values=args[0];
        const found=await read(model,'search_read',[[['company_id','=',registry.identity.companyId],['name','=',values.name],['eisledger_empty_source_hash','=',values.eisledger_empty_source_hash],['journal_id','=',values.eisledger_empty_journal_id]]],{fields:[...Object.keys(values),'company_id','line_ids'],limit:2});
        if(found.length===1&&rid(found[0].company_id)===registry.identity.companyId&&Array.isArray(found[0].line_ids)&&found[0].line_ids.length===0&&Object.entries(values).every(([key,value])=>(key==='eisledger_empty_journal_id'?rid(found[0][key]):found[0][key])===value))result=found[0].id;
      } else if(model==='eisledger.workforce.evidence'&&method==='create'&&args[0]?.company_id===registry.identity.companyId&&args[0]?.evidence_key){
        const found=await read(model,'search_read',[[['company_id','=',registry.identity.companyId],['evidence_key','=',args[0].evidence_key]]],{fields:Object.keys(args[0]),limit:2});
        if(found.length===1&&Object.entries(args[0]).every(([key,value])=>(key==='company_id'?rid(found[0][key]):found[0][key])===value))result=found[0].id;
      } else if (model==='account.move'&&method==='write'&&args[0]?.length===1&&
          await verifySourceAllocation({rpc:read,companyId:registry.identity.companyId,moveId:args[0][0],values:args[1]})) {
        result=true;
      } else if(model==='account.move.line'&&method==='write'&&args[0]?.length===1&&
          Object.keys(args[1]??{}).length===1&&Number.isSafeInteger(args[1].account_id)) {
        // A lost response after Odoo commits the account correction must not
        // cause a blind second write. Check the exact posted income line.
        const [line]=await read(model,'read',[args[0],['move_id','company_id','account_id']]);
        const [move]=line?await read('account.move','read',[[rid(line.move_id)],['company_id','state','move_type']]):[];
        const [account]=await read('account.account','read',[[args[1].account_id],['company_id','account_type','deprecated']]);
        if(line?.id===args[0][0]&&rid(line.company_id)===registry.identity.companyId&&
           rid(line.account_id)===args[1].account_id&&move?.state==='posted'&&
           move.move_type==='out_receipt'&&rid(move.company_id)===registry.identity.companyId&&
           account?.id===args[1].account_id&&rid(account.company_id)===registry.identity.companyId&&
           account.account_type==='income'&&!account.deprecated)result=true;
      } else if (method === 'write' && args[0]?.length === 1 && args[1] && Object.keys(args[1]).length &&
          Object.keys(args[1]).every(key => reportInputFields.includes(key))) {
        const fields = [...Object.keys(args[1]), ...(model === 'res.company' ? [] : ['company_id'])];
        const [native] = await read(model, 'read', [args[0], fields]);
        const owned = model === 'res.company' ? args[0][0] === registry.identity.companyId : rid(native?.company_id) === registry.identity.companyId;
        if (native && owned && Object.entries(args[1]).every(([key,value]) => native[key] === value)) result = true;
      } else if (model === "account.move" && method === "action_post" && args[0]?.length) {
        const moves = await read(model, "read", [args[0], ["state", "company_id"]]);
        if (args[0].every(id => moves.some(m => m.id === id && m.state === "posted" && rid(m.company_id) === registry.identity.companyId)))
          result = true;
      } else if (model === "account.bank.statement.line" && method === "eisledger_reconcile_selected" && args[0]?.length === 1) {
        const [line] = await read(model, "read", [args[0], ["is_reconciled", "company_id", "move_id"]]);
        if (line?.is_reconciled && rid(line.company_id) === registry.identity.companyId && rid(line.move_id)) {
          // A reconciled bank line alone is insufficient: native links must
          // prove that it was reconciled to the originally selected item.
          const selected=Array.isArray(args[1])?args[1]:[args[1]];
          let allLinked=selected.length>0;
          for(const itemId of selected){
            const links = await read("account.partial.reconcile", "search_read", [[
              ["company_id", "=", registry.identity.companyId], "|", "&",
              ["debit_move_id", "=", itemId], ["credit_move_id.move_id", "=", rid(line.move_id)], "&",
              ["credit_move_id", "=", itemId], ["debit_move_id.move_id", "=", rid(line.move_id)],
            ]], { fields: ["debit_move_id", "credit_move_id"], limit: 1 });
            if(!links.length)allLinked=false;
          }
          if(allLinked)result={status:"recovered_native",is_reconciled:true,item_ids:selected};
        }
      }
      if (result === undefined && method === "create" && model === "account.bank.statement.line" && args[0]?.eisledger_import_key) {
        const values=args[0];
        const candidates=await read(model,"search_read",[[["company_id","=",registry.identity.companyId],["journal_id","=",values.journal_id],["eisledger_import_key","=",values.eisledger_import_key]]],{fields:["company_id",...Object.keys(values)],limit:2});
        if(candidates.length===1 && Object.entries(values).every(([key,value])=>rid(candidates[0][key])===value))result=candidates[0].id;
      }
      if (result === undefined)
        ctx.review("prior_accounting_mutations_require_reconciliation", { owner: "internal_review", operations: [operation] });
      emit("accounting_rpc_result", { operation, model, method, result, recovered: true });
      op.result = result;
      op.uncertain = false;
    }
  };
  const auditedRpc = async (model, method, args = [], kwargs = {}) => {
    await (recovery ??= recover());
    if (reads.has(method)) return read(model, method, args, kwargs);
    const operation = hash({ model, method, args, kwargs });
    const completed = prior.get(operation);
    // Stable creation/posting operations resume from their local checkpoint.
    // Rule application deliberately runs again as new counterparties arrive.
    if (["create", "action_post", "eisledger_price_included", "eisledger_price_excluded"].includes(method) && completed && !completed.uncertain && "result" in completed) {
      prior.delete(operation);
      return clean(completed.result);
    }
    emit("accounting_rpc_intent", { node, operation, model, method, args, kwargs });
    try {
      const result = await rpc(model, method, args, kwargs);
      emit("accounting_rpc_result", { operation, model, method, result });
      return result;
    } catch (error) {
      if(error.code==='ODOO_VALIDATION_REJECTED')emit('accounting_rpc_rejected',{operation,model,method,reason:error.odooReason,exception:error.odooException});
      else emit("accounting_rpc_uncertain", { operation, model, method });
      throw error;
    }
  };
  let sequence = 0;
  return {
    confirmedRejection:(model,method,args=[],kwargs={})=>prior.get(hash({model,method,args,kwargs}))?.rejected??null,
    confirmedResult: (model,method,args=[],kwargs={})=>{
      const op=prior.get(hash({model,method,args,kwargs}));
      return op&&!op.uncertain&&Object.hasOwn(op,'result')?{known:true,value:clean(op.result)}:{known:false};
    },
    rpc: auditedRpc, jev: { ask: (packet, options) => ctx.ask(clean(packet), options) }, companyId: registry.identity.companyId,
    extractBankPdf: document => extractBankPdf({document,workspace}),
    bankHints:currentBankHints(ctx),
    audit: { append: (event) => emit("accounting_audit", event) }, withLock,
    save: (name, value) => {
      const base = join(folder, `${sequence++}-${name}`);
      const content = JSON.stringify(clean(value), null, 2);
      // Replay-safe artifacts: identical content is kept; an evolved audit
      // artifact is appended as a new variant, never overwritten.
      let file = base, variant = 1;
      while (existsSync(file)) {
        if (readFileSync(file, "utf8") === content) return;
        variant++;
        file = base.replace(/(\.json)?$/, `-${variant}$1`);
      }
      writeFileSync(file, content, { mode: 0o600, flag: "wx" });
    },
    decisionDirectory: join(workspace, "internal/accounting/pos-decisions"),
  };
}

async function attachSource({ rpc, document, model, id, workspace }) {
  const bytes = readFileSync(join(workspace, document.sourcePath));
  const { createHash } = await import("node:crypto");
  if (createHash("sha256").update(bytes).digest("hex") !== document.sourceSha256) throw Error("Attachment source hash mismatch");
  const name = `evidence-${document.sourceSha256}`;
  const existing = await rpc("ir.attachment", "search_read", [[["res_model", "=", model], ["res_id", "=", id], ["name", "=", name]]], { fields: ["res_model", "res_id", "datas"], context: { bin_size: false }, limit: 2 });
  if (existing.length > 1) throw Error("Duplicate source attachment requires review");
  const attachmentId = existing[0]?.id ?? await rpc("ir.attachment", "create", [{ name, res_model: model, res_id: id, type: "binary", datas: bytes.toString("base64") }], { context: { image_no_postprocess: true } });
  const row = (await rpc("ir.attachment", "read", [[attachmentId], ["res_model", "res_id", "datas"]], { context: { bin_size: false } }))[0];
  if (row?.res_model !== model || row.res_id !== id || !Buffer.from(row.datas ?? "", "base64").equals(bytes)) throw Error("Source attachment readback mismatch");
  return { id: attachmentId, sourceHash: document.sourceSha256 };
}

export function resultRecords(kind, result) {
  if (kind === "payroll") return (result.continuation?.finalInspection?.cases ?? result.continuation?.inspection?.cases ?? []).flatMap((c) => (c.payslip ? [{ model: "hr.payslip", id: c.payslip.id, state: c.payslip.state }, { model: "eisledger.lu.payroll.case", id: c.id, state: c.preparation_state }] : []));
  if (kind === "bank_statement") return (result.rows ?? []).filter((r) => r.id).map((r) => ({ model: "account.bank.statement.line", id: r.id, state: r.status }));
  if (result.movements || result.creditNote) return [...(result.movements ?? []).map((m) => ({ model: "account.bank.statement.line", id: m.id, state: m.row?.is_reconciled ? "reconciled" : "posted" })), ...(result.creditNote ? [{ model: "account.move", id: result.creditNote.id, state: result.creditNote.state }] : [])];
  if (result.id) return [{ model: "account.move", id: result.id, state: result.posted?.state ?? result.readback?.state ?? result.status }];
  return [];
}

export function sourceDocument(ctx) {
  const primary = tenantDocuments(ctx.registry).find((d) => d.id === ctx.event.content.documentId);
  // A concurrent re-extraction may replace the case's current evidence before
  // its archive event is published. The immutable accounting event already
  // subscribes to document.archived, so wait for that publication.
  if (!primary) ctx.park("accounting_source_unavailable", { owner: "internal_review" });
  return ctx.event.content.sourcePart?{...primary,text:ctx.event.content.sourcePart.text,textSha256:hash(ctx.event.content.sourcePart.text)}:primary;
}

export function requireRpc(ctx) {
  if (!ctx.services.rpc) ctx.block("tenant_odoo_connection_unavailable", { owner: "internal_workflow" });
  return ctx.services.rpc;
}

export async function attachSources(ctx, records, inputs) {
  const rpc = requireRpc(ctx);
  const attachments = [];
  for (const record of records.filter((r) => r.model === "account.move"))
    for (const d of inputs) attachments.push(await attachSource({ rpc, document: d, model: record.model, id: record.id, workspace: ctx.services.workspace }));
  return attachments;
}

// Audited services scoped to one stage node; the mutation guard holds only
// that stage's own uncertain intents.
export function stageServices(ctx, node) {
  return executionServices(ctx, requireRpc(ctx), ctx.services.withLock, node);
}

export const readCompany = async (services, fields) =>
  (await services.rpc("res.company", "read", [[services.companyId], fields]))[0];


import {selectInvoiceContext} from './accounting/workflows/invoice_context.mjs';
import {selectPosContext} from './accounting/workflows/pos_context.mjs';
export async function selectStageContext(ctx, services, primary) {
  const prefix = ctx.event.kind.split(".")[0];
  // The structured-invoice path decides from its own parsed source, native
  // company and mail context. Its account/tax selector does not consume this
  // cross-document relevance result. Leave exceptional companion-source work
  // to the operator's targeted reader rather than scanning the whole tenant.
  if(['invoice','credit_note'].includes(prefix)&&ctx.services.interpretInvoiceStructure&&
     ctx.event.content.facts&&ctx.event.content.lines?.length)return [];
  const structures=new Map();
  if(!prefix.startsWith('pos_'))for(const row of ctx.registry.all("SELECT content FROM domain_events WHERE kind='invoice.structure_assessed' AND bucket='finalized' ORDER BY rowid")){
    const content=JSON.parse(row.content);
    if(content.documents?.length)structures.set(content.documentId,content);
  }
  const candidates = tenantDocuments(ctx.registry)
    .filter((d) => d.id !== primary.id)
    .map(({extraction, ...d}) => ({ ...d, primary: false, origin: "tenant source",
      ...(structures.get(d.id)?.sourceHash===d.sourceSha256?{structuredInvoices:structures.get(d.id).documents}:{}) }));
  if (!candidates.length) return [];
  const company = await readCompany(services, ["name", "vat", "currency_id"]);
  const select = prefix.startsWith("pos_") ? selectPosContext : selectInvoiceContext;
  const {extraction, ...evidence} = primary;
  const content=ctx.event.content;
  const structuredInvoices=content.facts&&content.lines?.length?[{
    pages:content.sourcePart?.pages??[],facts:content.facts,lines:content.lines,
    taxContext:content.taxContext??null,context:content.invoiceContext??[],direction:content.direction,
    relationshipEvidence:content.sourcePart?.relationshipEvidence??null,
  }]:null;
  return select({ document: {...evidence,...(!prefix.startsWith('pos_')&&structuredInvoices?{structuredInvoices}:{})}, company, candidates, jev: services.jev });
}
