#!/usr/bin/env node
// Benchmark invoice structure extraction models against a retained corpus.
// Read-only against the corpus; writes attempt artifacts and a report under
// --out. Never touches Odoo. OpenRouter key via --key-file or OPENROUTER_API_KEY.
import {createHash} from 'node:crypto';
import {readFileSync,writeFileSync,mkdirSync,readdirSync,statSync} from 'node:fs';
import {basename,dirname,join,resolve} from 'node:path';
import {DatabaseSync} from 'node:sqlite';
import {createInvoiceStructureInterpreter} from '../packages/tenant-workflows/invoice_structure.mjs';

function args(argv){
 const result={};
 for(let i=0;i<argv.length;i++){
  const key=argv[i];
  if(['--corpus','--out','--models','--baseline','--key-file','--golden-registry','--include','--base-url','--api-key-env'].includes(key)&&argv[i+1])result[key.slice(2)]=argv[++i];
  else throw Error(`Unknown or incomplete option: ${key}`);
 }
 if(!result.corpus||!result.out)throw Error('Usage: node scripts/benchmark_invoice_structure.mjs --corpus RUN_DIR --out OUTPUT_DIR [--models a,b] [--baseline MODEL] [--key-file PATH] [--golden-registry REGISTRY.sqlite] [--include TEXT] [--base-url URL --api-key-env NAME]');
 return result;
}
const compact=value=>String(value??'').normalize('NFKC').replace(/\s+/g,' ').trim();
const norm=value=>compact(value).toLowerCase();
const num=value=>{const match=String(value??'').replace(/[\s  ]/g,'').replace(/\./g,'').replace(',','.').match(/[+-]?\d+(?:\.\d+)?/);return match?Number(match[1]??match[0]):null;};
const parseArgs=args(process.argv.slice(2));
const corpus=resolve(parseArgs.corpus),out=resolve(parseArgs.out);
mkdirSync(out,{recursive:true,mode:0o700});

function loadCorpus(){
 const manifest=JSON.parse(readFileSync(join(corpus,'document-extraction.json'),'utf8'));
 if(!Array.isArray(manifest.attachments))throw Error('Corpus manifest lacks attachments');
 const job=JSON.parse(readFileSync(join(corpus,'job.json'),'utf8'));
 const config=JSON.parse(readFileSync(join(corpus,'config.json'),'utf8'));
 const documents=[];
 for(const attachment of manifest.attachments){
  if(attachment.status!=='processed'||!attachment.page_images?.length)continue;
  if(parseArgs.include&&!attachment.filename.toLowerCase().includes(parseArgs.include.toLowerCase()))continue;
  const pageTexts=(attachment.ocr_text_paths??[]).map(path=>{try{return readFileSync(path,'utf8');}catch{return '';}});
  const embedded=(()=>{try{return readFileSync(attachment.embedded_text_path,'utf8');}catch{return '';}})();
  const embeddedPages=embedded.split('\f');
  const text=embedded.trim()?embedded:pageTexts.join('\n\n');
  // Fidelity is checked against the page text a reader could verify from:
  // the embedded text layer plus the OCR pass, so neither alone unfairly fails.
  const verifiablePages=pageTexts.map((ocr,index)=>[embeddedPages[index]??'',ocr].filter(Boolean).join('\n'));
  const images=attachment.page_images.map(path=>{
   const bytes=readFileSync(path);
   return {path:basename(path),size:bytes.length,sha256:createHash('sha256').update(bytes).digest('hex')};
  });
  documents.push({key:attachment.filename,sourceSha256:attachment.sha256,pageTexts:verifiablePages,
   document:{id:attachment.filename,text,sourceSha256:attachment.sha256,
    extraction:{pageCount:attachment.page_count,images,imageRoot:dirname(resolve(attachment.page_images[0]))}}});
 }
 return {documents,company:config.company??{},request:{currentMessage:job.message?.body??''}};
}

function loadGolden(){
 const registry=parseArgs['golden-registry']??(()=>{try{return JSON.parse(readFileSync(join(corpus,'config.json'),'utf8')).workspace+'/internal/workflows/registry.sqlite';}catch{return null;}})();
 if(!registry)return new Map();
 let db;try{db=new DatabaseSync(registry,{readOnly:true});}catch{return new Map();}
 const golden=new Map();
 try{
  const rows=db.prepare("SELECT content FROM domain_events WHERE kind IN ('invoice.extracted','credit_note.extracted') ORDER BY rowid").all();
  for(const row of rows){
   const content=JSON.parse(row.content),hash=content.sourceHash;
   if(!hash||golden.has(hash))continue;
   const value=f=>f?.value??null;
   golden.set(hash,{kind:content.moveType?.includes('refund')?'credit_note':'invoice',
    partner:value(content.facts?.partner),reference:value(content.facts?.reference),date:value(content.facts?.date),
    currency:value(content.facts?.currency),net:num(content.facts?.net?.value),tax:num(content.facts?.tax?.value),total:num(content.facts?.total?.value)});
  }
 }finally{db.close();}
 return golden;
}

async function loadPricing(models){
 const list=await (await fetch('https://openrouter.ai/api/v1/models')).json();
 const byId=new Map((list.data??[]).map(m=>[m.id,m.pricing??{}]));
 return models.map(id=>{const p=byId.get(id);return {id,prompt:Number(p?.prompt??0),completion:Number(p?.completion??0)};});
}

const CURRENCY_SYMBOLS={'€':'eur','$':'usd','£':'gbp','¥':'jpy','₣':'chf'};
function matchField(field,got,want){
 if(want==null||want==='')return null;
 if(got==null||got==='')return false;
 if(['net','tax','total'].includes(field)){const a=num(got),b=typeof want==='number'?want:num(want);return a!=null&&b!=null&&Math.abs(a-b)<=0.011;}
 if(field==='currency'){const canon=v=>CURRENCY_SYMBOLS[v]??norm(v);return canon(String(got).trim().toLowerCase())===canon(String(want).trim().toLowerCase());}
 const a=norm(got),b=norm(want);
 if(field==='reference')return a===b||a.includes(b)||b.includes(a);
 if(field==='partner')return a===b||a.includes(b)||b.includes(a);
 return a===b;
}
function scoreAgainstGolden(documents,golden){
 const expected=golden.get(documents.__sourceHash);
 if(!expected)return null;
 const score={};
 let best=null;
 for(const d of documents){const facts=d.facts??{};const m={
  partner:matchField('partner',facts.partner?.value,expected.partner),
  reference:matchField('reference',facts.reference?.value,expected.reference),
  date:matchField('date',facts.date?.value,expected.date),
  currency:matchField('currency',facts.currency?.value,expected.currency),
  net:matchField('net',facts.net?.value,expected.net),
  tax:matchField('tax',facts.tax?.value,expected.tax),
  total:matchField('total',facts.total?.value,expected.total)};
  const matched=Object.values(m).filter(v=>v===true).length,scored=Object.values(m).filter(v=>v!==null).length;
  if(scored&&(!best||matched/scored>best.matched/best.scored))best={m,matched,scored};
 }
 if(!best)return null;
 score.fields=best.m;score.fieldMatch=best.matched;score.fieldScored=best.scored;
 return score;
}
function quoteFidelity(documents,pageTexts){
 let verified=0,claimed=0;const failures=[];
 const check=(value,quote,page,label,source)=>{
  const pageText=pageTexts[page-1];
  if(typeof pageText!=='string')return;
  // Normalized values (e.g. ISO dates) carry the printed form in printedValue.
  const printed=source?.printedValue??value;
  const squashed=s=>norm(s).replace(/\s/g,'');
  if(printed!=null&&compact(printed)&&(norm(pageText).includes(norm(printed))||squashed(pageText).includes(squashed(printed))))verified++;
  else{claimed++;failures.push({label,page,value:String(printed??value??'').slice(0,60),quote:String(quote??'').slice(0,60)});return;}
  claimed++;
 };
 for(const d of documents){
  for(const [k,f] of Object.entries(d.facts??{}))check(f?.value,f?.source?.quote,f?.source?.page,'facts.'+k,f?.source);
  for(const line of d.lines??[])for(const k of ['description','quantity','unit_price','printed_amount'])check(line?.[k]?.value,line?.[k]?.source?.quote,line?.[k]?.source?.page,'line.'+k,line?.[k]?.source);
  for(const discount of d.discounts??[])for(const k of ['description','amount'])check(discount?.[k]?.value,discount?.[k]?.source?.quote,discount?.[k]?.source?.page,'discount.'+k,discount?.[k]?.source);
  for(const c of d.context??[])check(c?.value,c?.source?.quote,c?.source?.page,'context',c?.source);
  for(const [k,f] of Object.entries(d.taxContext??{}))if(f&&typeof f==='object'&&'value'in f)check(f.value,f.source?.quote,f.source?.page,'taxContext.'+k,f.source);
 }
 return {verified,claimed,ratio:claimed?verified/claimed:null,failures:failures.slice(0,10)};
}

// baseUrl targets a non-OpenRouter OpenAI-compatible endpoint (e.g. DeepSeek's
// official API): rewrite URL/headers and drop OpenRouter-only fields. A 400 that
// mentions the response format falls back to plain json_object mode, recorded.
function relaxingFetch(relaxLog,{baseUrl=null,apiKey=null}={}){
 const impl=globalThis.fetch;
 const prepare=(url,options)=>{
  if(!baseUrl)return [url,options];
  const body=JSON.parse(options.body);
  delete body.provider;
  return [baseUrl,{...options,headers:{Authorization:`Bearer ${apiKey}`,'Content-Type':'application/json'},body:JSON.stringify(body)}];
 };
 const call=async(rawUrl,rawOptions,relaxed,contentRetries=0,formatRetries=0)=>{
  const [url,options]=prepare(rawUrl,rawOptions);
  const res=await impl(url,options);
  if(res.ok){
   const text=await res.text();
   let parsed=null;try{parsed=JSON.parse(text);}catch{}
   // Some experimental providers answer 200 with no message content under load.
   if(typeof parsed?.choices?.[0]?.message?.content!=='string'&&contentRetries<2){
    relaxLog.push('retried empty content ('+(contentRetries+1)+')');
    return call(rawUrl,rawOptions,relaxed,contentRetries+1,formatRetries);
   }
   return {ok:true,status:res.status,json:async()=>JSON.parse(text)};
  }
  const text=await res.text();let parsed=null;try{parsed=JSON.parse(text);}catch{}
  const message=JSON.stringify(parsed??text).toLowerCase();
  if(baseUrl&&res.status===400&&formatRetries<1&&/response_format|json_schema|schema/.test(message)){
   const body=JSON.parse(options.body);
   if(body.response_format?.type==='json_schema'){body.response_format={type:'json_object'};relaxLog.push('fell back to json_object after '+res.status);return call(rawUrl,{...rawOptions,body:JSON.stringify(body)},true,0,formatRetries+1);}
  }
  // 400: unsupported parameter. 404 with "Filter by Parameters": require_parameters
  // left no providers (e.g. reasoning declared for a non-thinking model). In both
  // cases drop `reasoning` first, then require_parameters, keeping strict schema.
  if((res.status===400||res.status===404)&&!relaxed&&/reasoning|require_parameters|unsupported|parameter|no endpoints found/.test(message)){
   try{
    const body=JSON.parse(options.body);
    if(body.reasoning){delete body.reasoning;relaxLog.push('dropped reasoning after '+res.status);return call(rawUrl,{...rawOptions,body:JSON.stringify(body)},true,contentRetries,formatRetries);}
    if(body.provider?.require_parameters){body.provider={...body.provider,require_parameters:false};relaxLog.push('dropped require_parameters after '+res.status);return call(rawUrl,{...rawOptions,body:JSON.stringify(body)},true,contentRetries,formatRetries);}
   }catch{}
  }
  return {ok:res.ok,status:res.status,json:async()=>JSON.parse(text)};
 };
 return (url,options)=>call(url,options,false);
}

const {documents,company,request}=loadCorpus();
const golden=loadGolden();
const models=(parseArgs.models??'google/gemini-3.1-flash-lite').split(',');
const baseline=parseArgs.baseline??'google/gemini-3.1-flash-lite';
const pricing=parseArgs['base-url']?models.map(id=>({id,prompt:0,completion:0})):await loadPricing(models);
const directKey=parseArgs['api-key-env']?process.env[parseArgs['api-key-env']]:null;
if(parseArgs['base-url']&&!directKey)throw Error('--base-url requires --api-key-env naming a set environment variable');
console.log(`Corpus: ${documents.length} documents, golden facts for ${golden.size} sources`);
console.log('Models: '+models.join(', ')+(parseArgs['base-url']?' via '+parseArgs['base-url']:''));

const results=[];
for(const model of models){
 const modelOut=join(out,model.replaceAll('/','__'));
 const relaxLog=[],credentials=directKey?{apiKey:directKey}:(process.env.OPENROUTER_API_KEY?{apiKey:process.env.OPENROUTER_API_KEY}:{keyFile:parseArgs['key-file']??process.env.EISLEDGER_OPENROUTER_KEY_FILE??'/srv/eisledger-jeff/config/openrouter.key'});
 const fetchImpl=parseArgs['base-url']?relaxingFetch(relaxLog,{baseUrl:parseArgs['base-url'],apiKey:directKey}):relaxingFetch(relaxLog);
 const interpret=createInvoiceStructureInterpreter({out:modelOut,model,...credentials,fetchImpl,timeoutMs:120000});
 for(const item of documents){
  const started=performance.now();let entry={model,key:item.key,sourceSha256:item.sourceSha256};
  try{
   const documentsOut=await interpret({document:item.document,company,request});
   documentsOut.__sourceHash=item.sourceSha256;
   const attempt=join(modelOut,readdirSync(modelOut).filter(n=>n.startsWith('attempt-')).sort((a,b)=>statSync(join(modelOut,a)).mtimeMs-statSync(join(modelOut,b)).mtimeMs).at(-1));
   let invocation={};try{invocation=JSON.parse(readFileSync(join(attempt,'invocation.json'),'utf8'));}catch{}
   const goldenScore=scoreAgainstGolden(documentsOut,golden);
   const fidelity=quoteFidelity(documentsOut,item.pageTexts);
   entry={...entry,status:'ok',documentsFound:documentsOut.length,
    kinds:documentsOut.map(d=>d.kind),complete:documentsOut.map(d=>d.complete),
    extracted:documentsOut.map(d=>({kind:d.kind,relationship:d.relationship,complete:d.complete,
     facts:Object.fromEntries(Object.entries(d.facts??{}).map(([k,f])=>[k,f?.value??null])),
     lines:(d.lines??[]).length,discounts:(d.discounts??[]).length,issues:d.issues??[]})),
    golden:goldenScore,fidelity,
    usage:invocation.usage??null,elapsedMs:Math.round(performance.now()-started),relaxLog:[...relaxLog]};
  }catch(error){entry={...entry,status:'error',error:error.message,elapsedMs:Math.round(performance.now()-started),relaxLog:[...relaxLog]};}
  relaxLog.length=0;
  results.push(entry);
  console.log(`${model} | ${item.key}: ${entry.status}${entry.golden?` golden ${entry.golden.fieldMatch}/${entry.golden.fieldScored}`:''}${entry.fidelity?` fidelity ${entry.fidelity.verified}/${entry.fidelity.claimed}`:''}${entry.usage?` ${entry.usage.prompt_tokens ?? entry.usage.promptTokens ?? '?'}tok`:''}`);
  writeFileSync(join(out,'results.json'),JSON.stringify(results,null,2)+'\n',{mode:0o600});
 }
}
// Aggregate per model.
const price=Object.fromEntries(pricing.map(p=>[p.id,p]));
const summary=models.map(model=>{
 const rows=results.filter(r=>r.model===model);
 const ok=rows.filter(r=>r.status==='ok');
 const goldenRows=ok.filter(r=>r.golden);
 const fidelityRows=ok.filter(r=>r.fidelity?.claimed);
 const cost=ok.reduce((sum,r)=>{const u=r.usage??{};if(typeof u.cost==='number')return sum+u.cost;const p=price[model]??{prompt:0,completion:0};const pt=u.prompt_tokens??u.promptTokens??0,ct=u.completion_tokens??u.completionTokens??0;return sum+(pt*p.prompt+ct*p.completion);},0);
 return {model,calls:rows.length,ok:ok.length,errors:rows.length-ok.length,
  goldenMatched:goldenRows.reduce((s,r)=>s+r.golden.fieldMatch,0),goldenScored:goldenRows.reduce((s,r)=>s+r.golden.fieldScored,0),goldenDocs:goldenRows.length,
  quotesVerified:fidelityRows.reduce((s,r)=>s+r.fidelity.verified,0),quotesClaimed:fidelityRows.reduce((s,r)=>s+r.fidelity.claimed,0),
  meanElapsedMs:ok.length?Math.round(ok.reduce((s,r)=>s+r.elapsedMs,0)/ok.length):null,totalCostUsd:cost};
});
const report={corpus,generatedAt:new Date().toISOString(),baseline,summary,results};
writeFileSync(join(out,'report.json'),JSON.stringify(report,null,2)+'\n',{mode:0o600});
console.log('\nSummary (vs baseline '+baseline+', golden = retained invoice.extracted facts):');
for(const s of summary)console.log(`  ${s.model}: ok ${s.ok}/${s.calls}, golden fields ${s.goldenMatched}/${s.goldenScored} (${s.goldenDocs} docs), quotes ${s.quotesVerified}/${s.quotesClaimed}, avg ${s.meanElapsedMs}ms, cost $${s.totalCostUsd.toFixed(4)}`);
console.log(`Report: ${join(out,'report.json')}`);
