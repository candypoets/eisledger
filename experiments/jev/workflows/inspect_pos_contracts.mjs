import {readFileSync,writeFileSync} from 'node:fs';import {odooTransport} from '../branching/transport.mjs';import {journal} from '../branching/scheduler.mjs';
const m=JSON.parse(readFileSync('experiments/jev/runs/branching-write-tenant.json'));if(m.phase!=='ready')throw Error('Owned ready tenant required');
const out='experiments/jev/runs/pos-executors-v1',audit=journal(out+'/contract-audit.jsonl');const {rpc}=odooTransport({python:'/root/code/eisledger/.venv/bin/python',...m,audit});
const models=['account.move.reversal','account.bank.statement.line','account.journal','account.payment','res.currency.rate','res.company'];const result={};
for(const model of models)result[model]=await rpc(model,'fields_get',[],{attributes:['type','relation','required','readonly','selection']});
result.company=await rpc('res.company','read',[[m.companyId],['name','currency_id','partner_id','transfer_account_id','currency_exchange_journal_id','income_currency_exchange_account_id','expense_currency_exchange_account_id']]);
result.journals=await rpc('account.journal','search_read',[[['company_id','=',m.companyId]]],{fields:['name','type','default_account_id','loss_account_id','profit_account_id']});
writeFileSync(out+'/native-contracts.json',JSON.stringify(result,null,2));audit.close();console.log(JSON.stringify({models,company:result.company,journals:result.journals}));
