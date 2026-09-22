import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry,upsertEvent,defineEventCatalog,getEvent} from '../workflow-runtime/index.mjs';
import {invoiceClientRequest} from './accounting_events.mjs';

test('posting scope retains immutable earlier engagement and later restrictions across account runs',t=>{
 const root=mkdtempSync(join(tmpdir(),'invoice-scope-')),options={path:join(root,'registry.sqlite'),tenantId:'test',ledgerId:'test',companyId:1};let registry=new Registry(options);
 t.after(()=>{registry.close();rmSync(root,{recursive:true,force:true});});
 const catalog=defineEventCatalog({'email.received':{terminal:true}});
 const messages=[['onboard','Please take care of our bookkeeping. Do not send payments.'],['quarter','One document is missing; continue the rest.'],['restriction','Keep invoice INV-X in draft until I confirm.']];
 for(const [id,body] of messages)upsertEvent(registry,{id,kind:'email.received',content:{message:{subject:id,body}},tags:{run_id:id}},{catalog});
 const before=getEvent(registry,'onboard');registry.close();registry=new Registry(options);
 const request=invoiceClientRequest({registry,event:{rootId:'quarter'},services:{receivedHistory:[]}});
 assert.equal(request.currentMessage,messages[1][1]);
 assert.deepEqual(request.receivedHistory.map(m=>m.body),[messages[0][1],messages[2][1]]);
 assert.deepEqual(request.receivedHistory.map(m=>m.eventId),['onboard','restriction']);
 assert.deepEqual(getEvent(registry,'onboard'),before);
});
