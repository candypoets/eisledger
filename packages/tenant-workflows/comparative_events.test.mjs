import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {Registry} from '../workflow-runtime/index.mjs';
import {comparativeOpenItemSource} from './comparative_events.mjs';
import {letterActionRequired} from './administrative_correspondence.mjs';
import {verifyComparativeMove} from './opening_native.mjs';

const passage='The invoice was included in prior-year income. Correct comparative retained earnings and\nreceivables with the handover evidence, not 2025 sales.';
const source=`Prior-year open item OLD-2024\nBureau Saule Services S.à r.l.\nCustomer Comptoir Erable; consulting delivered 10 December 2024; invoice OLD-2024 dated 12 December 2024.\nOutstanding at 31 December 2024: EUR 1,170.00. Original invoice: net EUR 1,170.00; no VAT charged; total EUR 1,170.00.\n${passage}\nPaid 10 May 2025 with reference OLD-2024.`;

test('only a fully source-backed prior-year open item enters the comparative route',async t=>{
 assert.deepEqual(comparativeOpenItemSource(source,passage),{reference:'OLD-2024',partner:'Comptoir Erable',amountLiteral:'1,170.00',amount:1170,date:'2024-12-31'});
 assert.equal(comparativeOpenItemSource(source.replace('total EUR 1,170.00','total EUR 1,270.00'),passage),null);
 assert.equal(comparativeOpenItemSource(source,passage.replace('Correct','Observed')),null);
 const root=mkdtempSync(join(tmpdir(),'comparative-route-')),registry=new Registry({path:join(root,'registry.sqlite'),tenantId:'test',ledgerId:'test',companyId:1});
 t.after(()=>{registry.close();rmSync(root,{recursive:true,force:true});});
 registry.createCase({caseId:'letter',workflow:'document',version:'1',data:{company:{name:'Bureau Saule Services S.à r.l.'}}});
 const extraction=registry.addExtraction({documentId:'letter',sourceHash:'a'.repeat(64),text:source,provenance:{sourcePath:'inbox/old-open-item.pdf'}});
 registry.attachEvidence('letter',{...extraction,role:'document',expectedRevision:registry.case('letter').revision});
 let emitted,finalized=false;
 await letterActionRequired({registry,event:{id:'action',content:{actionOwner:'accounting_action',source:{documentId:'letter',extractionId:extraction.extractionId,sourceHash:'a'.repeat(64),textHash:registry.extraction(extraction.extractionId).text_hash},passage:{quote:passage},interpretationEventId:'interpreted'}},
  enqueue:(kind,content,options)=>{emitted={kind,content,options};},finalize:()=>{finalized=true;},fail:(reason)=>{throw Error(reason);}});
 assert.ok(finalized);assert.equal(emitted.kind,'comparative.open_item_requested');assert.deepEqual(emitted.options.dependencies,['document.classified','document.archived','bank_statement.completed','payments.updated']);
});

test('comparative move recovery requires exact source amounts, partner and accounts',async()=>{
 const values={company_id:1,date:'2024-12-31',journal_id:3,move_type:'entry',ref:'Eisledger comparative OLD-2024:proof',line_ids:[
  [0,0,{account_id:175,partner_id:8,name:'Prior-year open item OLD-2024',debit:1170,credit:0}],
  [0,0,{account_id:73,name:'Prior-year result OLD-2024',debit:0,credit:1170}],
 ]};
 const move={id:51,company_id:[1,'Tenant'],date:values.date,journal_id:[3,'MISC'],move_type:'entry',ref:values.ref,state:'posted',line_ids:[144,145]};
 const lines=[{id:144,company_id:[1,'Tenant'],account_id:[175,'Customer'],partner_id:[8,'Comptoir'],name:'Prior-year open item OLD-2024',debit:1170,credit:0,tax_ids:[]},
  {id:145,company_id:[1,'Tenant'],account_id:[73,'Retained'],partner_id:false,name:'Prior-year result OLD-2024',debit:0,credit:1170,tax_ids:[]}];
 const rpc=async(model,method)=>model==='account.move'?[move]:lines;
 assert.equal((await verifyComparativeMove(rpc,values,51))?.id,51);
 assert.equal(await verifyComparativeMove(async(model)=>model==='account.move'?[move]:[{...lines[0],partner_id:[9,'Wrong']},lines[1]],values,51),null);
 assert.equal(await verifyComparativeMove(async(model)=>model==='account.move'?[move]:[{...lines[0],debit:1171},lines[1]],values,51),null);
});
