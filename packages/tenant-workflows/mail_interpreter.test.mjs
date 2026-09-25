import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {createMailInterpreter,validateMailInterpretation} from './mail_interpreter.mjs';

test('mail interpretation requires exact source quotations and one bounded call',async t=>{
 const out=mkdtempSync(join(tmpdir(),'mail-interpreter-test-'));
 t.after(()=>rmSync(out,{recursive:true,force:true}));
 const message={subject:'Invoice 17',body:'The transfer paid invoice 17.',attachments:[]};
 const result={goal:null,hints:[{kind:'bank',text:'Transfer paid invoice 17',quote:'The transfer paid invoice 17.'}]};
 const interpret=createMailInterpreter({out,execute:async()=>result});
 assert.deepEqual(await interpret(message),result);
 await assert.rejects(()=>interpret(message),/budget/);
 assert.throws(()=>validateMailInterpretation({goal:null,hints:[{kind:'bank',text:'Paid',quote:'A different payment'}]},message),/source-bound/);
 assert.throws(()=>validateMailInterpretation({goal:null,hints:[{kind:'invoice',text:'Paid',quote:'The transfer paid invoice 17.'},{kind:'bogus',text:'Paid',quote:'Invoice 17'}]},message),/source-bound/);
});

test('mail interpretation retries a noncontiguous source quote once',async t=>{
 const out=mkdtempSync(join(tmpdir(),'mail-interpreter-retry-'));
 t.after(()=>rmSync(out,{recursive:true,force:true}));
 const message={subject:'2023 accounts',body:'Please review the 2023 accounts. Please confirm the remaining gaps.',attachments:[]};
 const attempts=[];
 const interpret=createMailInterpreter({out,execute:async({attempt,prompt})=>{
  attempts.push(attempt);
  if(attempt===0)return {goal:{text:'Review and confirm gaps',quote:'Please review the 2023 accounts. ... Please confirm the remaining gaps.'},hints:[]};
  assert.match(prompt,/exact contiguous quotes/);
  return {goal:{text:'Confirm the remaining gaps',quote:'Please confirm the remaining gaps.'},hints:[]};
 }});
 assert.equal((await interpret(message)).goal.text,'Confirm the remaining gaps');
 assert.deepEqual(attempts,[0,1]);
});

test('an explicit client company identity becomes a company hint even when the generic hint list is empty',()=>{
 const message={subject:'Bookkeeping',body:'Company: Example Trading SARL\nPlease record my invoices.'};
 const result=validateMailInterpretation({goal:{text:'Record invoices',quote:'Please record my invoices.'},company_identity:{text:'The client company is Example Trading SARL.',quote:'Company: Example Trading SARL'},hints:[]},message);
 assert.equal(result.hints.length,1);assert.equal(result.hints[0].kind,'company');assert.equal(result.hints[0].quote,'Company: Example Trading SARL');
});
