import test from 'node:test';
import assert from 'node:assert/strict';
import {resolveBankJournal} from './bank_identity.mjs';
const company={id:1,name:'Example',partner_id:[7,'Example'],currency_id:[3,'EUR']};
function harness(){
 const banks=[],journals=[],calls=[];
 const rpc=async(model,method,args)=>{
  calls.push({model,method,args});
  if(method==='fields_get')return {acc_number:{},company_id:{readonly:true},partner_id:{},currency_id:{}};
  const records=model==='res.partner.bank'?banks:journals;
  if(method==='create'){
   const row={id:records.length+20,...args[0]};
   if(model==='res.partner.bank')row.company_id=false;
   else row.default_account_id=[98,'Native liquidity'];
   records.push(row);return row.id;
  }
  if(method==='read')return records.filter(r=>args[0].includes(r.id));
  if(method==='search_read')return records.filter(r=>args[0].every(([k,op,v])=>op==='in'?v.includes(r[k]):r[k]===v));
  throw Error('Unexpected method');
 };
 const run=(account,missing=false)=>resolveBankJournal({document:{id:'d',text:`Holder: Example\nAccount: ${account}\n`,sourceSha256:'source',textSha256:'text'},company,companyId:1,rpc,ask:async(_node,context)=>({account:{choice:missing?'NONE':context.candidates.find(s=>s.text===account).id},owner:{choice:'yes'}})});
 return {run,banks,journals,calls};
}
test('distinct source bank identities produce distinct native journals; existing identity is reused',async()=>{
 const h=harness();const first=await h.run('CURRENT-A'),second=await h.run('RESERVE-B'),again=await h.run('CURRENT-A');
 assert.equal(first.status,'resolved');assert.equal(second.status,'resolved');
 assert.notEqual(first.journal.id,second.journal.id);assert.equal(first.journal.id,again.journal.id);
 assert.equal(h.banks.length,2);assert.equal(h.journals.length,2);
 assert.equal(h.banks[0].acc_number,'CURRENT-A');assert.ok(!Object.hasOwn(h.calls.find(c=>c.model==='res.partner.bank'&&c.method==='create').args[0],'company_id'));
 assert.notEqual(h.journals[0].code,h.journals[1].code);
});
test('missing source account cannot select a generic default journal or write',async()=>{
 const h=harness();const result=await h.run('CURRENT-A',true);
 assert.equal(result.status,'unresolved');assert.equal(h.calls.length,0);
});
