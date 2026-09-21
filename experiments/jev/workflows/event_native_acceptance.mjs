// Native Odoo acceptance: scripted semantic choices, real production event
// handlers and real Odoo operations/calculations. No mail or external authority.
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdirSync,appendFileSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {Registry,listEvents,replayEvent} from '../../../packages/workflow-runtime/index.mjs';
import {runTenantJob} from '../../../packages/tenant-workflows/engine.mjs';
import {tenantRpc} from '../../../packages/tenant-workflows/accounting_rpc.mjs';
import {digest} from '../../../packages/tenant-workflows/document_intake.mjs';
const manifest=JSON.parse(readFileSync(process.argv[2])),out=resolve(process.argv[3]);
assert.equal(manifest.createdBy,'eisledger-event-test-controller-v1');assert.equal(manifest.phase,'ready');
const environment=JSON.parse(readFileSync(manifest.environment));assert.equal(environment.tenants[manifest.tenant].state,'acquired');
assert.equal(environment.tenants[manifest.tenant].run,manifest.run);
mkdirSync(out,{recursive:true});
process.env.EISLEDGER_ODOO_SECRET=manifest.secret;process.env.EISLEDGER_TENANT_ID=manifest.tenant;process.env.EISLEDGER_ODOO_DATABASE=manifest.database;
const calls=[];const audit={append:event=>{calls.push(event);appendFileSync(join(out,'rpc.jsonl'),JSON.stringify(event)+'\n',{mode:0o600});}};
const identity={tenantId:manifest.tenant,companyId:1};const native=tenantRpc({identity,audit});identity.ledgerId=await native('ir.config_parameter','get_param',['database.uuid']);
const company=(await native('res.company','read',[[1],['name','currency_id','country_id']]))[0];
assert.equal(company.name,'Example SARL');
// Explicit fixture configuration; no business entries and no derived amounts.
async function ensure(model,domain,values){const rows=await native(model,'search_read',[domain],{fields:['id'],limit:2});assert.ok(rows.length<2);return rows[0]?.id??await native(model,'create',[values]);}
const accountId=await ensure('account.account',[['company_id','=',1],['code','=','709999']],{company_id:1,code:'709999',name:'Fixture service revenue',account_type:'income'});
const resaleId=await ensure('account.account',[['company_id','=',1],['code','=','709998']],{company_id:1,code:'709998',name:'Fixture resale revenue',account_type:'income'});
const taxId=await ensure('account.tax',[['company_id','=',1],['name','=','Fixture domestic service 17%']],{company_id:1,name:'Fixture domestic service 17%',amount:17,amount_type:'percent',type_tax_use:'sale'});
const account=(await native('account.account','read',[[accountId],['group_id']]))[0];assert.ok(account.group_id,'Native chart hierarchy required');
const lineage=[];let group=account.group_id[0];while(group){lineage.push(group);group=(await native('account.group','read',[[group],['parent_id']]))[0].parent_id?.[0];}
let registry;const workspace=manifest.workspace;const summaries=[];let active=0,peak=0,injectPostLoss=false;
const rpc=async(...args)=>{const result=await native(...args);if(injectPostLoss&&args[0]==='account.move'&&args[1]==='action_post'){injectPostLoss=false;throw Error('Injected loss after native posting committed');}return result;};
const ask=async(packet,{node})=>{
 active++;peak=Math.max(peak,active);await new Promise(resolve=>setImmediate(resolve));
 try{
  if(node==='mail.routing.v1')return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{probability:packet.state.message.attachments.length?(k==='accountingWork'?1:0):(k==='accountingQuestion'?1:0)}]))};
  const text=packet.state.source?.text??'';const bank=text.startsWith('ccy,'),pos=text.startsWith('Receipt ');
  const fixed={kind:bank?'bank_statement':pos?'pos_receipt':'invoice',companyRole:bank?'account_holder':'seller',category:bank?'bank_statements':'sales_invoices',scope:'tenant',completeness:'single',documentDate:'NONE',accountingPeriod:'NONE',periodBasis:'NONE',coverage:'covered',partner:'NEW',account:`id_${accountId}`,tax:`id_${taxId}`,branch:'sale',evidence:packet.state.primaryDocumentId,form:'sale',tender:'card',economicOrigin:'resale',tenderEvidence:packet.state.document?.id};
  const reference=packet.state.documents?.[0]?.text.includes('INV-841')?'INV-841':'INV-840';
  const isPos=packet.state.documents?.[0]?.text.startsWith('Receipt ');
  if(isPos)fixed.account=`id_${resaleId}`;
  const literal={partner:'Acme SARL',reference,date:'2025-01-02',due:'2025-01-31',currency:'EUR',description:'Consulting',quantity:'1',unit_price:'100.00',net:'100.00',tax:'17.00',total:'117.00'};
  if(isPos)Object.assign(literal,{reference:'POS-101',due:'2025-01-02',description:'Goods',unit_price:'10.00',net:'10.00',tax:'1.70',total:'11.70'});
  const answers={};
  for(const [key,q] of Object.entries(packet.questions)){
   let choice=fixed[key];
   if(node==='invoice_source_inputs')choice=Object.entries(q.criteria).find(([,value])=>value===literal[key])?.[0];
   else if(node==='counterparty_match')choice=Object.entries(q.criteria).find(([,value])=>value==='Acme SARL')?.[0]??'NEW';
   else if(node.startsWith('line_account_hierarchy:'))choice=lineage.map(id=>'id_'+id).find(id=>id in q.criteria)??'CURRENT';
   else if(node.startsWith('tax_applicability:'))choice=key===`tax_${taxId}`?'yes':'no';
   else if(node==='invoice_posting_scope')choice='post';
   else if(node==='retrieve_invoice_context')choice='exclude';
   else if(node==='pos_context_roles')choice='NONE';
   else if(node==='bank_source_columns')choice={date:'col_2',reference:'col_1',amount:'col_3',currency:'col_0',shape:'supported'}[key];
   else if(node==='bank_account_source_identity')choice=key==='owner'?'yes':packet.state.context.candidates.find(s=>s.text==='SAV-X')?.id;
   else if(node==='bank_statement_source_balances')choice='NONE';
   assert.ok(choice in q.criteria,`No scripted choice for ${node}/${key}: ${choice}`);
   answers[key]={type:'choice',choice,confidence:1,probabilities:{[choice]:1}};
  }
  appendFileSync(join(out,'decisions.jsonl'),JSON.stringify({node,answers})+'\n');return {answers};
 }finally{active--;}
};
const eventRows=()=>registry.all('SELECT id,kind,bucket,reason,detail,tags FROM domain_events');
async function run(label,text){
 const hasSource=text!==null;text??='';
 const jobDir=join(out,label);mkdirSync(join(jobDir,'document-extraction'),{recursive:true});
 const sourcePath=`inbox/${label}/source.txt`;mkdirSync(join(workspace,'inbox',label),{recursive:true});writeFileSync(join(workspace,sourcePath),text);
 const textPath=join(jobDir,'document-extraction/text.txt');writeFileSync(textPath,text);
 const job={id:label,tenant:{id:manifest.tenant},message:{external_message_id:`<${label}@native-test.invalid>`,subject:'Synthetic accounting acceptance',body:'Please record and post the supplied accounting evidence. No payment or filing.',attachments:hasSource?[{filename:'source.txt',stored_path:sourcePath,sha256:digest(text),size:Buffer.byteLength(text),content_type:'text/plain'}]:[]}};
 const jobPath=join(jobDir,'job.json');writeFileSync(jobPath,JSON.stringify(job));
 writeFileSync(join(jobDir,'document-extraction.json'),JSON.stringify({version:2,attachments:hasSource?[{source_path:sourcePath,sha256:digest(text),status:'processed',warnings:[],page_count:0,page_images:[],ocr_text_paths:[],embedded_text_path:textPath,detected_content_type:'text/plain',visual_review_status:'not_applicable'}]:[]}));
 registry=new Registry({path:join(workspace,'internal/workflows/registry.sqlite'),...identity});
 try{
  const result=await runTenantJob({registry,workspace,jobPath,company:{name:'Example SARL'},ask,rpc,draftReply:async({snapshot})=>{
   assert.equal(active,0);assert.equal(registry.get("SELECT count(*) n FROM domain_events WHERE bucket='ready' AND kind NOT LIKE 'correspondence.%'").n,0);
   assert.ok(registry.get("SELECT id FROM domain_events WHERE kind='vault.settled' AND json_extract(tags,'$.run_id')=?",label));
   return {outcome:'drafted',subject:'Acceptance draft',body:'Not delivered. Native findings persisted.',addressed_requests:snapshot.clientRequests.map(r=>`${r.caseId}/${r.nodeId}`)};
  }});
  const report={...result,events:eventRows(),nativeMoves:await native('account.move','search_read',[[['ref','in',['INV-840','INV-841','POS-101']]]],{fields:['ref','state','amount_total','amount_residual','payment_state']}),nativeBankLines:await native('account.bank.statement.line','search_read',[[]],{fields:['payment_ref','amount','is_reconciled','eisledger_import_key']})};
  writeFileSync(join(jobDir,'result.json'),JSON.stringify(report,null,2));summaries.push({label,complete:result.execution.complete,reply:Boolean(result.replyPath),moves:report.nativeMoves,bank:report.nativeBankLines,failed:report.events.filter(e=>e.bucket==='failed').map(({kind,reason,detail})=>({kind,reason,detail}))});
  return report;
 }finally{registry.close();}
}
const invoice=ref=>`Invoice ${ref}\nSeller: Example SARL\nCustomer: Acme SARL\nDate: 2025-01-02\nDue: 2025-01-31\nCurrency: EUR\nDescription: Consulting\nQuantity: 1\nUnit price: 100.00\nNet: 100.00\nTax: 17.00\nTotal: 117.00\n`;
let failure;
try{
 const first=await run('invoice-email',invoice('INV-840'));
 assert.equal(first.nativeMoves.length,1,JSON.stringify(first.snapshot.internalBlockers));assert.equal(first.nativeMoves[0].state,'posted');assert.equal(first.nativeMoves[0].amount_total,117);
 assert.ok(first.events.some(e=>e.kind==='invoice.reconciliation'&&e.bucket==='replayable'));
 const paid=await run('payment-email','ccy,reference,booked,value,account,holder\nEUR,Settlement INV-840,2025-01-31,117.00,SAV-X,Example SARL\n');
 assert.equal(paid.nativeMoves[0].payment_state,'paid',JSON.stringify(paid.snapshot.internalBlockers));assert.equal(paid.nativeBankLines.length,1);assert.equal(paid.nativeBankLines[0].is_reconciled,true);
 const mutationsBefore=calls.filter(e=>e.event==='rpc_intent'&&!['search_read','read','fields_get','get_param'].includes(e.request.method)).length;
 await run('payment-email','ccy,reference,booked,value,account,holder\nEUR,Settlement INV-840,2025-01-31,117.00,SAV-X,Example SARL\n');
 assert.equal(calls.filter(e=>e.event==='rpc_intent'&&!['search_read','read','fields_get','get_param'].includes(e.request.method)).length,mutationsBefore);
 injectPostLoss=true;const interrupted=await run('posting-loss',invoice('INV-841'));
 const failed=interrupted.events.find(e=>e.kind==='invoice.recorded'&&e.bucket==='failed');assert.ok(failed,'Posting response loss must remain visible');
 assert.equal(interrupted.nativeMoves.find(m=>m.ref==='INV-841').state,'posted');
 registry=new Registry({path:join(workspace,'internal/workflows/registry.sqlite'),...identity});replayEvent(registry,failed.id,{actor:'test-recovery',reason:'Native posted state verified after injected response loss'});registry.close();
 const recovered=await run('posting-recovery',null);
 assert.equal(recovered.events.find(e=>e.id===failed.id).bucket,'finalized',JSON.stringify(recovered.snapshot.internalBlockers));
 assert.equal(recovered.nativeMoves.filter(m=>m.ref==='INV-841').length,1);
 assert.ok(!recovered.events.some(e=>e.bucket==='failed'),'Recovery must leave no failed accounting events');
 const pos=await run('pos-email','Receipt POS-101\nSeller: Example SARL\nCustomer: Acme SARL\nDate: 2025-01-02\nDue: 2025-01-02\nCurrency: EUR\nDescription: Goods\nQuantity: 1\nUnit price: 10.00\nNet: 10.00\nTax: 1.70\nTotal: 11.70\nCard terminal TX-9\n');
 assert.equal(pos.nativeMoves.find(m=>m.ref==='POS-101')?.state,'posted',JSON.stringify(pos.snapshot.internalBlockers));
 assert.equal(pos.nativeMoves.find(m=>m.ref==='POS-101').amount_total,11.7);
 assert.ok(pos.events.some(e=>e.kind==='pos_receipt.settlement'&&e.bucket==='replayable'));

}catch(error){failure=error.message;process.exitCode=1;}
writeFileSync(join(out,'summary.json'),JSON.stringify({nativeOdoo:true,decisions:'scripted source selections; not live Jev',correspondence:'mock prose; production final handler; no delivery',peakParallelJev:peak,passed:!failure,failure,fixture:{accountId,taxId},runs:summaries},null,2));console.log(JSON.stringify({out,passed:!failure,failure,runs:summaries}));
