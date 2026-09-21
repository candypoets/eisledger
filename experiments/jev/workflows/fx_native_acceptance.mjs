import {gunzipSync} from 'node:zlib';
import {dirname} from 'node:path';
// Historical FX native Odoo acceptance: scripted semantic choices, real production event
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
assert.notEqual(environment.port,18089,'Reserved testing port is forbidden for this FX harness');
assert.ok(environment.root.startsWith('/srv/eisledger-fx-tests/'),'Use a dedicated FX environment root');
mkdirSync(out,{recursive:true});
const frozenPath=resolve(process.argv[4]);
const frozenManifest=JSON.parse(readFileSync(frozenPath));
const frozen={...frozenManifest,data:gunzipSync(readFileSync(join(dirname(frozenPath),frozenManifest.archive))).toString('base64')};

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
let loseRateReply=true,loseBankReply=true;
const rpc=async(...args)=>{
 if(args[0]==='eisledger.currency.rates'&&args[1]==='acquire'){
  const result=await native(args[0],args[1],[...args[2],frozen]);
  if(loseRateReply&&result.status==='covered'){loseRateReply=false;throw Error('Injected loss after native FX acquisition commit');}
  return result;
 }
 const result=await native(...args);if(loseBankReply&&args[0]==='account.bank.statement.line'&&args[1]==='create'){loseBankReply=false;throw Error('Injected loss after native bank import commit');}if(injectPostLoss&&args[0]==='account.move'&&args[1]==='action_post'){injectPostLoss=false;throw Error('Injected loss after native posting committed');}return result;};
const ask=async(packet,{node})=>{
 active++;peak=Math.max(peak,active);await new Promise(resolve=>setImmediate(resolve));
 try{
  if(node==='mail.routing.v1')return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{probability:packet.state.message.attachments.length?(k==='accountingWork'?1:0):(k==='accountingQuestion'?1:0)}]))};
  const text=packet.state.source?.text??'';const bank=text.startsWith('ccy|'),pos=text.startsWith('Receipt ');
  const fixed={kind:bank?'bank_statement':pos?'pos_receipt':'invoice',companyRole:bank?'account_holder':'seller',category:bank?'bank_statements':'sales_invoices',scope:'tenant',completeness:'single',documentDate:'NONE',accountingPeriod:'NONE',periodBasis:'NONE',coverage:'covered',partner:'NEW',account:`id_${accountId}`,tax:`id_${taxId}`,branch:'sale',evidence:packet.state.primaryDocumentId,form:'sale',tender:'card',economicOrigin:'resale',tenderEvidence:packet.state.document?.id};
  const reference=packet.state.documents?.[0]?.text.includes('INV-841')?'INV-841':'INV-840';
  const isPos=packet.state.documents?.[0]?.text.startsWith('Receipt ');
  if(isPos)fixed.account=`id_${resaleId}`;
  const literal={partner:'Acme SARL',reference,date:'2025-01-02',due:'2025-01-31',currency:'USD',description:'Consulting',quantity:'1',unit_price:'100.00',net:'100.00',tax:'17.00',total:'117.00'};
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
   else if(node==='bank_statement_source_balances')choice=packet.state.document.text?Object.entries(q.criteria).find(([,v])=>v.startsWith(key==='opening'?'0:':'117.00:')&&v.includes(key==='opening'?'Opening balance':'Closing balance'))?.[0]:'NONE';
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
const invoice=ref=>`Invoice ${ref}\nSeller: Example SARL\nCustomer: Acme SARL\nDate: 2025-01-02\nDue: 2025-01-31\nCurrency: USD\nDescription: Consulting\nQuantity: 1\nUnit price: 100.00\nNet: 100.00\nTax: 17.00\nTotal: 117.00\n`;
let failure;
try{
 const missing=await native('eisledger.currency.rates','inspect_coverage',[1,[{currency:'USD',date_from:'2025-01-02'}]]);
 assert.equal(missing.status,'missing');
 const interruptedRate=await run('invoice-email',invoice('INV-840'));
 assert.equal(interruptedRate.nativeMoves.length,0,'No invoice mutation before rate receipt notification');
 assert.ok(interruptedRate.events.some(e=>e.kind==='currency_rates.requested'&&e.bucket==='replayable'));
 const first=await run('fx-recovery-email',null);
 assert.equal(first.events.filter(e=>e.kind==='currency_rates.updated').length,1,'Recovered acquisition emits exactly one notification');
 assert.equal((await native('eisledger.currency.acquisition','search_count',[[]])),1,'No duplicate after externally committed write');
 assert.equal(first.nativeMoves.length,1,JSON.stringify(first.snapshot.internalBlockers));assert.equal(first.nativeMoves[0].state,'posted');assert.equal(first.nativeMoves[0].amount_total,117);
 assert.ok(first.events.some(e=>e.kind==='invoice.reconciliation'&&e.bucket==='replayable'));
 const lostBank=await run('payment-email','ccy|reference|booked|value|account|holder\nUSD|Settlement INV-840|2025-01-31|117.00|SAV-X|Example SARL\nOpening balance 0\nClosing balance 117.00\n');
 assert.equal(lostBank.nativeBankLines.length,1,'Bank write committed despite lost response');
 assert.equal(lostBank.nativeBankLines[0].is_reconciled,false,'Bank import never reconciles');
 const failedBank=lostBank.events.find(e=>e.kind==='bank_statement.mapped'&&e.bucket==='failed');assert.ok(failedBank,JSON.stringify(lostBank.snapshot.internalBlockers));
 registry=new Registry({path:join(workspace,'internal/workflows/registry.sqlite'),...identity});
 replayEvent(registry,failedBank.id,{actor:'fx-test',reason:'Recover native bank import after response loss'});registry.close();
 const paid=await run('bank-recovery-email',null);
 assert.ok(paid.events.some(e=>e.kind==='bank_statement.completed'),'Foreign statement balances verified by Odoo');
 const nativeStatement=await native('account.bank.statement','search_read',[[]],{fields:['balance_start','balance_end','balance_end_real','journal_id']});
 assert.equal(nativeStatement.length,1);assert.equal(nativeStatement[0].balance_start,0);assert.equal(nativeStatement[0].balance_end,117);assert.equal(nativeStatement[0].balance_end_real,117);
 writeFileSync(join(out,'native-statements.json'),JSON.stringify(nativeStatement,null,2));
 assert.equal(paid.nativeMoves[0].payment_state,'paid',JSON.stringify(paid.snapshot.internalBlockers));assert.equal(paid.nativeBankLines.length,1);assert.equal(paid.nativeBankLines[0].is_reconciled,true);
 const mutationsBefore=calls.filter(e=>e.event==='rpc_intent'&&!['search_read','read','fields_get','get_param'].includes(e.request.method)).length;
 await run('payment-email','ccy|reference|booked|value|account|holder\nUSD|Settlement INV-840|2025-01-31|117.00|SAV-X|Example SARL\nOpening balance 0\nClosing balance 117.00\n');
 assert.equal(calls.filter(e=>e.event==='rpc_intent'&&!['search_read','read','fields_get','get_param'].includes(e.request.method)).length,mutationsBefore);
 injectPostLoss=true;const interrupted=await run('posting-loss',invoice('INV-841'));
 const failed=interrupted.events.find(e=>e.kind==='invoice.recorded'&&e.bucket==='failed');assert.ok(failed,'Posting response loss must remain visible');
 assert.equal(interrupted.nativeMoves.find(m=>m.ref==='INV-841').state,'posted');
 registry=new Registry({path:join(workspace,'internal/workflows/registry.sqlite'),...identity});replayEvent(registry,failed.id,{actor:'test-recovery',reason:'Native posted state verified after injected response loss'});registry.close();
 const recovered=await run('posting-recovery',null);
 assert.equal(recovered.events.find(e=>e.id===failed.id).bucket,'finalized',JSON.stringify(recovered.snapshot.internalBlockers));
 assert.equal(recovered.nativeMoves.filter(m=>m.ref==='INV-841').length,1);
 assert.ok(!recovered.events.some(e=>e.bucket==='failed'),'Recovery must leave no failed accounting events');
 const weekend=await native('eisledger.currency.rates','acquire',[1,[{currency:'USD',date_from:'2025-01-05'}],'native-weekend',frozen]);
 assert.equal(weekend.status,'covered');assert.equal(weekend.evidence[0].publication_date,'2025-01-03');
 const unsupported=await native('eisledger.currency.rates','acquire',[1,[{currency:'RUB',date_from:'2025-01-05'}],'native-unsupported',frozen]);
 assert.equal(unsupported.status,'unavailable');
 const repeated=await native('eisledger.currency.rates','acquire',[1,[{currency:'USD',date_from:'2025-01-05'}],'native-weekend',frozen]);
 assert.equal(repeated.acquisition_id,weekend.acquisition_id);
 await assert.rejects(native('eisledger.currency.rates','acquire',[1,[{currency:'USD',date_from:'2025-01-06'}],'native-weekend',frozen]));
 await assert.rejects(native('eisledger.currency.rates','inspect_coverage',[999999,[{currency:'USD',date_from:'2025-01-05'}]]));
 // Remove only provenance in this disposable tenant; do not invent a rate.
 const rateId=weekend.evidence[0].rate_id;
 await native('res.currency.rate','write',[[rateId],{provider_id:false}]);
 assert.equal((await native('eisledger.currency.rates','inspect_coverage',[1,[{currency:'USD',date_from:'2025-01-05'}]])).status,'missing');
 assert.equal((await native('eisledger.currency.rates','acquisition_status',[1,[{currency:'USD',date_from:'2025-01-05'}],'native-weekend'])).status,'missing');
 const repaired=await native('eisledger.currency.rates','acquire',[1,[{currency:'USD',date_from:'2025-01-05'}],'native-weekend-provenance-repair',frozen]);
 assert.equal(repaired.status,'covered');assert.equal(repaired.evidence[0].rate_id,rateId);
 const rates=await native('res.currency.rate','search_read',[[['eisledger_fx_snapshot_id','!=',false]]],{fields:['name','rate','currency_id','eisledger_fx_snapshot_id']});
 writeFileSync(join(out,'native-rates.json'),JSON.stringify(rates,null,2));


}catch(error){failure=error.message;process.exitCode=1;}
writeFileSync(join(out,'summary.json'),JSON.stringify({nativeOdoo:true,fxSourceSha256:frozen.sha256,decisions:'scripted source selections; not live Jev',correspondence:'mock prose; production final handler; no delivery',peakParallelJev:peak,passed:!failure,failure,fixture:{accountId,taxId},runs:summaries},null,2));console.log(JSON.stringify({out,passed:!failure,failure,runs:summaries}));
