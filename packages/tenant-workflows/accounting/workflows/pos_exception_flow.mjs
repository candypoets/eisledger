import {readFileSync,writeFileSync,mkdirSync,existsSync} from 'node:fs';import {join} from 'node:path';
import {hash} from '../mapping/packet.mjs';import {mapPosOperation} from './pos_operation_inputs.mjs';import {executePosException} from './pos_exception_executor.mjs';import {PosGap} from './pos_native.mjs';
// Entry point for the POS state machine. The host supplies a tenant-owned decision
// directory; credentials never enter it. Same-source account choices survive jobs.
export async function posExceptionFlow({document,route,company,rpc,jev,save,decisionDirectory}){
 try{
  if(!decisionDirectory)throw new PosGap('tenant_decision_store_required');
  mkdirSync(decisionDirectory,{recursive:true,mode:0o700});const path=join(decisionDirectory,hash([company.id,document.sourceSha256,'pos-exceptions/v1'])+'.json');
  const decisions=existsSync(path)?JSON.parse(readFileSync(path)):{};const remember=v=>writeFileSync(path,JSON.stringify(v,null,2)+'\n',{mode:0o600});
  const {input,ask}=await mapPosOperation({document,route,company,rpc,jev,save});
  const result=await executePosException({input,rpc,company,ask,save,decisions,remember});
  return {...result,route,sourceHashes:[document.sourceSha256],accountChoices:decisions};
 }catch(e){if(!(e instanceof PosGap))throw e;const result={status:'needs_review',complete:false,route,unresolved:[e.message],sourceHashes:[document.sourceSha256]};save('operation-gap.json',result);return result;}
}

