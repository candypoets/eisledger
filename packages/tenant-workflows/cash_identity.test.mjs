import test from 'node:test';
import assert from 'node:assert/strict';
import {bankMapping} from './accounting/workflows/bank_rows.mjs';
import {resolveCashJournal} from './accounting/workflows/cash_identity.mjs';
import {mutexes} from './accounting/workflows/concurrency.mjs';

test('cashbook mapping and concurrent POS cash resolution reuse one cash journal without a bank account', async () => {
 const calls=[],withLock=mutexes();let journal;
 const rpc=async(model,method,args)=>{
  calls.push({model,method,args});
  if(model==='res.company')return [{id:1,name:'Shop',currency_id:[2,'EUR'],partner_id:[3,'Shop']}];
  if(model==='account.bank.statement.line'&&method==='fields_get')return {};
  if(model==='account.journal'){
   if(method==='search_read')return journal?[journal]:[];
   if(method==='create'){await new Promise(resolve=>setImmediate(resolve));journal={id:7,...args[0],default_account_id:8};return 7;}
   if(method==='read')return [journal];
  }
  throw Error(`Unexpected ${model}.${method}`);
 };
 const document={id:'cash',text:'Cashbook\nHolder: Shop\nAccount: TILL-A\nDate | Reference | Amount | Currency\n2025-01-01 | Sale POS-A | 20.00 | EUR\n',sourceSha256:'source',textSha256:'text'};
 const jev={ask:async(packet,{node})=>({answers:node==='bank_source_columns'?Object.fromEntries(Object.entries({date:'col_0',reference:'col_1',amount:'col_2',currency:'col_3',shape:'supported'}).map(([k,choice])=>[k,{choice}])):
  {kind:{choice:'cash'},owner:{choice:'yes'},account:{choice:packet.state.context.candidates.find(s=>s.text==='TILL-A').id}}})};
 const [mapped,allocated]=await Promise.all([
  bankMapping({document,rpc,jev,companyId:1,withLock,save(){}}),
  resolveCashJournal({account:'TILL-A',companyId:1,currencyId:2,rpc,withLock}),
 ]);
 assert.equal(mapped.status,'mapped');assert.equal(mapped.journal.type,'cash');assert.equal(mapped.journal.id,allocated.journal.id);
 assert.equal(calls.filter(c=>c.method==='create').length,1);
 assert.ok(calls.every(c=>c.model!=='res.partner.bank'));
 assert.equal(mapped.rows[0].source.amount.value,'20.00');
});
