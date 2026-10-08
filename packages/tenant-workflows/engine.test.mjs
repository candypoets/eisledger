import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync, mkdirSync, writeFileSync, rmSync, readFileSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry, upsertEvent, replayEvent, getEvent, listEvents} from '../workflow-runtime/index.mjs';
import {runTenantJob} from './engine.mjs';

function fixture(t) {
  const root = mkdtempSync(join(tmpdir(), 'tenant-workflow-'));
  const workspace = join(root, 'workspace'), jobPath = join(root, 'job.json');
  mkdirSync(workspace);
  const registry = new Registry({path: join(workspace, 'internal/workflows/registry.sqlite'), tenantId: 'tenant', ledgerId: 'fake-ledger', companyId: 1});
  const job = {id: 'job', tenant: {id: 'tenant'}, message: {external_message_id: '<one@synthetic.invalid>',
    subject: 'Question', body: 'What is still needed?', attachments: []}};
  writeFileSync(jobPath, JSON.stringify(job));
  writeFileSync(join(root, 'document-extraction.json'), JSON.stringify({version: 2, attachments: []}));
  t.after(() => {registry.close(); rmSync(root, {recursive: true, force: true});});
  return {registry, jobPath, workspace, company: {name: 'Example'}, job};
}
function judge(values) {
  return async packet => ({answers: Object.fromEntries(Object.keys(packet.questions).map(key => [key, {probability: values[key] ? 1 : 0}]))});
}

test('hybrid delegation settles without a recovery or correspondence model',async t=>{
 const f=fixture(t);
 const goal={text:'Answer the accounting question',quote:'What is still needed?'};
 const result=await runTenantJob({...f,operatorPlan:{goal,hints:[],document_hashes:[]},
  finalizeCorrespondence:false,ask:judge({accountingQuestion:true}),
  interpretMail:async()=>({goal,hints:[]}),
  draftReply:()=>{throw Error('A batch must not launch a drafting model');}});
 assert.equal(result.execution.complete,true);
 assert.equal(result.execution.correspondence,null);
 assert.deepEqual(result.snapshot.mailInterpretation.goal,goal);
 assert.equal(listEvents(f.registry,{kind:'accounting.recovery_requested'}).length,0);
 assert.equal(listEvents(f.registry,{kind:'correspondence.drafted'}).length,0);
});

test('mail routing persists and unchanged replay avoids another decision', async t => {
  const f = fixture(t);
  const first = await runTenantJob({...f, ask: judge({accountingQuestion: true})});
  assert.equal(first.snapshot.routing.route, 'accounting');
  assert.deepEqual(first.snapshot.clientRequests, []);
  assert.ok(first.snapshot.internalBlockers.some(item => item.reason === 'tenant_odoo_connection_unavailable'));
  const second = await runTenantJob({...f, ask: () => {throw Error('Do not reroute unchanged message');}});
  assert.equal(second.snapshot.mailCaseId, first.snapshot.mailCaseId);
  assert.equal(second.snapshot.routing.route, 'accounting');
});

test('correspondence sees client-owned requests from earlier parked work and omits resolved ones', async t => {
  const f = fixture(t);
  f.registry.createCase({caseId: 'older-transaction', workflow: 'accounting-invoice', version: '1', data: {sourceIds: ['legacy']}});
  // A parked invoice waiting on a client document: replayable with a client request.
  await upsertEvent(f.registry, {id: 'older-transaction', kind: 'invoice.reconciliation', caseId: 'older-transaction',
    content: {moveId: 7, documentId: 'legacy'}, dependencies: ['document.classified']},
    {actor: 'test', projected: {bucket: 'replayable', reason: 'missing_invoice',
      detail: {owner: 'client', request: 'Please send invoice INV-7.'}}});
  let result = await runTenantJob({...f, ask: judge({accountingQuestion: true})});
  assert.equal(result.snapshot.clientRequests.length, 1);
  assert.equal(result.snapshot.clientRequests[0].caseId, 'older-transaction');
  // Replay runs the same immutable envelope against current information; it
  // can no longer wait on the client and the request leaves the snapshot.
  replayEvent(f.registry, 'older-transaction', {actor: 'operator:test', reason: 'Client confirmed nothing is coming'});
  result = await runTenantJob({...f, ask: judge({})});
  assert.deepEqual(result.snapshot.clientRequests, []);
});

test('spam is suppressed; ambiguous mail and provider failures still get a correspondence snapshot', async t => {
  const spam = fixture(t);
  const result = await runTenantJob({...spam, ask: judge({spam: true})});
  assert.equal(result.snapshot.delivery, 'suppress_spam');
  const ambiguous = fixture(t);
  const uncertain = await runTenantJob({...ambiguous, ask: async packet => ({answers: Object.fromEntries(Object.keys(packet.questions).map(key => [key, {probability: .5}]))})});
  assert.equal(uncertain.snapshot.delivery, 'reply');
  assert.equal(uncertain.snapshot.routing.route, 'needs_review');
  const failed = fixture(t);
  const failure = await runTenantJob({...failed, ask: () => {throw Error('Provider unavailable');}});
  assert.equal(failure.snapshot.delivery, 'reply');
  assert.deepEqual(failure.snapshot.clientRequests, []);
  assert.ok(failure.snapshot.internalBlockers.some(item => item.status === 'failed'));
});

test('a repaired extraction manifest clears its earlier import blocker', async t => {
  const f = fixture(t);
  const manifest = join(f.jobPath, '..', 'document-extraction.json');
  writeFileSync(manifest, JSON.stringify({version: 999, attachments: []}));
  let result = await runTenantJob({...f, ask: judge({accountingQuestion: true})});
  assert.ok(result.snapshot.internalBlockers.some(item => item.reason === 'evidence_import_failed'));
  writeFileSync(manifest, JSON.stringify({version: 2, attachments: []}));
  result = await runTenantJob({...f, ask: judge({accountingQuestion: true})});
  assert.ok(!result.snapshot.internalBlockers.some(item => item.reason === 'evidence_import_failed'));
});


test('a repaired manifest adds documents without rewriting its routed email', async t => {
  const f = fixture(t);
  const {digest} = await import('./document_intake.mjs');
  const sourcePath = 'inbox/source.pdf', text = 'Synthetic invoice source';
  mkdirSync(join(f.workspace, 'inbox'));
  writeFileSync(join(f.workspace, sourcePath), text);
  f.job.message.attachments = [{filename: 'source.pdf', stored_path: sourcePath, sha256: digest(text), size: Buffer.byteLength(text), content_type: 'application/pdf'}];
  writeFileSync(f.jobPath, JSON.stringify(f.job));
  const manifest = join(f.jobPath, '..', 'document-extraction.json');
  writeFileSync(manifest, JSON.stringify({version: 999, attachments: []}));
  const first = await runTenantJob({...f, ask: judge({accountingWork: true})});
  const original = getEvent(f.registry, first.snapshot.mailCaseId);
  mkdirSync(join(f.jobPath, '..', 'document-extraction'));
  const textPath = join(f.jobPath, '..', 'document-extraction/source.txt');
  writeFileSync(textPath, text);
  writeFileSync(manifest, JSON.stringify({version: 2, attachments: [{source_path: sourcePath, sha256: digest(text), status: 'processed', detected_content_type: 'application/pdf', warnings: [], page_count: 1, embedded_text_path: textPath, ocr_text_paths: [], page_images: [], visual_review_status: 'not_reviewed'}]}));
  await runTenantJob({...f, ask: () => {throw Error('classification unavailable');}});
  assert.deepEqual(getEvent(f.registry, original.id).content, original.content);
  const documents = listEvents(f.registry, {kind: 'document.received'});
  assert.equal(documents.length, 1);
  assert.equal(documents[0].parentId, original.id);
  writeFileSync(textPath, text + '\nCorrected OCR extraction');
  await runTenantJob({...f, ask: () => {throw Error('classification unavailable');}});
  assert.equal(listEvents(f.registry, {kind: 'document.received'}).length, 2);
  assert.deepEqual(getEvent(f.registry, original.id).content, original.content);
});

test('received email and unsent reply are downloadable immutable correspondence artifacts',async t=>{
 const f=fixture(t);let calls=0;
 const options={...f,ask:judge({}),draftReply:async()=>{calls++;return {outcome:'drafted',subject:'Response',body:'Received your message.',addressed_requests:[]};}};
 await runTenantJob(options);
 const inbound=listEvents(f.registry,{kind:'email.routed'})[0].content.archive;
 const draft=listEvents(f.registry,{kind:'correspondence.drafted'})[0].content.archive;
 assert.match(inbound.path,/^archive\/correspondence\//);assert.match(readFileSync(join(f.workspace,inbound.path),'utf8'),/What is still needed/);
 assert.match(readFileSync(join(f.workspace,draft.path),'utf8'),/Draft correspondence — not sent/);
 await runTenantJob(options);assert.equal(calls,1);
 assert.deepEqual(listEvents(f.registry,{kind:'correspondence.drafted'})[0].content.archive,draft);
});

test('routed mail persists a source-bound goal and typed hints before final correspondence',async t=>{
 const f=fixture(t);
 f.job.message.subject='EXAMPLECO 2023 accounts';
 f.job.message.body='Please review our 2023 accounting. EXAMPLECO S.à r.l.-S is the company. The transfer paid invoice 17.';
 writeFileSync(f.jobPath,JSON.stringify(f.job));
 let calls=0;
 const interpretation={goal:{text:'Review the 2023 accounting',quote:'Please review our 2023 accounting'},hints:[
  {kind:'company',text:'The company is EXAMPLECO S.à r.l.-S',quote:'EXAMPLECO S.à r.l.-S is the company'},
  {kind:'bank',text:'A transfer paid invoice 17',quote:'The transfer paid invoice 17'}]};
 const odoo={id:1,name:'Company name pending verification',company_registry:false},writes=[];
 const rpc=async(model,method,args)=>{
  if(model==='res.company'&&method==='read')return [{...odoo}];
  if(model==='res.company'&&method==='write'){Object.assign(odoo,args[1]);writes.push(args[1]);return true;}
  throw Error(`Unexpected RPC: ${model}.${method}`);
 };
 const result=await runTenantJob({...f,ask:judge({accountingWork:true}),rpc,interpretMail:async()=>{calls++;return interpretation;},
  resolveCompanyHint:async()=>({name:'EXAMPLECO S.à r.l.-S',rcs:null,rationale:'Exact source name'}),
  companyResearch:{searchName:async name=>({results:name==='EXAMPLECO'?[{rcs_number:'B999532',legal_name:'EXAMPLECO S.AR.L.-S',published_names:['EXAMPLECO S.AR.L.-S']}]:[],matching:'name search'}),
   profile:async()=>({rcs_number:'B999532',legal_name:'EXAMPLECO S.AR.L.-S',identity_filing_id:'filing-1',identity_deposited_at:'2025-01-01',published_names:['EXAMPLECO S.AR.L.-S']}),
   filing:async()=>({filing_id:'filing-1',rcs_number:'B999532',legal_name:'EXAMPLECO S.AR.L.-S',sources:[{archive_sha256:'a'.repeat(64),member:'filing.xml'}]})},
  draftReply:async({snapshot})=>{assert.deepEqual(snapshot.mailInterpretation.goal,interpretation.goal);assert.equal(snapshot.hints.length,2);
   return {outcome:'drafted',subject:'Your 2023 accounts',body:'We received your request.',addressed_requests:[]};}});
 assert.equal(calls,1);
 assert.deepEqual(result.snapshot.mailInterpretation.goal,interpretation.goal);
 assert.deepEqual(result.snapshot.hints.map(h=>h.hint.kind).sort(),['bank','company']);
 assert.equal(listEvents(f.registry,{kind:'hint.recorded'}).length,2);
 assert.equal(listEvents(f.registry,{kind:'hint.recorded'}).find(e=>e.content.hint?.kind==='company').content.status,'name_candidate_only');
 assert.equal(listEvents(f.registry,{kind:'hint.recorded'}).find(e=>e.content.hint?.kind==='company').content.queryUsed.name,'EXAMPLECO');
 assert.deepEqual(writes,[{name:'EXAMPLECO S.AR.L.-S',company_registry:'B999532'}]);
 assert.equal(listEvents(f.registry,{kind:'hint.recorded'}).find(e=>e.content.disposition==='verified_company').content.odoo.companyRegistry,'B999532');
 await runTenantJob({...f,ask:()=>{throw Error('Already routed');},interpretMail:()=>{throw Error('Already interpreted');}});
 assert.equal(calls,1);
});

test('failed mail interpretation cannot send a fallback reply',async t=>{
 const f=fixture(t);let drafts=0;
 const result=await runTenantJob({...f,ask:judge({accountingWork:true}),
  interpretMail:async()=>{throw Error('Model unavailable');},
  draftReply:async()=>{drafts++;return {outcome:'drafted',subject:'Fallback',body:'Generic update',addressed_requests:[]};}});
 assert.equal(drafts,0);
 assert.equal(result.replyPath,null);
 assert.ok(result.snapshot.events.some(item=>item.kind==='correspondence.requested'&&item.reason==='mail_interpretation_incomplete'));
});

for(const existingRcs of ['B999',false])test(`company hint preserves a conflicting Odoo name with RCS ${existingRcs}`,async t=>{
 const f=fixture(t);f.job.message.body='The company is ACME SARL, RCS B123.';writeFileSync(f.jobPath,JSON.stringify(f.job));
 const writes=[];
 const rpc=async(model,method)=>{
  if(model==='res.company'&&method==='read')return [{id:1,name:'Different S.A.',company_registry:existingRcs}];
  if(model==='res.company'&&method==='write'){writes.push(1);return true;}
  throw Error(`Unexpected RPC: ${model}.${method}`);
 };
 const result=await runTenantJob({...f,ask:judge({accountingWork:true}),rpc,
  interpretMail:async()=>({goal:null,hints:[{kind:'company',text:'Company identity',quote:'ACME SARL, RCS B123'}]}),
  resolveCompanyHint:async()=>({name:'ACME SARL',rcs:'B123',rationale:'Quoted identity'}),
  companyResearch:{searchRcs:async()=>({results:[{rcs_number:'B123',legal_name:'ACME SARL',published_names:['ACME SARL']}]}),
   profile:async()=>({rcs_number:'B123',legal_name:'ACME SARL',identity_filing_id:'filing-1',identity_deposited_at:'2025-01-01',published_names:['ACME SARL']}),
   filing:async()=>({filing_id:'filing-1',rcs_number:'B123',legal_name:'ACME SARL',sources:[{archive_sha256:'a'.repeat(64)}]})}});
 assert.deepEqual(writes,[]);
 assert.equal(listEvents(f.registry,{kind:'hint.company_updated'}).length,0);
 assert.equal(listEvents(f.registry,{kind:'hint.recorded'}).filter(e=>e.content.disposition==='unchanged_existing_company').length,1);
 assert.equal(listEvents(f.registry,{kind:'hint.recorded'}).find(e=>e.content.hint?.kind==='company').content.status,existingRcs?'odoo_rcs_conflict':'client_rcs_public_match');
 assert.ok(result.snapshot.hints.some(h=>h.disposition==='unchanged_existing_company'));
});

test('company hint enriches missing RCS without replacing an already named Odoo company',async t=>{
 const f=fixture(t);f.job.message.body='The company is ACME SARL, RCS B123.';writeFileSync(f.jobPath,JSON.stringify(f.job));
 const writes=[];const company={id:1,name:'ACME SARL',company_registry:false};
 const rpc=async(model,method,args)=>{
  if(model==='res.company'&&method==='read')return [{...company}];
  if(model==='res.company'&&method==='write'){writes.push(args[1]);Object.assign(company,args[1]);return true;}
  throw Error(`Unexpected RPC: ${model}.${method}`);
 };
 await runTenantJob({...f,ask:judge({accountingWork:true}),rpc,
  interpretMail:async()=>({goal:null,hints:[{kind:'company',text:'Company identity',quote:'ACME SARL, RCS B123'}]}),
  resolveCompanyHint:async()=>({name:'ACME SARL',rcs:'B123',rationale:'Quoted identity'}),
  companyResearch:{searchRcs:async()=>({results:[{rcs_number:'B123',legal_name:'ACME SARL',published_names:['ACME SARL']}]}),
   profile:async()=>({rcs_number:'B123',legal_name:'ACME SARL',identity_filing_id:'filing-1',identity_deposited_at:'2025-01-01',published_names:['ACME SARL']}),
   filing:async()=>({filing_id:'filing-1',rcs_number:'B123',legal_name:'ACME SARL',sources:[{archive_sha256:'a'.repeat(64)}]})}});
 assert.deepEqual(writes,[{company_registry:'B123'}]);
 assert.equal(listEvents(f.registry,{kind:'hint.recorded'}).find(e=>e.content.disposition==='verified_company').content.odoo.name,'ACME SARL');
 assert.equal(listEvents(f.registry,{kind:'hint.company_updated'}).length,0);
});

for(const named of [false,true])test(`company identity ${named?'enrichment':'initial write'} recovers after Odoo commits but loses the response`,async t=>{
 const f=fixture(t);f.job.message.body='The company is ACME SARL, RCS B123.';writeFileSync(f.jobPath,JSON.stringify(f.job));
 const odoo={id:1,name:named?'ACME SARL':'Company name pending verification',company_registry:false};let writes=0,lose=true;
 const rpc=async(model,method,args)=>{
  if(model==='res.company'&&method==='read')return [{...odoo}];
  if(model==='res.company'&&method==='write'){Object.assign(odoo,args[1]);writes++;if(lose){lose=false;throw Error('Response lost');}return true;}
  throw Error(`Unexpected RPC: ${model}.${method}`);
 };
 const options={...f,ask:judge({accountingWork:true}),rpc,
  interpretMail:async()=>({goal:null,hints:[{kind:'company',text:'Company identity',quote:'ACME SARL, RCS B123'}]}),
  resolveCompanyHint:async()=>({name:'ACME SARL',rcs:'B123',rationale:'Quoted identity'}),
  companyResearch:{searchRcs:async()=>({results:[{rcs_number:'B123',legal_name:'ACME SARL',published_names:['ACME SARL']}]}),
   profile:async()=>({rcs_number:'B123',legal_name:'ACME SARL',identity_filing_id:'filing-1',identity_deposited_at:'2025-01-01',published_names:['ACME SARL']}),
   filing:async()=>({filing_id:'filing-1',rcs_number:'B123',legal_name:'ACME SARL',sources:[{archive_sha256:'a'.repeat(64)}]})}};
 await runTenantJob(options);
 const researched=listEvents(f.registry,{kind:'hint.company'})[0];
 assert.equal(researched.bucket,'failed');assert.equal(writes,1);
 replayEvent(f.registry,researched.id,{actor:'test',reason:'Retry after uncertain Odoo response'});
 await runTenantJob(options);
 assert.equal(writes,1);
 assert.equal(listEvents(f.registry,{kind:'hint.recorded'}).filter(e=>e.content.disposition==='verified_company').length,1);
});
