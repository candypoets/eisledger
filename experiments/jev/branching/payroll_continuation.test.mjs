import test from 'node:test';import assert from 'node:assert/strict';
import {periodInputs} from './payroll_continuation.mjs';
const field={lu_contract_scheduled_hours:{type:'float',help:'Leave at zero to derive the period hours from the contract calendar.'}};
const state={facts:Object.fromEntries(Object.entries({period_start:'2024-03-01',period_end:'2024-03-31',period_paid:'86.50',period_theoretical:'172.00'}).map(([k,value])=>[k,{usable:true,value,source:{doc:'unrelated-synthetic-source'}}]))};
test('period mapping preserves arbitrary source literals and delegates calendar math',()=>{
 const r=periodInputs(state,field);assert.equal(r.values.lu_paid_hours,'86.50');assert.equal(r.values.lu_theoretical_hours,'172.00');assert.equal(r.dateFrom,'2024-03-01');assert.equal(r.scheduled.owner,'odoo');assert.ok(!Object.hasOwn(r.values,'lu_contract_scheduled_hours'));
});
test('unsupported/conflicting required source input cannot silently fall back to fixture value',()=>{
 const altered=structuredClone(state);altered.facts.period_paid.usable=false;assert.equal(periodInputs(altered,field).status,'unresolved');assert.equal(periodInputs(state,{}).status,'unresolved');
});
