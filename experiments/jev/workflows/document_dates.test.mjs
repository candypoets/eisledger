import test from 'node:test';
import assert from 'node:assert/strict';
import {dateCandidates,resolveDating} from '../../../packages/tenant-workflows/document_dates.mjs';
const source=text=>({text,source_hash:'original',text_hash:'ocr'});
const company={fiscalYearEnd:{month:12,day:31}};
function resolve(text,pick,context=company){const candidates=dateCandidates(source(text));return resolveDating({candidates,company:context,selected:pick(candidates)});}
test('letter issue date remains distinct from prior payroll period; exact UTF8 occurrence retained',()=>{
 const text='Référence: Letter issued 2026-02-15 regarding payroll December 2025.';
 const r=resolve(text,c=>({documentDate:c.find(x=>x.kind==='date').id,accountingPeriod:c.find(x=>x.kind==='month').id,periodBasis:'reporting_period'}));
 assert.equal(r.fiscalYear,'2025');assert.equal(r.period,'2025-12');assert.equal(r.documentDate.value,'2026-02-15');
 assert.equal(Buffer.from(text).subarray(r.periodEvidence.startByte,r.periodEvidence.endByte).toString(),r.periodEvidence.text);
});
test('profit allocation uses explicitly selected fiscal year, never meeting date',()=>{
 const r=resolve('Meeting 2026-06-15: allocation of financial year 2025 profits.',c=>({documentDate:c[0].id,accountingPeriod:c.find(x=>x.kind==='year').id,periodBasis:'fiscal_year'}),{});
 assert.equal(r.fiscalYear,'2025');assert.equal(r.period,'annual');
});
test('ordinary invoice date maps to established calendar fiscal year',()=>{
 const r=resolve('Invoice date 15.09.2026',c=>({documentDate:c[0].id,accountingPeriod:c[0].id,periodBasis:'document_date'}));
 assert.equal(r.fiscalYear,'2026');assert.equal(r.documentDate.value,'2026-09-15');
});
test('unknown fiscal configuration and ambiguous/missing periods remain undated',()=>{
 for(const selected of [{accountingPeriod:'AMBIGUOUS'},{accountingPeriod:'NONE'},{}])assert.equal(resolveDating({company,candidates:dateCandidates(source('2025 2026')),selected}).fiscalYear,null);
 assert.equal(resolve('Invoice 2026-09-15',c=>({documentDate:c[0].id,accountingPeriod:c[0].id,periodBasis:'document_date'}),{}).fiscalYear,null);
 assert.deepEqual(dateCandidates(source('Impossible 2025-02-30 and 31.02.2025')),[]);
});
test('irregular fiscal year uses supplied native period bounds; overlaps remain unresolved',()=>{
 const context={fiscalPeriods:[{label:'2026',dateFrom:'2025-07-01',dateTo:'2026-06-30'}]};
 const pick=c=>({documentDate:c[0].id,accountingPeriod:c[0].id,periodBasis:'document_date'});
 assert.equal(resolve('Invoice 2025-09-15',pick,context).fiscalYear,'2026');
 assert.equal(resolve('Invoice 2025-09-15',pick,{fiscalPeriods:[...context.fiscalPeriods,...context.fiscalPeriods]}).fiscalYear,null);
});
