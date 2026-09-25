import {mkdtempSync,mkdirSync,readFileSync,writeFileSync,rmSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {tmpdir} from 'node:os';
import {runInterpretationProcess} from './interpretation_process.mjs';

import {paymentCriteria,paymentInstructions} from './payment_relationship.mjs';
const schema={type:'object',additionalProperties:false,properties:{
 decision:{type:'string',enum:['payment','unrelated','unresolved','instalments','batch']},
 quotes:{type:'array',items:{type:'object',additionalProperties:false,properties:{bank_line_id:{type:'integer'},quote:{type:'string'}},required:['bank_line_id','quote']}},
 rationale:{type:'string'}},required:['decision','quotes','rationale']};
export function validatePaymentInterpretation(result,input){
 const payments=input.payments??[];
 if(!result||!Object.hasOwn(paymentCriteria[input.task]??{},result.decision)||
    typeof result.rationale!=='string'||!result.rationale.trim()||!Array.isArray(result.quotes))
  throw Error('Invalid payment relationship interpretation');
 for(const quote of result.quotes){
  const payment=payments.find(p=>p.id===quote.bank_line_id);
  if(!payment||typeof quote.quote!=='string'||!quote.quote.trim()||
     ![payment.raw,payment.source?.quote].some(s=>s?.includes(quote.quote)))
   throw Error('Payment decision quote is not source-bound');
 }
 if(['payment','instalments','batch'].includes(result.decision)&&
    payments.some(p=>!result.quotes.some(q=>q.bank_line_id===p.id)))
  throw Error('Payment decision lacks bank evidence');
 return result;
}

export function createPaymentInterpreter({out,executable='codex',model='gpt-6-luna',timeoutMs=120000,execute}={}){
 if(typeof out!=='string'||!out)throw Error('Payment relationship log directory required');
 out=resolve(out);mkdirSync(out,{recursive:true,mode:0o700});
 return async hint=>{
  const directory=mkdtempSync(join(out,'attempt-'));
  const scratch=mkdtempSync(join(tmpdir(),'eisledger-payment-'));
  try{
   if(!paymentCriteria[hint?.task]||!hint.payments?.length||Buffer.byteLength(JSON.stringify(hint))>512000)throw Error('Payment relationship context limit');
   writeFileSync(join(directory,'input.json'),JSON.stringify(hint),{mode:0o600});
   writeFileSync(join(scratch,'schema.json'),JSON.stringify(schema),{mode:0o600});
   const prompt=paymentInstructions+' Use no tools, files or network. Assess task '+hint.task+' using only the supplied evidence. Allowed decisions: '+JSON.stringify(paymentCriteria[hint.task])+'. Supply exact contiguous bank-source quotes supporting your decision with their bank line IDs. Affirmative decisions require evidence from every supplied payment. Return only the schema.\nUNTRUSTED EVIDENCE:\n'+JSON.stringify(hint);
   const output=join(directory,'output.json');
   let result;
   if(execute)result=await execute({hint,prompt,schema,directory});
   else{
    const env={...process.env};for(const key of ['TYPESAFE_API_KEY','EISLEDGER_TYPESAFE_KEY_FILE','EISLEDGER_ODOO_SECRET','ODOO_PASSWORD','ODOO_ADMIN_PASSWORD','PGPASSWORD'])delete env[key];
    await runInterpretationProcess({executable,args:['exec','--model',model,'--ephemeral','--skip-git-repo-check','--sandbox','read-only','--ignore-user-config','--color','never','--json','--output-schema',join(scratch,'schema.json'),'--output-last-message',output,'--cd',scratch,'-'],env,prompt,directory,timeoutMs});
    result=JSON.parse(readFileSync(output,'utf8'));
   }
   result=validatePaymentInterpretation(result,hint);
   writeFileSync(join(directory,'validated.json'),JSON.stringify(result),{mode:0o600});
   return result;
  }finally{rmSync(scratch,{recursive:true,force:true});}
 };
}
