import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry, listEvents, getEvent} from '../workflow-runtime/index.mjs';
import {runTenantJob} from './engine.mjs';
import {digest} from './document_intake.mjs';

export function fixture(t) {
 const root=mkdtempSync(join(tmpdir(),'pos-stages-')),workspace=join(root,'workspace'),jobPath=join(root,'job.json');
 mkdirSync(join(workspace,'inbox/m1'),{recursive:true});mkdirSync(join(root,'document-extraction'),{recursive:true});
 const text='Receipt POS-101\nSeller: Example SARL\nCustomer: Acme SARL\nDate: 2025-01-02\nDue: 2025-01-02\nCurrency: EUR\nDescription: Goods\nQuantity: 1\nUnit price: 10.00\nNet: 10.00\nTax: 1.70\nTotal: 11.70\nCard terminal TX-9\n';
 const sourcePath='inbox/m1/receipt.pdf';writeFileSync(join(workspace,sourcePath),text);
 const textPath=join(root,'document-extraction/text.txt'),imagePath=join(root,'document-extraction/page.png');
 writeFileSync(textPath,text);writeFileSync(imagePath,'synthetic image placeholder');
 const job={id:'job-pos',tenant:{id:'test-tenant'},message:{external_message_id:'<pos@test.invalid>',received_at:'2025-02-01T00:00:00Z',subject:'Book this receipt',body:'Please record the attached POS receipt.',attachments:[{filename:'receipt.pdf',stored_path:sourcePath,sha256:digest(text),size:Buffer.byteLength(text),content_type:'application/pdf'}]}};
 writeFileSync(jobPath,JSON.stringify(job));
 writeFileSync(join(root,'document-extraction.json'),JSON.stringify({version:2,attachments:[{source_path:sourcePath,sha256:digest(text),status:'processed',detected_content_type:'application/pdf',visual_review_status:'not_reviewed',warnings:[],page_count:1,page_images:[imagePath],ocr_text_paths:[],embedded_text_path:textPath}]}));
 const options={path:join(workspace,'internal/workflows/registry.sqlite'),tenantId:'test-tenant',ledgerId:'test-ledger',companyId:1};
 const registry=new Registry(options);let move,moveLine;const attachments=[];
 const rpc=async(model,method,args=[],kwargs={})=>{
  if(model==='res.company')return [{id:1,name:'Example SARL',currency_id:[2,'EUR'],partner_id:[30,'Example SARL'],transfer_account_id:[40,'Transfers']}];
  if(method==='fields_get')return {move_type:{selection:[['out_receipt','Sales Receipt'],['in_invoice','Vendor Bill']]},partner_id:{},currency_id:{},company_id:{},name:{},description:{},invoice_repartition_line_ids:{},refund_repartition_line_ids:{},type_tax_use:{}};
  if(model==='res.currency')return [{id:2,name:'EUR'}];
  if(model==='res.partner')return [{id:3,name:'Acme SARL',company_id:[1,'Example']}];
  if(model==='account.group')return [{id:4,name:'Goods sales',code_prefix_start:'70',code_prefix_end:'70',parent_id:false}];
  if(model==='account.account')return [{id:5,name:'Goods sales',code:'700000',account_type:'income',company_id:[1,'Example']}];
  if(model==='account.tax')return [{id:6,name:'Sales VAT',company_id:[1,'Example'],invoice_repartition_line_ids:[],refund_repartition_line_ids:[]}];
  if(model==='account.fiscal.position')return [];
  if(model==='account.move'){
   if(method==='search_read')return move?[move]:[];
   if(method==='create'){
    const v=args[0];move={...v,id:7,company_id:[1,'Example'],partner_id:[3,'Acme'],currency_id:[2,'EUR'],invoice_line_ids:[8],state:'draft',amount_untaxed:10,amount_tax:1.7,amount_total:11.7,amount_residual:11.7,payment_state:'not_paid'};
    const l=v.invoice_line_ids[0][2];moveLine={...l,id:8,company_id:[1,'Example'],move_id:[7,'Receipt'],account_id:[l.account_id,'Goods sales'],tax_ids:l.tax_ids[0][2]};return 7;
   }
   if(method==='action_post'){move.state='posted';return true;}
   if(method==='read')return [move];
  }
  if(model==='account.move.line'){
   if(method==='search_read')return moveLine&&move?[moveLine]:[];
   if(method==='read')return [moveLine];
  }
  if(model==='ir.attachment'){
   if(method==='search_read')return attachments;
   if(method==='create'){const row={...args[0],id:20+attachments.length};attachments.push(row);return row.id;}
   if(method==='read')return attachments.filter(a=>args[0].includes(a.id));
  }
  throw Error(`Unexpected RPC ${model}.${method}`);
 };
 const ask=async(packet,{node}={})=>{
  if(node==='mail.routing.v1')return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{probability:k==='accountingWork'?1:0}]))};
  const fixed={kind:'pos_receipt',companyRole:'seller',category:'receipts',scope:'tenant',completeness:'single',documentDate:'NONE',accountingPeriod:'NONE',periodBasis:'NONE',coverage:'covered',partner:'id_3',group:'id_4',tax_6:'yes',account:'id_5',tax:'id_6',branch:'sale',evidence:packet.state.primaryDocumentId,form:'sale',tender:'card',economicOrigin:'resale',tenderEvidence:packet.state.document?.id};
  const literal={partner:'Acme SARL',reference:'POS-101',date:'2025-01-02',due:'2025-01-02',currency:'EUR',description:'Goods',quantity:'1',unit_price:'10.00',net:'10.00',tax:'1.70',total:'11.70'};
  const answers={};
  for(const [key,q] of Object.entries(packet.questions)){
   let choice=node==='invoice_source_inputs'?Object.entries(q.criteria).find(([,v])=>v===literal[key])?.[0]:node==='invoice_posting_scope'?'post':fixed[key];
   assert.ok(Object.hasOwn(q.criteria,choice),`unhandled ${node}/${key}`);
   answers[key]={choice,confidence:1,probabilities:{[choice]:1}};
  }
  return {answers};
 };
 t.after(()=>{registry.close();rmSync(root,{recursive:true,force:true});});
 return {registry,jobPath,workspace,company:{name:'Example SARL',fiscalYearEnd:{month:12,day:31}},ask,rpc};
}

