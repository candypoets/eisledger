import {spawn} from 'node:child_process';
import {realpathSync} from 'node:fs';
import {resolve,sep} from 'node:path';
import {dateInput,numericInput} from './accounting/workflows/values.mjs';

const escaped=s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
// Infer a slash-date convention only from calendar-valid, unambiguous rows
// in this statement. Keep the printed literal alongside the normalized value.
export function bankStatementDates(rows){
 const alternatives=rows.map(row=>{
  const literal=row.date;
  if(typeof literal!=='string')throw Error('bank_pdf_date_or_quote_invalid');
  const match=/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(literal.trim());
  if(!match){const iso=dateInput(literal);if(!iso)throw Error('bank_pdf_date_or_quote_invalid');return {iso};}
  const [,a,b,y]=match,day=a.padStart(2,'0'),month=b.padStart(2,'0');
  const dmy=dateInput(`${y}-${month}-${day}`),mdy=dateInput(`${y}-${day}-${month}`);
  if(!dmy&&!mdy)throw Error('bank_pdf_date_or_quote_invalid');
  return {dmy,mdy};
 });
 const conventions=new Set(alternatives.flatMap(d=>d.dmy&&!d.mdy?['DMY']:d.mdy&&!d.dmy?['MDY']:[]));
 if(conventions.size>1)return {status:'unresolved',reason:'bank_statement_date_convention_conflicting'};
 const convention=[...conventions][0]??null;
 const dates=alternatives.map(d=>d.iso??(d.dmy===d.mdy?d.dmy:convention==='DMY'?d.dmy:convention==='MDY'?d.mdy:null));
 if(dates.some(d=>!d))return {status:'unresolved',reason:'bank_statement_date_convention_missing'};
 return {status:'resolved',convention,dates};
}

export function validateBankPdf(document,result){
 if(result.status==='unresolved')return result;
 if(result.sourceSha256!==document.sourceSha256||!['dated-transaction-block-v1','dated-amount-table-v1'].includes(result.profile)||
    !/^[A-Z]{3}$/.test(result.currency)||!Array.isArray(result.rows)||!result.rows.length)throw Error('bank_pdf_invalid_output');
 const currencyMatch=new RegExp(`\\b${escaped(result.currency)}\\b`).exec(document.text);
 if(!currencyMatch)throw Error('bank_pdf_currency_source_mismatch');
 const dating=bankStatementDates(result.rows);
 if(dating.status!=='resolved')return dating;
 const rows=result.rows.map((row,index)=>{
  if(typeof row.quote!=='string'||!row.quote.trim())throw Error('bank_pdf_date_or_quote_invalid');
  const matches=[...document.text.matchAll(new RegExp(row.quote.trim().split(/\s+/).map(escaped).join('\\s+'),'gu'))];
  if(matches.length!==1)throw Error('bank_pdf_row_source_ambiguous');
  const match=matches[0],raw=row.amount_literal??row.amount;
  const normalized=match[0].replace(/\s+/g,' ');
  if(!normalized.includes(raw)||!normalized.includes(row.date))throw Error('bank_pdf_source_value_mismatch');
  if(row.amount!==raw && !(row.direction_column==='debit'&&row.amount==='-'+raw.replace(/^\+/,'')))throw Error('bank_pdf_amount_changed');
  numericInput(row.amount);
  const source={sourceSha256:document.sourceSha256,textSha256:document.textSha256,
   startByte:Buffer.byteLength(document.text.slice(0,match.index)),endByte:Buffer.byteLength(document.text.slice(0,match.index+match[0].length)),
   quote:match[0],page:row.page,bbox:row.bbox,profile:result.profile};
  const fact=value=>({...source,value,raw:value});
  const reference=[row.description,row.metadata].filter(Boolean).join(' | ');
  // Description is a projection of the quoted row: each fragment must be in it.
  if(!row.description||!row.description.split(/\s+/).every(word=>normalized.includes(word))||
    (row.metadata&&!normalized.includes(row.metadata)))throw Error('bank_pdf_reference_source_mismatch');
  return {index,source:{date:{...fact(dating.dates[index]),raw:row.date,dateConvention:dating.convention},reference:fact(reference),description:fact(row.description),
   ...(/\bReference\s*:\s*(.+)$/i.exec(row.metadata??'')?{paymentReference:fact(/\bReference\s*:\s*(.+)$/i.exec(row.metadata)[1])}:{}),amount:{...fact(row.amount),raw,directionColumn:row.direction_column??'signed'},
   currency:{value:result.currency,raw:result.currency,sourceSha256:document.sourceSha256,textSha256:document.textSha256,
    startByte:Buffer.byteLength(document.text.slice(0,currencyMatch.index)),endByte:Buffer.byteLength(document.text.slice(0,currencyMatch.index+3))},
   ...(row.transaction_id?{transactionId:fact(row.transaction_id)}:{}),...(row.balance?{balance:fact(row.balance)}:{})}};
 });
 return {status:'extracted',profile:result.profile,rows,pages:result.pages,dateConvention:dating.convention};
}

export async function extractBankPdf({document,workspace,python='python3'}){
 if(!document.sourcePath?.toLowerCase().endsWith('.pdf'))return {status:'unresolved',reason:'bank_pdf_source_unavailable'};
 const root=realpathSync(workspace),path=realpathSync(resolve(root,document.sourcePath));
 if(!path.startsWith(root+sep))throw Error('bank_pdf_source_outside_workspace');
 const output=await new Promise((done,fail)=>{
  const child=spawn(python,['-m','eisledger.bank_pdf'],{stdio:['pipe','pipe','pipe']});
  let text='',error='',size=0;
  const timer=setTimeout(()=>{child.kill('SIGKILL');fail(Error('bank_pdf_extraction_timeout'));},60000);
  child.on('error',e=>{clearTimeout(timer);fail(e);});
  child.stdout.on('data',chunk=>{size+=chunk.length;if(size>16*1024*1024){child.kill('SIGKILL');fail(Error('bank_pdf_output_limit'));}else text+=chunk;});
  child.stderr.on('data',chunk=>{if(error.length<2000)error+=chunk;});
  child.on('close',code=>{clearTimeout(timer);if(code!==0)fail(Error('bank_pdf_extractor_failed: '+error));else{try{done(JSON.parse(text));}catch(e){fail(e);}}});
  child.stdin.end(JSON.stringify({path,sourceSha256:document.sourceSha256}));
 });
 return validateBankPdf(document,output);
}
