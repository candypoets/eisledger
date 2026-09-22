import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {emailReceived,accountingRequested} from './mail_events.mjs';
for(const [choice,probability,expected] of [['ordinary',.99,false],['correction',.99,true],['ordinary',.6,null]])test(`ambiguous mail correction routing: ${choice} ${probability}`,async t=>{
 const workspace=mkdtempSync(join(tmpdir(),'mail-intent-'));t.after(()=>rmSync(workspace,{recursive:true,force:true}));const emitted=[];let finalized=false,focused=0;
 await emailReceived({event:{id:'mail-1',caseId:'mail',content:{company:{name:'Tenant'},message:{subject:'Quarterly records',body:'Here are January to March invoices and bank records. Please bring our books up to date.',attachments:[{filename:'invoice.pdf'}]},documents:[]}},services:{workspace},ask:async(packet,{node})=>{
  if(node==='mail.routing.v1')return {answers:Object.fromEntries(Object.keys(packet.questions).map(k=>[k,{probability:k==='correctExistingRecords'?.19:k==='accountingWork'?.99:.01}]))};
  assert.equal(node,'mail.correction_intent.v1');focused++;return {answers:{intent:{choice,confidence:probability,probabilities:{[choice]:probability}}}};
 },enqueue:(kind,content)=>emitted.push({kind,content}),finalize:()=>{finalized=true;}});
 assert.equal(focused,1);assert.ok(finalized);assert.equal(emitted.find(e=>e.kind==='email.accounting_requested').content.decisions.correctExistingRecords,expected);
});
