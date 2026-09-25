import test from 'node:test';
import assert from 'node:assert/strict';
import {validateBankRelationship} from './bank_relationship_interpreter.mjs';
const input={hints:[{eventId:'current-hint'}]};
test('confirmed relationship requires existing supporting hint IDs',()=>{
 const valid={decision:'confirmed',hint_ids:['current-hint'],rationale:'Client explicitly links this account to the company.'};
 assert.deepEqual(validateBankRelationship(valid,input),valid);
 for(const hint_ids of [[],['invented'],['current-hint','current-hint']])
  assert.throws(()=>validateBankRelationship({...valid,hint_ids},input));
});
test('unresolved relationship can abstain without supporting hints',()=>{
 assert.equal(validateBankRelationship({decision:'unresolved',hint_ids:[],rationale:'No applicable account clarification.'},input).decision,'unresolved');
});
