import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,readFileSync,rmSync,unlinkSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {documentArchive} from './document_archive.mjs';
import {digest} from './document_intake.mjs';
for(const mode of ['crash','changed_source','changed_archive'])test(`archive pinned identity recovery: ${mode}`,t=>{
 const workspace=mkdtempSync(join(tmpdir(),'archive-identity-'));t.after(()=>rmSync(workspace,{recursive:true,force:true}));
 mkdirSync(join(workspace,'inbox'));writeFileSync(join(workspace,'inbox/source.csv'),'original bytes');
 const archive=documentArchive(workspace),plan={documentId:'source',sourcePath:'inbox/source.csv',sourceHash:digest('original bytes'),archivePath:'archive/needs_review/source.csv'};
 archive.copy(plan);const intent=readFileSync(join(workspace,'internal/evidence/publications/source.json'));
 if(mode==='crash'){
  unlinkSync(join(workspace,plan.archivePath));
  const result=archive.copy({...plan,archivePath:'archive/company_records/source.csv'});
  assert.equal(result.path,plan.archivePath);assert.equal(readFileSync(join(workspace,result.path),'utf8'),'original bytes');
 }else if(mode==='changed_source'){
  writeFileSync(join(workspace,plan.sourcePath),'changed bytes');
  assert.throws(()=>archive.copy({...plan,sourceHash:digest('changed bytes')}),/source identity mismatch/);
  assert.equal(readFileSync(join(workspace,plan.archivePath),'utf8'),'original bytes');
 }else{
  writeFileSync(join(workspace,plan.archivePath),'changed bytes');
  assert.throws(()=>archive.copy({...plan,archivePath:'archive/company_records/source.csv'}),/checksum mismatch/);
 }
 assert.deepEqual(readFileSync(join(workspace,'internal/evidence/publications/source.json')),intent);
});
