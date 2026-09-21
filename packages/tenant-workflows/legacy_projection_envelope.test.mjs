import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Registry,defineWorkflow,runWorkflow,getEvent,listEvents} from '../workflow-runtime/index.mjs';
import {projectLegacyExecution} from './legacy_projection.mjs';
import {registerDocument,digest} from './document_intake.mjs';

test('legacy classification is copied into immutable successor content with migration provenance', async t => {
  const directory = mkdtempSync(join(tmpdir(),'legacy-envelope-'));
  const registry = new Registry({path:join(directory,'registry.sqlite'),tenantId:'tenant',ledgerId:'ledger',companyId:1});
  t.after(() => {registry.close();rmSync(directory,{recursive:true,force:true});});
  const documentId = registerDocument(registry,{messageId:'<legacy@synthetic.invalid>',sourcePath:'inbox/support.pdf',
    sourceHash:digest('support'),text:'Company support document',company:{name:'Example SARL'}});
  const classification = {kind:'supporting_document',scope:'tenant',category:'contracts',reason:null,
    sourceId:registry.evidence(documentId)[0].id,sourceHash:digest('support'),fiscalYear:2025,period:null};
  const item = registry.case(documentId);
  const workflow = defineWorkflow({name:item.workflow,version:item.version,nodes:[
    {id:'classify',branch:'classify',run:()=>classification},
    {id:'archive',branch:'archive',requires:['classify'],run:()=>({path:'archive/contracts/support.pdf',sha256:digest('support')})},
    {id:'readiness',branch:'readiness',requires:['archive'],run:()=>({ready:true})},
  ]});
  await runWorkflow(registry,workflow,{caseId:documentId,actor:'old-run',expectedRevision:item.revision});
  assert.equal(projectLegacyExecution(registry),true);
  const [classified] = listEvents(registry,{kind:'document.classified'});
  assert.deepEqual(classified.content.classification,classification);
  assert.equal(classified.tags.run_id,'legacy-projection');
  assert.equal(classified.tags.legacy_case_id,documentId);
  assert.throws(()=>registry.run('UPDATE domain_events SET tags=? WHERE id=?','{}',classified.id),/immutable/);
  assert.equal(projectLegacyExecution(registry),false);
  assert.deepEqual(getEvent(registry,classified.id),classified);
});
