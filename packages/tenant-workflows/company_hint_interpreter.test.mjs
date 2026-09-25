import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {createCompanyHintInterpreter,validateCompanyHint} from './company_hint_interpreter.mjs';
import {createCompanyResearch} from './company_research_client.mjs';

test('company identity extraction stays inside the quoted source',async t=>{
 const out=mkdtempSync(join(tmpdir(),'company-hint-test-'));
 t.after(()=>rmSync(out,{recursive:true,force:true}));
 const hint={kind:'company',quote:'EXAMPLECO S.à r.l.-S (B999532) is our company.'};
 const interpret=createCompanyHintInterpreter({out,execute:async()=>({name:'EXAMPLECO S.à r.l.-S',rcs:'B999532',rationale:'Both stated'})});
 assert.equal((await interpret(hint)).rcs,'B999532');
 assert.equal(validateCompanyHint({name:'Exampleco S.AR.L.-S',rcs:null,rationale:'Source name'},
  'EXAMPLECO S.AR.L.-S').name,'EXAMPLECO S.AR.L.-S');
 assert.throws(()=>validateCompanyHint({name:'Another company',rcs:null,rationale:'Guess'},hint.quote),/source-bound/);
});

test('company research client URL encodes the source name against a fixed service',async()=>{
 let called;
 const client=createCompanyResearch({baseUrl:'http://company-research:8080',fetchImpl:async url=>{
  called=String(url);return {ok:true,json:async()=>({results:[]})};}});
 await client.searchName('ACME & Sons');
 assert.match(called,/name=ACME%20%26%20Sons/);
 assert.ok(called.startsWith('http://company-research:8080/v1/company-research/search?'));
});
