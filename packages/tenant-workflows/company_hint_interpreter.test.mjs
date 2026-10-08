import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {createCompanyHintInterpreter} from './company_hint_interpreter.mjs';
import {createCompanyResearch} from './company_research_client.mjs';

test('company search interpretation accepts normalized names without an exact-substring gate',async t=>{
 const out=mkdtempSync(join(tmpdir(),'company-hint-test-'));
 t.after(()=>rmSync(out,{recursive:true,force:true}));
 const hint={kind:'company',quote:'EXAMPLECO S.à r.l.-S (B999532) is our company.'};
 const interpret=createCompanyHintInterpreter({out,execute:async()=>({name:'EXAMPLECO S.à r.l.-S',rcs:'B999532',rationale:'Both stated'})});
 assert.equal((await interpret(hint)).rcs,'B999532');
 const normalized=createCompanyHintInterpreter({out,execute:async()=>({name:'GrandRoute Motors S.à r.l.',rcs:null,rationale:'Normalized company search name'})});
 assert.equal((await normalized({kind:'company',quote:'for GrandRoute Motors',text:'GrandRoute Motors S.à r.l.'})).name,'GrandRoute Motors S.à r.l.');
});

test('company research client URL encodes the source name against a fixed service',async()=>{
 let called;
 const client=createCompanyResearch({baseUrl:'http://company-research:8080',fetchImpl:async url=>{
  called=String(url);return {ok:true,json:async()=>({results:[]})};}});
 await client.searchName('ACME & Sons');
 assert.match(called,/name=ACME%20%26%20Sons/);
 assert.ok(called.startsWith('http://company-research:8080/v1/company-research/search?'));
});
