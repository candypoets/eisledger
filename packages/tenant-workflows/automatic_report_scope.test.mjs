import test from 'node:test';
import assert from 'node:assert/strict';
import {fiscalPeriodFor,automaticReportScopes} from './automatic_report_scope.mjs';
const fixture=(overrides={})=>{
 const company={name:'Example',fiscalyear_last_day:31,fiscalyear_last_month:'12',l10n_lu_vat_filing_regime:'quarterly',...overrides.company};
 const calls=[];
 const rpc=async(model,method,args)=>{
  calls.push([model,method,args]);
  if(model==='res.company'&&method==='fields_get')return Object.fromEntries(Object.keys(company).map(k=>[k,{}]));
  if(model==='res.company'&&method==='read')return [company];
  if(model==='account.move')return overrides.rows??[{date:'2026-03-01'},{date:'2026-05-15'}];
  if(model==='lu.annual.accounts')return overrides.annual??[];
  if(method==='default_get')return {accounting_regime:'accrual'};
  if(model==='lu.vat.declaration')return overrides.vat??[];
  throw Error('Unexpected RPC');
 };
 return {rpc,calls,companyId:1};
};
test('native fiscal boundaries determine noncalendar years and leap-year ends',()=>{
 assert.deepEqual(fiscalPeriodFor('2026-07-01',{fiscalyear_last_month:6,fiscalyear_last_day:30}),{period_start:'2026-07-01',period_end:'2027-06-30'});
 assert.deepEqual(fiscalPeriodFor('2024-02-29',{fiscalyear_last_month:2,fiscalyear_last_day:31}),{period_start:'2023-03-01',period_end:'2024-02-29'});
 assert.throws(()=>fiscalPeriodFor('2026-02-30',{fiscalyear_last_month:12,fiscalyear_last_day:31}));
});
test('automatic annual drafts cover recorded years including the unfinished year',async()=>{
 const r=await automaticReportScopes({...fixture({rows:[{date:'2025-12-01'},{date:'2026-05-15'}]}),kind:'year_end'});
 assert.deepEqual(r.scopes,[{period_start:'2025-01-01',period_end:'2025-12-31'},{period_start:'2026-01-01',period_end:'2026-12-31'}]);
});
test('established exceptional native annual periods take precedence over regular boundaries',async()=>{
 const r=await automaticReportScopes({...fixture({rows:[{date:'2026-03-01'}],annual:[{period_start:'2025-07-01',period_end:'2026-06-30'}]}),kind:'year_end'});
 assert.equal(r.scopes[0].period_start,'2025-07-01');
});
test('empty books schedule no invented reporting year',async()=>{
 const f=fixture({rows:[]});const r=await automaticReportScopes({...f,kind:'year_end'});
 assert.deepEqual(r.scopes,[]);assert.equal(r.reason,'no_posted_activity');
 assert.equal(f.calls.some(([m])=>m==='lu.annual.accounts'),false);
});
test('VAT uses native frequency and default regime, retaining an existing cash regime',async()=>{
 const r=await automaticReportScopes({...fixture({vat:[{period_start:'2026-01-01',period_end:'2026-03-31',filing_frequency:'quarterly',accounting_regime:'cash'}]}),kind:'vat'});
 assert.deepEqual(r.scopes,[{period_start:'2026-01-01',period_end:'2026-03-31',filing_frequency:'quarterly',accounting_regime:'cash'},{period_start:'2026-04-01',period_end:'2026-06-30',filing_frequency:'quarterly',accounting_regime:'accrual'}]);
});
test('unknown frequency, unsupported annual-only VAT and conflicting native regimes remain precise blockers',async()=>{
 assert.equal((await automaticReportScopes({...fixture({company:{l10n_lu_vat_filing_regime:'unknown'}}),kind:'vat'})).reason,'filing_frequency_required');
 assert.equal((await automaticReportScopes({...fixture({company:{l10n_lu_vat_filing_regime:'annual_only'}}),kind:'vat'})).owner,'internal_workflow');
 const r=await automaticReportScopes({...fixture({vat:[{period_start:'2026-01-01',period_end:'2026-03-31',filing_frequency:'monthly',accounting_regime:'cash'}]}),kind:'vat'});
 assert.equal(r.reason,'vat_filing_configuration_conflict');
});
