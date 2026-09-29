#!/usr/bin/env node
// Read-only, focused replay of the Jev invoice account/tax path from a retained
// tenant run. No mailbox, Odoo write, visual extraction, or Luna fallback runs.
import {DatabaseSync} from 'node:sqlite';
import {readFileSync,readdirSync,mkdirSync,writeFileSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {jevEvaluator} from '../packages/tenant-workflows/jev.mjs';
import {tryJevInvoiceAssessment} from '../packages/tenant-workflows/invoice_jev_assessment.mjs';
import {createInvoiceTaxFieldExtractor,mergeInvoiceTaxContext} from '../packages/tenant-workflows/invoice_tax_field_extractor.mjs';

function args(argv){
 const result={};
 for(let i=0;i<argv.length;i++){
  const key=argv[i];
  if(key==='--include-receipts')result.includeReceipts=true;
  else if(key==='--extract-tax-fields')result.extractTaxFields=true;
  else if(['--workspace','--out','--reference','--catalog'].includes(key)&&argv[i+1])result[key.slice(2)]=argv[++i];
  else throw Error(`Unknown or incomplete option: ${key}`);
 }
 if(!result.workspace||!result.out)throw Error('Usage: node scripts/replay_invoice_jev.mjs --workspace TENANT_WORKSPACE --out OUTPUT_DIR [--reference TEXT] [--include-receipts] [--extract-tax-fields] [--catalog SAVED_INPUT_JSON]');
 return result;
}
function savedCatalog(workspace,explicit){
 if(explicit)return JSON.parse(readFileSync(explicit,'utf8'));
 const root=join(workspace,'internal/jev');
 for(const job of readdirSync(root)){
  const stage=join(root,job,'invoice-assessment');
  let attempts=[];try{attempts=readdirSync(stage);}catch{continue;}
  for(const attempt of attempts){
   try{return JSON.parse(readFileSync(join(stage,attempt,'input.json'),'utf8'));}catch{}
  }
 }
 throw Error('No retained invoice-assessment input found; pass --catalog');
}
function savedJevInputs(workspace){
 const root=join(workspace,'internal/accounting'),inputs=new Map();
 let cases=[];try{cases=readdirSync(root);}catch{return inputs;}
 for(const caseDir of cases){
  let revisions=[];try{revisions=readdirSync(join(root,caseDir));}catch{continue;}
  for(const revision of revisions){
   const stage=join(root,caseDir,revision,'counterparty');
   let files=[];try{files=readdirSync(stage);}catch{continue;}
   for(const file of files.filter(name=>name.endsWith('-invoice-jev-input.json'))){
    const input=JSON.parse(readFileSync(join(stage,file),'utf8'));
    inputs.set(`${input.primaryInvoice?.sourceSha256}:${value(input.facts?.reference)}`,input);
   }
  }
 }
 return inputs;
}
const value=f=>f?.value??null;
function sourcePart(structure){
 const values=[...Object.values(structure.facts??{}),...(structure.lines??[]).flatMap(line=>Object.values(line)),...(structure.discounts??[]).flatMap(line=>Object.values(line)),...Object.values(structure.taxContext??{})];
 const quotes=[...new Set(values.filter(f=>Number.isInteger(f?.source?.page)&&f.source.quote).map(f=>`[Source page ${f.source.page}]\n${f.source.quote}`))];
 return {pages:structure.pages,economicKind:structure.kind,relationshipEvidence:structure.relationship_evidence,text:quotes.join('\n\n')};
}
function preparedLines(structure){
 const lines=[...(structure.lines??[])];
 for(const discount of structure.discounts??[]){
  const amount=discount.amount.value.trim().startsWith('-')?discount.amount:{...discount.amount,value:'-'+discount.amount.value.trim().replace(/^\+/,''),source:{...discount.amount.source,printedValue:discount.amount.value,signBasis:'explicit source discount'}};
  lines.push({description:discount.description,quantity:null,unit_price:null,printed_amount:amount,basis:discount.basis,amountOnly:true,quantityInput:1,unitPriceInput:Number(amount.value),discount:true});
 }
 return lines.map((line,line_index)=>({line_index,...line}));
}
export function prepareInvoiceJevReplays(structures,extracted,catalog,{includeReceipts=false,reference=null,savedInputs=new Map()}={}){
 const bySource=new Map();
 for(const item of extracted){
  const key=`${item.sourceHash}:${value(item.facts?.reference)}`;
  if(!bySource.has(key))bySource.set(key,item);
 }
 const seen=new Set(),prepared=[];
 for(const envelope of structures)for(const structure of envelope.documents??[]){
  if(!['invoice','credit_note',...(includeReceipts?['expense_receipt']:[])].includes(structure.kind))continue;
  const ref=value(structure.facts?.reference),partner=value(structure.facts?.partner);
  const unique=`${structure.kind}:${partner}:${ref}`;
  if(seen.has(unique)||reference&&!`${partner} ${ref}`.toLowerCase().includes(reference.toLowerCase()))continue;
  seen.add(unique);
  const extraction=bySource.get(`${envelope.sourceHash}:${ref}`);
  const part=extraction?.sourcePart??sourcePart(structure);
  const lines=extraction?.lines?.map((line,line_index)=>({line_index,...line}))??preparedLines(structure);
  const direction=extraction?.direction??(structure.relationship==='seller'?'sale':'purchase');
  const reconstructed={...catalog,companyId:catalog.companyId??catalog.company.id,
   transaction:{direction,moveType:extraction?.moveType??(direction==='sale'?'out_invoice':'in_invoice'),relationshipUnresolved:extraction?.relationshipUnresolved??!['buyer','seller'].includes(structure.relationship)},
   facts:extraction?.facts??structure.facts,taxContext:extraction?.taxContext??structure.taxContext??null,
   lines,sourcePart:part,sourcePages:part.pages,
   primaryInvoice:{id:envelope.documentId,text:part.text},supportingEvidence:[],
   partners:catalog.partners.filter(p=>p.name===partner),candidateHistory:null,
  };
  const saved=savedInputs.get(`${envelope.sourceHash}:${ref}`);
  const input=saved??reconstructed;
  prepared.push({reference:ref,partner,kind:structure.kind,sourceHash:envelope.sourceHash,complete:structure.complete,
   structureIssues:structure.issues??[],hasExtractedEvent:Boolean(extraction),exactSavedInput:Boolean(saved),input});
 }
 return prepared;
}

async function main(){
 const options=args(process.argv.slice(2)),workspace=resolve(options.workspace),out=resolve(options.out);
 mkdirSync(out,{recursive:true,mode:0o700});
 const db=new DatabaseSync(join(workspace,'internal/workflows/registry.sqlite'),{readOnly:true});
 const rows=kind=>db.prepare('SELECT content FROM domain_events WHERE kind=? ORDER BY rowid').all(kind).map(row=>JSON.parse(row.content));
 const structures=rows('invoice.structure_assessed'),extracted=[...rows('invoice.extracted'),...rows('credit_note.extracted')];
 const failedStructures=db.prepare("SELECT content,reason,detail FROM domain_events WHERE kind='invoice.structure_requested' AND bucket='failed'").all()
  .map(row=>({content:JSON.parse(row.content),reason:row.reason,detail:row.detail?JSON.parse(row.detail):null}));
 db.close();
 const catalog=savedCatalog(workspace,options.catalog);
 const cases=prepareInvoiceJevReplays(structures,extracted,catalog,{...options,savedInputs:savedJevInputs(workspace)});
 const extractTaxFields=options.extractTaxFields?createInvoiceTaxFieldExtractor():null;
 const report=[];
 for(const [index,item] of cases.entries()){
  const trace=[],caseOut=join(out,`case-${String(index+1).padStart(2,'0')}`);
  mkdirSync(caseOut,{mode:0o700});
  try{
   let input=item.input,taxFieldExtraction=null;
   if(extractTaxFields&&input.transaction.direction==='purchase'&&input.sourcePart?.text){
    try{
     const extractedTax=await extractTaxFields({sourcePart:input.sourcePart,company:input.company,input});
     const merged=mergeInvoiceTaxContext(input.taxContext??{},extractedTax.taxContext);
     input={...input,taxContext:merged.taxContext};
     taxFieldExtraction={model:extractedTax.model,usage:extractedTax.usage,attempts:extractedTax.attempts,conflicts:merged.conflicts,taxContext:extractedTax.taxContext};
    }catch(error){taxFieldExtraction={error:error.message};}
   }
   const jev=await jevEvaluator({out:caseOut,maxCalls:256,maxTotalCalls:256,maxTotalReserved:2,retryPolicy:{maxRetries:1,baseTimeoutMs:90000,maxTimeoutMs:120000}});
   const result=await tryJevInvoiceAssessment(input,jev,{onDecision:decision=>trace.push(decision)});
   report.push({reference:item.reference,partner:item.partner,kind:item.kind,sourceHash:item.sourceHash,
    structureComplete:item.complete,structureIssues:item.structureIssues,hasExtractedEvent:item.hasExtractedEvent,exactSavedInput:item.exactSavedInput,
    sourceLines:item.input.lines.length,status:result?'selected':'fallback',taxFieldExtraction,
    selections:result?.jevSelections?.map(s=>({line_index:s.line_index,account:s.account?.account?.code??s.account?.code,tax_id:s.tax_id,tax_disposition:s.tax_disposition,calls:s.calls}))??null,trace});
  }catch(error){report.push({reference:item.reference,partner:item.partner,kind:item.kind,status:'error',error:error.message,trace});}
  const latest=report.at(-1);console.log(`${index+1}/${cases.length} ${item.reference??'(no reference)'}: ${latest.status}${latest.trace?.at(-1)?.reason?` (${latest.trace.at(-1).reason})`:''}`);
  writeFileSync(join(out,'report.json'),JSON.stringify(report,null,2)+'\n',{mode:0o600});
 }
 const structuredHashes=new Set(structures.map(item=>item.sourceHash));
 for(const failure of failedStructures){
  const sourceHash=failure.content.sourceHash;
  if(failure.content.classification?.kind!=='invoice'||structuredHashes.has(sourceHash)||failure.reason==='no_invoice_obligation_in_source')continue;
  report.push({reference:null,partner:null,kind:'invoice',sourceHash,status:'unavailable',stage:'visual_structure',reason:failure.reason,
   detail:failure.detail?.message??null});
 }
 writeFileSync(join(out,'report.json'),JSON.stringify(report,null,2)+'\n',{mode:0o600});
 console.log(`Report: ${join(out,'report.json')}`);
}
if(process.argv[1]&&resolve(process.argv[1])===new URL(import.meta.url).pathname)main().catch(error=>{console.error(error.message);process.exitCode=1;});
