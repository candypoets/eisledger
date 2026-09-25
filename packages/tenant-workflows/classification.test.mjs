import test from 'node:test';
import assert from 'node:assert/strict';
import {classifyDocument,digest} from './document_intake.mjs';
import {dateCandidates} from './document_dates.mjs';
function context(text,ask){return {case:{data:{company:{name:'Example SARL'},evidenceContext:[]}},
 evidence:[{id:'source',role:'document',text,source_hash:digest(text),text_hash:digest(text),provenance:{status:'processed',warnings:[],textKind:'embedded'}}],
 ask,read:async(_,fn)=>fn(),services:{archive:{verifySource:async()=>true}}};}
function answers(packet,overrides={}){
 const values={kind:'bank_statement',category:'bank_statements',scope:'tenant',companyRole:'account_holder',completeness:'single',documentDate:'NONE',accountingPeriod:'NONE',periodBasis:'NONE',...overrides};
 return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{choice:values[k],confidence:.85,probabilities:{[values[k]]:.85}}]))};
}
test('long statement is fully covered; conflicting document in the middle prevents admission',async()=>{
 const original='Bank statement Example SARL\n'+'transaction row\n'.repeat(1800);
 let chunks=new Map();
 const run=async text=>classifyDocument(context(text,async p=>{
  assert.ok(Buffer.byteLength(JSON.stringify(p))<=32000);
  if(p.state.fragment)chunks.set(p.state.fragment.index,p.state.source.text);
  return answers(p,p.state.source.text.includes('INVOICE EMBEDDED')?{kind:'invoice',companyRole:'buyer',category:'purchase_invoices'}:{});
 }));
 const good=await run(original);assert.equal(good.reason,null);assert.ok(good.classificationCoverage.chunks>1);
 assert.equal([...chunks.values()].join(''),original);
 const mixed=await run(original.slice(0,10000)+'INVOICE EMBEDDED'+original.slice(10000));
 assert.equal(mixed.reason,'document_boundary_or_completeness_requires_review');
});
test('date-heavy small statement is classified without inflated date questions',async()=>{
 let called=0;
 const result=await classifyDocument(context('Bank statement Example SARL\n'+'2025-01-01 payment\n'.repeat(100),async p=>{
  called++;assert.ok(Buffer.byteLength(JSON.stringify(p))<12000);
  if(p.questions.documentDate)assert.deepEqual(Object.keys(p.questions.documentDate.criteria),['NONE','AMBIGUOUS']);
  return answers(p);
 }));
 assert.equal(called,2);assert.equal(result.kind,'bank_statement');assert.equal(result.reason,null);assert.equal(result.fiscalYear,null);
});
test('ordinary invoice dates survive packet sizing and select the printed issue date',async()=>{
 const text='Invoice Example SARL\nInvoice Date 25 Apr 2023\nDue Date 30 Apr 2023\n'+
  'Description of the supplied service and the named customer. '.repeat(36);
 assert.deepEqual(dateCandidates({text,source_hash:'source',text_hash:'text'}).map(row=>row.value),
  ['2023-04-25','2023-04-30']);
 const ctx=context(text,async packet=>{
  const result=answers(packet,{kind:'invoice',companyRole:'seller',category:'sales_invoices',
    documentDate:'date_0',accountingPeriod:'date_0',periodBasis:'document_date'});
  for(const name of ['documentDate','accountingPeriod','periodBasis'])if(result.answers[name])
   result.answers[name]={choice:result.answers[name].choice,confidence:.95,
    probabilities:{[result.answers[name].choice]:.95}};
  if(packet.questions.kind)assert.ok(packet.questions.documentDate,'issue-date question was silently dropped');
  return result;
 });
 ctx.case.data.company.fiscalYearEnd={month:12,day:31};
 const classification=await classifyDocument(ctx);
 assert.equal(classification.documentDate.value,'2023-04-25');
 assert.equal(classification.fiscalYear,'2023');
 assert.equal(classification.reason,null);
});
test('routing accepts moderate certainty but retains uncertain and unrelated review',async()=>{
 for(const [probability,confidence,scope,expected] of [[.74,.69,'tenant',null],[.69,.9,'tenant','uncertain_classification'],[.9,.64,'tenant','uncertain_classification'],[.95,.95,'unrelated','tenant_relationship_requires_review']]){
  const result=await classifyDocument(context('Invoice Example SARL',async p=>{
   const r=answers(p,{kind:'invoice',companyRole:'seller',category:'sales_invoices',scope});
   if(r.answers.companyRole)r.answers.companyRole={choice:'seller',probabilities:{seller:probability},confidence};
   return r;
  }));assert.equal(result.reason,expected);
 }
});
test('company information has a distinct kind and archive category',async()=>{
 const result=await classifyDocument(context('Company profile Example SARL',async p=>{
  if(p.questions.kind)assert.ok(p.questions.kind.criteria.company_information);
  return answers(p,{kind:'company_information',companyRole:'other',category:'company_records'});
 }));assert.equal(result.kind,'company_information');assert.equal(result.category,'company_records');assert.equal(result.reason,null);
});
test('oversized source gets an explicit bounded-work finding without calling Jev',async()=>{
 const result=await classifyDocument(context('x'.repeat(260000),()=>{throw Error('Must not call');}));
 assert.equal(result.reason,'classification_text_budget_exceeded');assert.equal(result.classificationCoverage.processed,0);
});

test('supporting company records need tenant scope but no transaction role or precise folder choice',async()=>{
 const result=await classifyDocument(context('Opening balances for Example SARL',async p=>{
  const response=answers(p,{kind:'supporting',scope:'tenant',companyRole:'NONE',category:'company_records'});
  for(const k of ['companyRole','category'])if(response.answers[k]){response.answers[k].confidence=.3;response.answers[k].probabilities={NONE:.3,company_records:.3};}
  return response;
 }));
 assert.equal(result.reason,null);assert.equal(result.category,'company_records');
});
