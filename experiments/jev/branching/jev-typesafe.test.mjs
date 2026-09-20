import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,readFileSync,readdirSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {jevEvaluator,MODEL} from './jev-typesafe.mjs';
import {createJevEvaluator} from './jev_core.mjs';
import {PayrollMachine} from './machine.mjs';
import {jevEvaluator as defaultEvaluator} from './jev.mjs';

const packet={state:{document:'Synthetic evidence'},questions:{kind:{type:'choice',instructions:'Classify',criteria:{yes:'Supported',no:'Unsupported'}}}};
const answer={type:'choice',choice:'yes',probabilities:{yes:.9,no:.1},confidence:.8};
const response=()=>({model:MODEL,answers:{kind:answer},usage:{input_tokens:100,output_tokens:10}});
const json=(body,status=200,headers={})=>new Response(JSON.stringify(body),{status,headers:{'content-type':'application/json',...headers}});
test('stable entry point selects the native adapter',()=>assert.equal(defaultEvaluator,jevEvaluator));
function workspace(t){const out=mkdtempSync(join(tmpdir(),'jev-typesafe-'));t.after(()=>rmSync(out,{recursive:true,force:true}));return out;}
async function adapter(t,fetch,options={}){const out=workspace(t);return {out,...await jevEvaluator({out,apiKey:'offline-key',keyFile:null,fetch,...options})};}

test('native HTTP SDK preserves the old evaluator answer contract and records provenance',async t=>{
 const calls=[];
 const direct=await adapter(t,async(url,init)=>{calls.push({url,init});return json(response());});
 const legacy=createJevEvaluator({out:workspace(t),evaluate:async()=>({answers:{kind:answer},providerMetadata:{gateway:{cost:.000001}}})});
 assert.deepEqual(await direct.ask(packet,{node:'classify'}),await legacy.ask(packet,{node:'classify'}));
 assert.equal(calls.length,1);assert.equal(calls[0].url,'https://api.typesafe.ai/v1/systemone');
 assert.deepEqual(JSON.parse(calls[0].init.body),{...packet,model:MODEL});
 assert.equal(new Headers(calls[0].init.headers).get('authorization'),'Bearer offline-key');
 const saved=JSON.parse(readFileSync(join(direct.out,'0-response.json')));
 assert.equal(saved.model,MODEL);assert.equal(saved.usage.inputTokens,100);
 assert.equal(saved.providerMetadata.typesafe.confidence.kind,.8);
 assert.equal(saved.providerMetadata.gateway,undefined);
 assert.equal(direct.budget.reportedCost,null);assert.equal(direct.budget.reserved,direct.budget.newReserved);
 assert.ok(direct.budget.reserved>0);
 for(const file of readdirSync(direct.out))assert.ok(!readFileSync(join(direct.out,file),'utf8').includes('offline-key'));
});

test('Boolean and Score questions keep their caller-facing semantics',async t=>{
 const p={state:packet.state,questions:{urgent:{type:'boolean',instructions:'Urgent?',criteria:{true:'Yes',false:'No'}},severity:{type:'score',criteria:['Low','High']}}};
 const direct=await adapter(t,async(_,init)=>{
  assert.equal(JSON.parse(init.body).questions.urgent.type,'noul');
  return json({...response(),answers:{urgent:{type:'noul',noul:.75},severity:{type:'score',score:.6,probabilities:{0:.4,1:.6},confidence:.2,legend:{0:'Low',1:'High'}}}});
 });
 const result=await direct.ask(p,{node:'mixed'});
 assert.deepEqual(result.answers.urgent,{type:'boolean',probability:.75});assert.equal(result.answers.severity.score,.6);
 assert.equal(p.questions.urgent.type,'boolean');
});

test('only the audited retry loop dispatches; retry-after and failed reservations survive',async t=>{
 const bodies=[],waits=[];
 const direct=await adapter(t,async(_,init)=>{bodies.push(init.body);return bodies.length===1?json({error:'private diagnostic'},429,{'retry-after':'2'}):json(response());},{retryPolicy:{maxRetries:1},sleep:async ms=>waits.push(ms)});
 await direct.ask(packet,{node:'retry'});
 assert.equal(bodies.length,2);assert.equal(bodies[0],bodies[1]);assert.deepEqual(waits,[2000]);
 assert.equal(direct.budget.calls,2);assert.equal(direct.budget.retries,1);assert.equal(direct.budget.reserved,direct.budget.newReserved);
 assert.ok(!readFileSync(join(direct.out,'0-error.json'),'utf8').includes('private diagnostic'));
});

test('request cap prevents retry dispatch',async t=>{
 let calls=0;const direct=await adapter(t,async()=>{calls++;return json({},503);},{maxCalls:1,retryPolicy:{maxRetries:2},sleep:async()=>{}});
 await assert.rejects(direct.ask(packet,{node:'cap'}),/Budget reached/);assert.equal(calls,1);assert.equal(direct.budget.stopped,true);
});

test('cumulative spend reservation blocks dispatch and excessive usage stops the provider',async t=>{
 let calls=0;const capped=await adapter(t,async()=>{calls++;return json(response());},{priorReserved:.24999,maxTotalReserved:.25});
 await assert.rejects(capped.ask(packet,{node:'budget'}),/Budget reached/);assert.equal(calls,0);
 const excessive=await adapter(t,async()=>json({...response(),usage:{input_tokens:1000000,output_tokens:1}}));
 await assert.rejects(excessive.ask(packet,{node:'usage'}),/Jev stopped/);
 assert.equal(excessive.budget.stopped,true);assert.ok(excessive.budget.reserved>0);
});

for(const status of [400,401,402,403,404,422])test(`HTTP ${status} is not retried`,async t=>{
 let calls=0;const direct=await adapter(t,async()=>{calls++;return json({error:'secret'},status);},{retryPolicy:{maxRetries:2}});
 await assert.rejects(direct.ask(packet,{node:'error'}));assert.equal(calls,1);
 assert.equal(direct.budget.stopped,[401,402,403,404].includes(status));
});

test('undefined input is rejected before dispatch or budget reservation',async t=>{
 let calls=0;const direct=await adapter(t,async()=>{calls++;return json(response());});
 await assert.rejects(direct.ask({...packet,state:{missing:undefined}},{node:'invalid'}),/JSON-compatible/);
 assert.equal(calls,0);assert.equal(direct.budget.reserved,0);
});

for(const fault of ['unknown_choice','missing_answer','missing_usage','invalid_probability','wrong_model'])test(`rejects ${fault} without releasing reservations`,async t=>{
 const body=structuredClone(response());
 if(fault==='unknown_choice')body.answers.kind.choice='invented';
 if(fault==='missing_answer')delete body.answers.kind;
 if(fault==='missing_usage')delete body.usage;
 if(fault==='invalid_probability')body.answers.kind.probabilities.yes=2;
 if(fault==='wrong_model')body.model='unexpected';
 const direct=await adapter(t,async()=>json(body));
 await assert.rejects(direct.ask(packet,{node:'invalid'}),{name:'JevDecisionError'});
 assert.equal(direct.budget.calls,1);assert.ok(direct.budget.reserved>0);
});

test('deadline aborts transport and retains its ambiguous reservation',async t=>{
 const direct=await adapter(t,async(_,init)=>new Promise((_,reject)=>{
  const timer=setTimeout(()=>reject(Error('test transport did not abort')),1000);
  init.signal.addEventListener('abort',()=>{clearTimeout(timer);reject(init.signal.reason);},{once:true});
 }),{retryPolicy:{baseTimeoutMs:20,maxTimeoutMs:20}});
 await assert.rejects(direct.ask(packet,{node:'timeout'}),{name:'JevDecisionError'});
 assert.equal(JSON.parse(readFileSync(join(direct.out,'0-error.json'))).deadlineReached,true);
 assert.ok(direct.budget.reserved>0);
});

test('the unchanged PayrollMachine consumes native decisions and retains handoffs',async t=>{
 const direct=await adapter(t,async(_,init)=>{
  const request=JSON.parse(init.body),answers=Object.fromEntries(Object.entries(request.questions).map(([id,q])=>[id,{type:'choice',choice:'other',confidence:1,probabilities:Object.fromEntries(Object.keys(q.criteria).map(k=>[k,k==='other'?1:0]))}]));
  return json({...response(),answers});
 });
 const machine=new PayrollMachine({tenant:'synthetic',companyId:1,documents:[{id:'doc',text:'unrelated synthetic document',sourceSha256:'synthetic-source',textSha256:'synthetic-text',sourcePath:'inbox/synthetic.txt'}],metadata:{},context:{tenant:'synthetic',audit:[]},evaluate:direct.ask});
 await machine.classify();assert.equal(machine.state.trace.length,1);assert.equal(machine.state.handoffs[0].reason,'other');assert.equal(machine.state.stopped,undefined);
});

test('private TypeSafe key files are accepted and public files rejected',async t=>{
 const out=workspace(t),keyFile=join(out,'key');writeFileSync(keyFile,'test-key',{mode:0o600});
 await jevEvaluator({out,apiKey:null,keyFile,fetch:async()=>json(response())});
 const bad=join(out,'public');writeFileSync(bad,'test-key',{mode:0o644});
 await assert.rejects(jevEvaluator({out,apiKey:null,keyFile:bad}),/Private TypeSafe key/);
 await assert.rejects(jevEvaluator({out,apiKey:null,keyFile:null}),/Configure TYPESAFE/);
});
