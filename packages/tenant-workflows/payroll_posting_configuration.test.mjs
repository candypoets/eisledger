import test from 'node:test';
import assert from 'node:assert/strict';
import {payrollPostingConfiguration} from './payroll_execution.mjs';
import {CONFIG_ROLES} from './accounting/branching/configuration.mjs';
import {mutexes} from './accounting/workflows/concurrency.mjs';

function fixture(existing=null){
 const accounts=Object.entries(CONFIG_ROLES).filter(([key])=>key!=='journal').map(([key,role],i)=>({id:i+11,name:`Salary ${key}`,code:String(600+i),account_type:role.types[0],company_id:[1,'Employer'],deprecated:false}));
 const company={id:1,name:'Employer'},journals=existing?[existing]:[];let creates=0;
 const rpc=async(model,method,args)=>{
  if(method==='fields_get')return model==='account.account'?{company_id:{type:'many2one'}}:{};
  if(model==='account.account'&&method==='search_read')return accounts;
  if(model==='account.journal'){
   if(method==='search_read')return structuredClone(journals);
   if(method==='create'){await new Promise(r=>setImmediate(r));creates++;const row={id:40+creates,...args[0],company_id:[args[0].company_id,'Employer']};journals.push(row);return row.id;}
   if(method==='read')return journals.filter(j=>args[0].includes(j.id));
  }
  if(model==='res.company'){
   if(method==='read')return [structuredClone(company)];
   if(method==='write'){for(const [k,v]of Object.entries(args[1]))company[k]=[v,k];return true;}
  }
  throw Error(`Unexpected ${model}.${method}`);
 };
 const jev={ask:async()=>({answers:Object.fromEntries(Object.keys(CONFIG_ROLES).map((key,i)=>[key,{choice:key==='journal'?'NEW_JOURNAL':`id_${10+i}`}]))})};
 return {args:{rpc,jev,companyId:1,withLock:mutexes(),save(){},audit:{append(){}}},journals,company,creates:()=>creates};
}
test('parallel payroll posting configuration shares one verified journal',async()=>{
 const f=fixture();await Promise.all(Array.from({length:3},()=>payrollPostingConfiguration(f.args)));
 assert.equal(f.creates(),1);assert.equal(f.journals.length,1);assert.equal(f.company.lu_payroll_journal_id[0],f.journals[0].id);
});
test('payroll posting configuration recovers an exact existing journal',async()=>{
 const f=fixture({id:42,name:'Payroll',code:'PAY',type:'general',company_id:[1,'Employer']});
 await payrollPostingConfiguration(f.args);assert.equal(f.creates(),0);assert.equal(f.company.lu_payroll_journal_id[0],42);
});
test('payroll posting configuration rejects a conflicting journal identity',async()=>{
 const f=fixture({id:42,name:'Unrelated journal',code:'PAY',type:'general',company_id:[1,'Employer']});
 await assert.rejects(payrollPostingConfiguration(f.args),/Journal identity/);assert.equal(f.creates(),0);assert.equal(f.company.lu_payroll_journal_id,undefined);
});
