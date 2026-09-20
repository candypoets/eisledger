import test from 'node:test';import assert from 'node:assert/strict';import {focusTaxes} from './tax_context.mjs';
test('tax context follows supplied relations without mixing another tax or inventing calculations',()=>{
 const tax={id:91,invoice_repartition_line_ids:[8]},lines=[{id:8,tag_ids:[4],factor_percent:-100},{id:9,tag_ids:[5]}],tags=[{id:4,name:'Native tag'},{id:5,name:'Other'}];
 const r=focusTaxes([tax],lines,tags,[{id:12},{id:13}],[{id:3,position_id:[12,'Position'],tax_src_id:[90,'Source'],tax_dest_id:[91,'Destination']}]);
 assert.deepEqual(r.repartitions,[lines[0]]);assert.deepEqual(r.tags,[tags[0]]);assert.deepEqual(r.fiscalPositions,[{id:12}]);assert.equal(r.repartitions[0].factor_percent,-100);
});
