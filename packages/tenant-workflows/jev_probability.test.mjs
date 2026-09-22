import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {jevEvaluator,MODEL} from './jev.mjs';
for(const [sum,accepted] of [[.99,true],[1.01,true],[.98,false],[1.02,false]])test(`rounded probability sum ${sum} retains strict boundary`,async t=>{
 const out=mkdtempSync(join(tmpdir(),'jev-rounding-'));t.after(()=>rmSync(out,{recursive:true,force:true}));
 const packet={state:{},questions:{kind:{type:'choice',instructions:'Classify',criteria:{yes:'Supported',no:'Unsupported'}}}};
 const answers={kind:{type:'choice',choice:'yes',confidence:.9,probabilities:{yes:sum-.1,no:.1}}};
 const direct=await jevEvaluator({out,apiKey:'offline-key',keyFile:null,fetch:async()=>new Response(JSON.stringify({model:MODEL,answers,usage:{input_tokens:100,output_tokens:10}}),{headers:{'content-type':'application/json'}})});
 if(accepted)assert.deepEqual((await direct.ask(packet,{node:'rounding'})).answers,answers);
 else await assert.rejects(direct.ask(packet,{node:'rounding'}),{name:'JevDecisionError'});
});
