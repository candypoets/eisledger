import test from 'node:test';import assert from 'node:assert/strict';
import {POS_ROUTES,routePosDecision} from './pos_routes.mjs';
import {posFlow} from './pos.mjs';
const document={id:'original',text:'Source evidence',sourceSha256:'hash',textSha256:'text'};
test('all route contracts declare dependencies and unsupported executors stay explicit',()=>{
 for(const branch of Object.keys(POS_ROUTES)){
  const r=routePosDecision({answers:{branch:{choice:branch},evidence:{choice:'original'}},documents:[document]});
  assert.equal(r.branch,branch);assert.ok(Array.isArray(r.requires));assert.equal(r.executionAvailable,Boolean(POS_ROUTES[branch].executor));
  if(!r.executionAvailable)assert.ok(r.reason.endsWith('_execution_not_implemented'));
 }
});
test('unresolved evidence never unlocks a route; invented IDs fail',()=>{
 const r=routePosDecision({answers:{branch:{choice:'sale'},evidence:{choice:'NONE'}},documents:[document]});assert.equal(r.executionAvailable,false);assert.equal(r.branch,null);
 assert.throws(()=>routePosDecision({answers:{branch:{choice:'sale'},evidence:{choice:'invented'}},documents:[document]}),/Invalid POS/);
});
test('each exceptional branch is blocked before any sale or payment write',async()=>{
 for(const branch of Object.keys(POS_ROUTES).filter(k=>k!=='sale')){
  const calls=[];const r=await posFlow({documents:[document],companyId:1,rpc:async(m,method)=>{calls.push([m,method]);assert.equal(method,'read');return [{name:'Synthetic company'}];},jev:{ask:async()=>({answers:{branch:{choice:branch},evidence:{choice:'original'}}})},save:()=>{}});
  assert.equal(r.route.branch,branch);assert.deepEqual(calls,[['res.company','read']]);assert.notEqual(r.status,'posted_verified');
 }
});
