import test from 'node:test';import assert from 'node:assert/strict';import {numericInput} from './values.mjs';
test('ORM numeric transport preserves value and rejects precision loss instead of rounding',()=>{
 assert.equal(numericInput('086.50'),86.5);assert.equal(numericInput('-29.00'),-29);assert.throws(()=>numericInput('9007199254740993'),/precision/);assert.equal(numericInput('12,50'),12.5);assert.throws(()=>numericInput('12,500'),/representation/);
});
test('explicit dates normalize without filling missing parts or rolling invalid days',async()=>{
 const {dateInput}=await import('./values.mjs');
 assert.equal(dateInput('2024-2-29'),'2024-02-29');assert.equal(dateInput('2023-2-29'),null);assert.equal(dateInput('2026-04-31'),null);assert.equal(dateInput('2026-04'),null);assert.equal(dateInput('4/5/2026'),null);
});
