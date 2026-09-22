// Fast production-classifier probe: frozen extracted evidence, live Jev, no Odoo.
import {readFileSync,mkdirSync,mkdtempSync,existsSync,writeFileSync} from 'node:fs';
import {resolve,join} from 'node:path';
import {tmpdir} from 'node:os';
import {performance} from 'node:perf_hooks';
import {classifyDocument} from '../../../packages/tenant-workflows/document_intake.mjs';
import {createJobJev} from '../../../packages/tenant-workflows/run.mjs';
const out=process.argv[2]?resolve(process.argv[2]):mkdtempSync(join(tmpdir(),'classification-probe-'));
if(existsSync(join(out,'jev')))throw Error('Choose a fresh output directory to preserve previous evidence');
mkdirSync(join(out,'jev'),{recursive:true});
const fixtures=JSON.parse(readFileSync(process.argv[3]?resolve(process.argv[3]):new URL('../fixtures/document-classification/cases.json',import.meta.url)));
const evaluator=createJobJev({out:join(out,'jev'),limits:{maxCalls:100,maxSpend:.25}});
const started=performance.now(),results=[];
for(const fixture of fixtures){
 const source={id:fixture.id,role:'document',text:fixture.source.text,source_hash:fixture.source.sourceHash,text_hash:fixture.source.textHash,
  provenance:{status:'processed',warnings:[],textKind:'embedded',sourcePath:fixture.origin}};
 const start=performance.now();
 try{
  const result=await classifyDocument({case:{data:{company:fixture.company,evidenceContext:fixture.relatedSources}},evidence:[source],
   ask:evaluator.ask,read:async(_operation,fn)=>fn(),services:{archive:{verifySource:async()=>true}}});
  const passed=fixture.expectReview?Boolean(result.reason):result.kind===fixture.expectedKind&&!result.reason;
  results.push({id:fixture.id,expectedKind:fixture.expectedKind,passed,elapsedMs:performance.now()-start,result});
  console.log(JSON.stringify({id:fixture.id,expected:fixture.expectedKind,actual:result.kind,reason:result.reason,passed}));
 }catch(error){results.push({id:fixture.id,passed:false,error:error.message});}
}
const summary={mode:'live Jev; frozen extracted text; original-file verification stubbed; no Odoo or event loop',elapsedMs:performance.now()-started,budget:evaluator.budget,passed:results.filter(r=>r.passed).length,total:results.length,results};
writeFileSync(join(out,'summary.json'),JSON.stringify(summary,null,2));
console.log(JSON.stringify({out,passed:summary.passed,total:summary.total,elapsedMs:summary.elapsedMs}));
if(summary.passed!==summary.total)process.exitCode=1;
