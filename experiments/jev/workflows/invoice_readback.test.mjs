import test from 'node:test';import assert from 'node:assert/strict';
import {lineInputsMatch} from './invoice.mjs';
test('matching totals cannot hide changed line account, taxes, company or source inputs',()=>{
 const values={account_id:8,tax_ids:[[6,0,[9]]],name:'Source line',quantity:1,price_unit:80};
 const line={company_id:[2,'Example'],move_id:[3,'Invoice'],account_id:[8,'Account'],tax_ids:[9],name:'Source line',quantity:1,price_unit:80};
 assert.equal(lineInputsMatch(line,values,2,3),true);
 for(const drift of [{account_id:[7,'Other']},{tax_ids:[10]},{company_id:[4,'Other']},{move_id:[5,'Other']},{name:'Changed'},{quantity:2},{price_unit:81}])assert.equal(lineInputsMatch({...line,...drift},values,2,3),false);
});
