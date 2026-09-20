import test from 'node:test';import assert from 'node:assert/strict';import {candidateCode} from './account_creation.mjs';
test('new account namespace is derived from arbitrary chart prefixes, with collisions avoided',()=>{
 assert.equal(candidateCode('748',['748100','748200']),'748000');assert.equal(candidateCode('748',['748000','748001','748100']),'748002');assert.equal(candidateCode('X',[]),null);
});
