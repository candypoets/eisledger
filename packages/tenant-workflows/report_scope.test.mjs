import test from 'node:test';
import assert from 'node:assert/strict';
import {resolveReportScope} from './report_scope.mjs';
const sources=[{id:'company',text:'Financial year: 1 January to 31 December 2025. VAT quarterly on invoices. Annual accounts with 2024 comparatives.'}];
const jev=answers=>({ask:async()=>({answers:Object.fromEntries(Object.entries(answers).map(([k,choice])=>[k,{choice}]))})});
test('annual company evidence produces current and comparative creation inputs',async()=>{
 const r=await resolveReportScope({kind:'year_end',message:'Prepare 2025 accounts',sources,jev:jev({period:'period_0',comparative:'period_1'})});
 assert.deepEqual(r.scopes,[{period_start:'2025-01-01',period_end:'2025-12-31',previous_period_start:'2024-01-01',previous_period_end:'2024-12-31'}]);
});
test('annual request with quarterly VAT creates four separate native scopes',async()=>{
 const r=await resolveReportScope({kind:'vat',message:'Prepare 2025 VAT',sources,jev:jev({period:'period_0',frequency:'quarterly',regime:'accrual'})});
 assert.equal(r.scopes.length,4);assert.equal(r.scopes[0].period_end,'2025-03-31');assert.equal(r.scopes[3].period_start,'2025-10-01');
});
test('missing frequency does not silently default',async()=>{
 const r=await resolveReportScope({kind:'vat',message:'2025',sources,jev:jev({period:'period_0',frequency:'NONE',regime:'accrual'})});
 assert.equal(r.reason,'filing_frequency_required');assert.equal(r.scopes,undefined);
});
test('conflicting evidence creates no report scopes',async()=>{
 const r=await resolveReportScope({kind:'year_end',message:'2025',sources,jev:jev({period:'AMBIGUOUS',comparative:'NONE'})});
 assert.equal(r.owner,'internal_review');assert.equal(r.scopes,undefined);
});
test('absent optional comparative does not block a certain current period',async()=>{
 const r=await resolveReportScope({kind:'year_end',message:'Financial year 2025',sources,jev:{ask:async()=>({answers:{period:{choice:'period_0',confidence:1},comparative:{choice:'NONE',confidence:.7}}})}});
 assert.equal(r.scopes[0].period_start,'2025-01-01');
});
test('a selected reporting year is retained without a numerical confidence gate',async()=>{
 const r=await resolveReportScope({kind:'year_end',message:'Prepare 2023 accounts; 2022 accounts establish opening balances',sources:[],company:{fiscalYearEnd:{day:31,month:12}},jev:{ask:async()=>({answers:{period:{choice:'period_0',confidence:.81},comparative:{choice:'NONE',confidence:.33}}})}});
 assert.equal(r.scopes[0].period_start,'2023-01-01');
});
test('unsupported VAT frequency has its own client blocker, not a period ambiguity',async()=>{
 const r=await resolveReportScope({kind:'vat',message:'2023',sources:[],jev:{ask:async()=>({answers:{period:{choice:'period_0',confidence:.96},frequency:{choice:'quarterly',confidence:.14},regime:{choice:'NONE',confidence:.46}}})}});
 assert.equal(r.reason,'filing_frequency_required');assert.equal(r.owner,'client');
});
test('unsupported sales VAT regime is reported separately from the selected period',async()=>{
 const r=await resolveReportScope({kind:'vat',message:'2023',sources:[],jev:jev({period:'period_0',frequency:'monthly',regime:'NONE'})});
 assert.equal(r.reason,'vat_accounting_regime_required');
});
