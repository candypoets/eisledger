import {readFileSync,mkdirSync,writeFileSync} from 'node:fs';
import {bankVatFlow} from './bank_vat.mjs';
import {jevEvaluator} from '../branching/jev.mjs';
import {odooTransport} from '../branching/transport.mjs';
import {journal} from '../branching/scheduler.mjs';
const read=p=>JSON.parse(readFileSync(p)),config=read(process.argv[2]),previous=read(config.invoiceReport),prior=read(config.priorReport).budget,m=read(config.manifest),sources=read(config.sources);
if(m.phase!=='ready'||previous.result?.status!=='posted_verified')throw Error('Verified invoice and disposable tenant required');
const out=config.out;mkdirSync(out);const audit=journal(out+'/odoo-events.jsonl'),save=(n,v)=>writeFileSync(out+'/'+n,JSON.stringify(v,null,2)+'\n',{flag:'wx'});
const {rpc}=odooTransport({python:'/root/code/eisledger/.venv/bin/python',secret:m.secret,tenant:m.tenant,database:m.database,companyId:m.companyId,audit});
const jev=await jevEvaluator({out,priorReserved:prior.reserved,priorCalls:prior.priorDispatchReservations+prior.calls,maxTotalCalls:config.maxTotalCalls,maxTotalReserved:config.maxTotalReserved,maxCalls:100});
let result,failure;const start=performance.now();try{
 const live=(await rpc('account.move','read',[[previous.result.id],['ref','company_id','state','amount_total']]))[0];
 if(live.company_id?.[0]!==m.companyId||live.ref!==previous.result.facts.reference.value||live.state!=='posted')throw Error('Live invoice context differs from prior run');
 result=await bankVatFlow({rpc,jev,companyId:m.companyId,documents:sources.documents,request:sources.request,messageId:sources.messageId,invoice:previous.result,save});
}catch(e){failure=e.message;}finally{save('report.json',{budget:jev.budget,result,failure,elapsedMs:performance.now()-start});audit.close();console.log(JSON.stringify({status:result?.status,reason:result?.reason,field:result?.field,failure,cost:jev.budget.reportedCost}));}
