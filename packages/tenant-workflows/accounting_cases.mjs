import {mkdirSync,writeFileSync,readFileSync} from 'node:fs';
import {join} from 'node:path';
import {defineWorkflow,runWorkflow} from '../workflow-runtime/index.mjs';
import {json,hash} from '../workflow-runtime/registry.mjs';
import {invoiceFlow} from './accounting/workflows/invoice.mjs';
import {posFlow} from './accounting/workflows/pos.mjs';
import {bankRowsFlow} from './accounting/workflows/bank_rows.mjs';
import {settlementFlow} from './accounting/workflows/settlement.mjs';
import {cashSettlementFlow} from './accounting/workflows/cash_settlement.mjs';
import {selectCashSources} from './accounting/workflows/cash_sources.mjs';
import {referenceAnchor} from './accounting/workflows/source_table.mjs';
import {selectInvoiceContext} from './accounting/workflows/invoice_context.mjs';
import {selectPosContext} from './accounting/workflows/pos_context.mjs';
import {resumePosTender,supportedTender,posContextCandidates} from './accounting/workflows/pos_resume.mjs';
import {transactionPool,mutexes,semaphore} from './accounting/workflows/concurrency.mjs';
import {runPayroll} from './payroll_execution.mjs';
import {exportPayrollArtifacts} from './generated_artifacts.mjs';

const reads=new Set(['read','search','search_read','fields_get','search_count','read_group','inspect','get_param','describe_application']);
const clean=x=>JSON.parse(JSON.stringify(x));
const successful=new Set(['posted_verified','draft_verified','existing_verified','existing_source_verified','prepared','complete','completed']);
const rid=v=>Array.isArray(v)?v[0]:v;

// The original executors verify their native writes. Each mutation intent/result
// is additionally durable here. An interrupted/partial execute node with writes
// is held for reconciliation, never blindly replayed. Completed nodes are reused.
function executionServices(ctx,registry,rpc,workspace,withLock,node='execute'){
 const folder=join(workspace,'internal/accounting',hash(ctx.case.id),String(ctx.case.revision),node);
 mkdirSync(folder,{recursive:true,mode:0o700});
 const prior=registry.history(ctx.case.id).some(e=>e.type==='accounting_rpc_intent'&&e.payload.node===node&&!reads.has(e.payload.method));
 if(prior)ctx.review('prior_accounting_mutations_require_reconciliation',{owner:'internal_review'});
 const emit=(type,payload)=>registry.atomic(()=>registry.event(ctx.case.id,type,clean(payload)));
 const auditedRpc=async(model,method,args=[],kwargs={})=>{
   if(reads.has(method))return ctx.read({model,method,args,kwargs},()=>rpc(model,method,args,kwargs));
   const operation=hash({model,method,args,kwargs});
   emit('accounting_rpc_intent',{node,operation,model,method,args,kwargs});
   try{const result=await rpc(model,method,args,kwargs);emit('accounting_rpc_result',{operation,model,method,result});return result;}
   catch(error){emit('accounting_rpc_uncertain',{operation,model,method});throw error;}
 };
 let sequence=0;
 return {rpc:auditedRpc,jev:{ask:(packet,options)=>ctx.ask(clean(packet),options)},companyId:registry.identity.companyId,
   audit:{append:event=>emit('accounting_audit',event)},withLock,
   save:(name,value)=>writeFileSync(join(folder,`${sequence++}-${name}`),JSON.stringify(clean(value),null,2),{mode:0o600,flag:'wx'}),
   decisionDirectory:join(workspace,'internal/accounting/pos-decisions')};
}

async function attachSource({rpc,document,model,id,workspace}){
 const bytes=readFileSync(join(workspace,document.sourcePath));
 const {createHash}=await import('node:crypto');
 if(createHash('sha256').update(bytes).digest('hex')!==document.sourceSha256)throw Error('Attachment source hash mismatch');
 const name=`evidence-${document.sourceSha256}`;
 const existing=await rpc('ir.attachment','search_read',[[['res_model','=',model],['res_id','=',id],['name','=',name]]],{fields:['res_model','res_id','datas'],context:{bin_size:false},limit:2});
 if(existing.length>1)throw Error('Duplicate source attachment requires review');
 const attachmentId=existing[0]?.id??await rpc('ir.attachment','create',[{name,res_model:model,res_id:id,type:'binary',datas:bytes.toString('base64')}]);
 const row=(await rpc('ir.attachment','read',[[attachmentId],['res_model','res_id','datas']],{context:{bin_size:false}}))[0];
 if(row?.res_model!==model||row.res_id!==id||!Buffer.from(row.datas??'','base64').equals(bytes))throw Error('Source attachment readback mismatch');
 return {id:attachmentId,sourceHash:document.sourceSha256};
}

function resultRecords(kind,result){
 if(kind==='payroll')return (result.continuation?.finalInspection?.cases??result.continuation?.inspection?.cases??[]).flatMap(c=>c.payslip?[{model:'hr.payslip',id:c.payslip.id,state:c.payslip.state},{model:'eisledger.lu.payroll.case',id:c.id,state:c.preparation_state}]:[]);
 if(kind==='bank_statement')return (result.rows??[]).filter(r=>r.id).map(r=>({model:'account.bank.statement.line',id:r.id,state:r.status}));
 if(result.movements||result.creditNote)return [...(result.movements??[]).map(m=>({model:'account.bank.statement.line',id:m.id,state:m.row?.is_reconciled?'reconciled':'posted'})),...(result.creditNote?[{model:'account.move',id:result.creditNote.id,state:result.creditNote.state}]:[])];
 if(result.id)return [{model:'account.move',id:result.id,state:result.posted?.state??result.readback?.state??result.status}];
 return [];
}

export async function runAccountingCases({registry,job,workspace,ask,rpc,currentCaseIds,concurrency=32}){
 if(!rpc)return {available:false};
 const withLock=mutexes();
 const rowAdmission=semaphore(concurrency);
 const documents=registry.all("SELECT id FROM cases WHERE workflow='document-intake'").flatMap(({id})=>{
  const classification=registry.nodes(id).find(n=>n.id==='classify'&&n.status==='completed')?.output;
  const extraction=registry.evidence(id).find(e=>e.role==='document');
  if(!classification||!extraction||classification.scope!=='tenant'||classification.reason||!registry.nodes(id).some(n=>n.id==='archive'&&n.status==='completed'))return [];
  return [{id:extraction.document_id,intakeCaseId:id,text:extraction.text,sourceSha256:extraction.source_hash,textSha256:extraction.text_hash,
    sourcePath:extraction.provenance.sourcePath,archivePath:registry.nodes(id).find(n=>n.id==='archive'&&n.status==='completed')?.output?.path,
    messageId:extraction.provenance.messageId,receivedAt:extraction.provenance.receivedAt,kind:classification.kind,classification}];
 });
 const context=documents.map(d=>({...d,primary:true,origin:'tenant source'}));
 const candidates=documents.filter(d=>['invoice','credit_note','pos_receipt','pos_exception','bank_statement'].includes(d.kind));
 const payrollDocs=documents.filter(d=>['payroll_inputs','tax_card','employer','acd_employer','aaa_notice'].includes(d.kind));
 // Source occurrences link to economic cases. Invoice executor separately checks
 // business identity across different messages; a source hash is not that identity.
 async function execute(document,kind= document.kind,inputs=[document]){
  const caseId=`accounting:${kind}:${hash(kind==='payroll'?[document.sourceSha256]:inputs.map(d=>d.sourceSha256))}`;
  if(!registry.get('SELECT id FROM cases WHERE id=?',caseId))registry.createCase({caseId,workflow:`accounting-${kind}`,version:'1',data:{sourceIds:inputs.map(d=>d.id)}});
  if(!currentCaseIds.includes(caseId))currentCaseIds.push(caseId);
  for(const d of inputs)registry.linkCases(d.intakeCaseId,caseId,'accounting_source');
  const workflow=defineWorkflow({name:`accounting-${kind}`,version:'1',nodes:[
   {id:'execute',branch:`accounting.${kind}`,run:async ctx=>{
    for(const d of inputs)ctx.consume(d.intakeCaseId,'classify');
    const services=executionServices(ctx,registry,rpc,workspace,withLock);
    const args={...services,documents:inputs,contextDocuments:context.filter(d=>!inputs.some(i=>i.id===d.id)),request:{currentMessage:job.message.body,receivedHistory:job.previous_correspondence??[]},
      initialClassification:document?.classification};
    if(['invoice','credit_note','pos_receipt','pos_exception'].includes(kind)&&args.contextDocuments.length){
     const company=(await services.rpc('res.company','read',[[registry.identity.companyId],['name','vat','currency_id']]))[0];
     args.contextDocuments=await (kind.startsWith('pos_')?selectPosContext:selectInvoiceContext)({document,company,candidates:args.contextDocuments,jev:services.jev});
     for(const selected of args.contextDocuments){const source=documents.find(d=>d.id===selected.id);ctx.consume(source.intakeCaseId,'classify');}
    }
    let result;
    if(kind==='payroll')result=await runPayroll({...args,tenant:registry.identity.tenantId,workspace});
    else if(kind==='bank_statement')result=await bankRowsFlow({...args,document,rowConcurrency:concurrency,runBankRow:(_index,run)=>rowAdmission(run),registry,manageRowCases:false});
    else result=await (['pos_receipt','pos_exception'].includes(kind)?posFlow:invoiceFlow)(args);
    const records=resultRecords(kind,result);
    const needsReview=kind==='bank_statement'?result.statement?.status!=='native_statement_balances_match'||!(result.rows?.length)||result.rows.some(r=>!['reconciled_native','existing_source_verified'].includes(r.status)):
      kind==='payroll'?result.status!=='prepared':!successful.has(result.status);
    // Preserve supported records and blockers together; partial work is not lost.
    const output=clean({result,records,needsReview,reason:result.reason??result.unresolved?.join('; ')??(needsReview?result.status:null),summary:{kind,status:result.status,records,needsReview}});
    return output;
   }},
   {id:'settlement',branch:'accounting.settlement',requires:['execute'],run:async ctx=>{
    const output=ctx.inputs.execute,result=output.result;
    if(kind!=='pos_receipt'||result.completePos!==false)return {required:false};
    if(!result.id)ctx.review('pos_sale_unresolved',{owner:'internal_review'});
    // Settlement is its own dependency path: a new document never reruns the sale.
    const services=executionServices(ctx,registry,rpc,workspace,withLock,'settlement');
    const company=(await services.rpc('res.company','read',[[registry.identity.companyId],['name','currency_id','partner_id','transfer_account_id']]))[0];
    if(!supportedTender(result)){
     const resumed=await resumePosTender({receipt:{source:document,result},candidates:posContextCandidates(documents,document),company,jev:services.jev,save:services.save});
     if(!resumed.resolved)ctx.review(resumed.reason??'tender_evidence_unresolved',{owner:'internal_review'});
    }
    let selected;
    if(result.pos?.tender?.choice==='cash')selected=await selectCashSources({receipt:{result},known:documents,company,jev:services.jev});
    else {
     const reference=result.facts?.reference?.value??result.readback?.ref;
     const advice=documents.filter(d=>d.kind==='card_settlement'&&reference&&referenceAnchor(d.text,reference));
     const banks=documents.filter(d=>d.kind==='bank_statement'&&advice.some(a=>a.text.split(/\s+/).some(ref=>ref.length>5&&referenceAnchor(d.text,ref))));
     selected=advice.length===1&&banks.length===1?{documents:[...advice,...banks]}:{reason:'settlement_source_dependencies_unresolved'};
    }
    if(!selected.documents)ctx.block(selected.reason,{owner:'internal_review'});
    for(const d of selected.documents)ctx.consume(d.intakeCaseId,'classify');
    const settled=await (result.pos?.tender?.choice==='cash'?cashSettlementFlow:settlementFlow)({...services,documents:selected.documents,saleId:result.id});
    if(!settled.complete)ctx.review(settled.reason??'pos_settlement_unresolved',{owner:'internal_review'});
    return {required:true,result:settled,summary:{kind:'pos_settlement',status:settled.status,complete:settled.complete,saleId:result.id}};
   }},
   {id:'source-attachments',branch:'accounting.source_attachments',requires:['execute'],run:async ctx=>{
    const records=ctx.inputs.execute.records.filter(r=>r.model==='account.move');const attachments=[];
    for(const record of records)for(const d of inputs)attachments.push(await attachSource({rpc,document:d,model:record.model,id:record.id,workspace}));
    return {attachments};
   }},
   {id:'deliverables',branch:'accounting.deliverables',requires:['execute','source-attachments'],run:async ctx=>{
    const output=ctx.inputs.execute;
    const artifacts=kind==='payroll'?await exportPayrollArtifacts({rpc,result:output.result,workspace}):[];
    if(output.needsReview)ctx.review(output.reason??'accounting_unresolved',{owner:'internal_review',records:output.records});
    return {artifacts,summary:{kind,records:output.records,artifacts}};
   }}
  ]});
  const before=registry.nodes(caseId);
  if(before.length&&before.every(n=>['completed','skipped'].includes(n.status)))return {caseId,reused:true};
  const next=workflow.nodes.find(n=>!before.some(b=>b.id===n.id&&['completed','skipped'].includes(b.status)));
  return runWorkflow(registry,workflow,{caseId,actor:`job:${job.id}`,expectedRevision:registry.case(caseId).revision,services:{ask},...(before.length?{from:next.id}:{})});
 }
 // Bank statements depend on recorded invoices/sales. Independent documents
 // within each phase retain the shared per-tenant concurrency budget.
 await transactionPool(candidates.filter(d=>!['bank_statement','pos_exception'].includes(d.kind)),concurrency,d=>execute(d));
 await transactionPool(candidates.filter(d=>d.kind==='pos_exception'),concurrency,d=>execute(d));
 for(const primary of payrollDocs.filter(d=>d.kind==='payroll_inputs'))await execute(primary,'payroll',[primary,...payrollDocs.filter(d=>d.kind!=='payroll_inputs')]);
 await transactionPool(candidates.filter(d=>d.kind==='bank_statement'),concurrency,d=>execute(d));
 return {available:true};
}
