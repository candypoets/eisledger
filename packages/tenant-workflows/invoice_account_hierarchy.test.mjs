import test from 'node:test';
import assert from 'node:assert/strict';
import {chooseInvoiceAccount as selectInvoiceAccount,invoiceAccountHierarchy} from './invoice_account_hierarchy.mjs';
const chooseInvoiceAccount=(input,jev)=>selectInvoiceAccount({...input,sourcePart:input.sourcePart??{pages:[1],text:input.sourceText??input.description??'Unknown invoice'}},jev);

const accounts=[
 {id:1,code:'603500',name:'Office and administrative supplies',account_type:'expense'},
 {id:2,code:'613200',name:'IT services',account_type:'expense'},
 {id:3,code:'615230',name:'Business assignments',account_type:'expense'},
 {id:4,code:'616100',name:'Transportation of purchased goods',account_type:'expense'},
 {id:5,code:'702100',name:'Sales of finished goods',account_type:'income'},
 {id:6,code:'221410',name:'Office equipment',account_type:'asset_fixed'},
 {id:7,code:'621110',name:'Base wages',account_type:'expense'},
 {id:8,code:'616800',name:'Other transportation',account_type:'expense'},
 {id:9,code:'481000',name:'Deferred charges',account_type:'asset_prepayments'},
 {id:10,code:'615211',name:'Management travel',account_type:'expense'},
];
const groupLabels={'61':'Autres charges externes','615':'Frais de marketing et de communication','6152':'Frais de déplacements et de représentation','61523':'Missions',
 '616':'Transports de biens et transports collectifs du personnel','6161':'Transports sur achats','6168':'Autres transports','60':'Consommation de marchandises','603':'Matières consommables','613':'Rémunérations d’intermédiaires et honoraires','22':'Immobilisations corporelles','221':'Terrains','70':'Ventes'};
const evaluator=choices=>({ask:async(packet,{node})=>{
 const choice=choices.shift();
 assert.ok(Object.hasOwn(packet.questions.choice.criteria,choice),`${node}: ${choice}`);
 assert.ok(Object.keys(packet.questions.choice.criteria).length<=127);
 return {answers:{choice:{choice,confidence:1,probabilities:{[choice]:1}}}};
}});

test('general kind, labelled PCN parent, and full-tree Odoo leaf are distinct decisions',async()=>{
 const seen=[],choices=['k_61','g_6152','a_3'];
 const company={name:'Actino SARL',historicalRoleEvidence:{person:'Stéphane D’ACREMONT',role:'manager at incorporation in 2013; current status unverified'}};
 const jev={ask:async(packet,options)=>{seen.push({packet,options});return evaluator(choices).ask(packet,options);}};
 const result=await chooseInvoiceAccount({accounts,direction:'purchase',description:'Rail trip to client meeting',sourceText:'Train to client meeting',company,groupLabels},jev);
 assert.deepEqual({...result,decisions:undefined},{status:'selected',account_id:3,code:'615230',calls:3,kind:'61',parent:'6152',leafConfidence:1,leafProbability:1,selectionBasis:'best_fit_within_supported_parent',decisions:undefined});
 assert.deepEqual(Object.keys(result.decisions),['kind','parent','account']);
 assert.deepEqual({...result.decisions.account,criteria:undefined,instructions:undefined},{choice:'a_3',modelChoice:'a_3',confidence:1,probability:1,probabilities:{a_3:1},criteria:undefined,instructions:undefined});
 assert.match(result.decisions.account.criteria.a_3,/615230/);
 assert.match(result.decisions.account.instructions,/most plausible/);
 assert.ok(seen.every(({packet})=>packet.state.company===company));
 assert.match(seen[0].packet.state.instructions,/participating in an event.*acquired ownership interest/i);
 assert.ok(!JSON.stringify(seen[0].packet.questions.choice.criteria).includes('615230'));
 assert.match(seen[1].packet.questions.choice.criteria.g_6152,/Frais de déplacements/);
 assert.match(seen[1].packet.questions.choice.criteria.g_6161,/Transports sur achats/);
 assert.match(seen[2].packet.questions.choice.criteria.a_3,/61523 Missions > 615230 Business assignments/);
 assert.ok(Object.hasOwn(seen[2].packet.questions.choice.criteria,'AMBIGUOUS'));
});

test('direction and accounting kind narrow the chart before the parent choice',()=>{
 const purchase=invoiceAccountHierarchy(accounts,'purchase');
 assert.deepEqual(purchase.kinds.map(item=>item.kind).sort(),['60','61','capital_asset']);
 assert.ok(!purchase.eligible.some(account=>account.code==='621110'));
 assert.ok(!purchase.eligible.some(account=>account.code==='481000'));
 assert.ok(!purchase.kinds.some(item=>item.kind==='prepayment'||item.kind==='48'));
 const sale=invoiceAccountHierarchy(accounts,'sale');
 assert.deepEqual(sale.eligible.map(account=>account.id),[5]);
});

test('no fit stops selection without inventing an account',async()=>{
 const result=await chooseInvoiceAccount({accounts,direction:'purchase',description:'Unknown item',groupLabels},evaluator(['k_61','NONE']));
 assert.equal(result.status,'unresolved');assert.equal(result.reason,'no_fit');assert.equal(result.calls,2);
});

test('the highest-scoring kind proceeds to the parent despite low confidence',async()=>{
 const seen=[],jev={ask:async(_packet,{node})=>{
  seen.push(node);
  const choice=node.includes('.kind.')?'k_61':node.includes('.parent.')?'g_6152':'a_3';
  return {answers:{choice:{choice,confidence:node.includes('.kind.')?.51:.95,probabilities:node.includes('.kind.')?
   {k_61:.58,k_60:.31,k_capital_asset:.05,AMBIGUOUS:.05,NONE:.01}:{[choice]:.95,NONE:.05}}}};
 }};
 const result=await chooseInvoiceAccount({accounts,direction:'purchase',description:'Small office shelves',groupLabels},jev);
 assert.equal(result.status,'selected');assert.equal(result.account_id,3);assert.equal(result.calls,3);
 assert.equal(seen.length,3);
});

test('the highest score controls kind routing even if the stated choice differs',async()=>{
 const choices=['k_60','g_6152','a_3'],jev={ask:async(_packet,{node})=>{
  const choice=choices.shift();
  return {answers:{choice:{choice,confidence:node.includes('.kind.')?.6:.95,probabilities:node.includes('.kind.')?
   {k_60:.3,k_61:.6,AMBIGUOUS:.1}:{[choice]:.9,NONE:.1}}}};
 }};
 const result=await chooseInvoiceAccount({accounts,direction:'purchase',description:'Office service',groupLabels},jev);
 assert.equal(result.status,'selected');assert.equal(result.kind,'61');
});

for(const [exit,reason] of [['NONE','no_fit'],['AMBIGUOUS','ambiguous']])test(`${exit} as the highest kind score stops before the parent`,async()=>{
 const jev={ask:async()=>({answers:{choice:{choice:'k_61',confidence:.5,probabilities:{k_61:.35,[exit]:.65}}}})};
 const result=await chooseInvoiceAccount({accounts,direction:'purchase',description:'Unknown charge',groupLabels},jev);
 assert.equal(result.status,'unresolved');assert.equal(result.reason,reason);assert.equal(result.calls,1);
});

test('a tied leading kind stops before the parent',async()=>{
 const jev={ask:async()=>({answers:{choice:{choice:'k_61',confidence:.5,probabilities:{k_61:.5,k_60:.5}}}})};
 const result=await chooseInvoiceAccount({accounts,direction:'purchase',description:'Unclear purchase',groupLabels},jev);
 assert.equal(result.status,'unresolved');assert.equal(result.reason,'ambiguous');assert.equal(result.calls,1);
});

test('the leading parent proceeds to its account choice despite low confidence',async()=>{
 const jev={ask:async(_packet,{node})=>{
  const choice=node.includes('kind')?'k_61':node.includes('parent')?'g_6168':'a_8';
  const probability=node.includes('parent')?.37:.93;
  return {answers:{choice:{choice,confidence:probability,probabilities:{[choice]:probability,NONE:.05}}}};
 }};
 const result=await chooseInvoiceAccount({accounts,direction:'purchase',description:'Transport charge',groupLabels},jev);
 assert.equal(result.status,'selected');assert.equal(result.account_id,8);assert.equal(result.calls,3);
});

for(const [exit,reason] of [['NONE','no_fit'],['AMBIGUOUS','ambiguous']])test(`${exit} as the highest parent score stops before the account choice`,async()=>{
 const jev={ask:async(_packet,{node})=>({answers:{choice:{choice:node.includes('kind')?'k_61':'g_6152',confidence:.5,
  probabilities:node.includes('kind')?{k_61:.9,NONE:.1}:{g_6152:.35,[exit]:.65}}}})};
 const result=await chooseInvoiceAccount({accounts,direction:'purchase',description:'Unknown charge',groupLabels},jev);
 assert.equal(result.status,'unresolved');assert.equal(result.reason,reason);assert.equal(result.calls,2);
});

test('a tied leading parent stops before the account choice',async()=>{
 const jev={ask:async(_packet,{node})=>({answers:{choice:{choice:node.includes('kind')?'k_61':'g_6152',confidence:.5,
  probabilities:node.includes('kind')?{k_61:.9,NONE:.1}:{g_6152:.5,g_6168:.5}}}})};
 const result=await chooseInvoiceAccount({accounts,direction:'purchase',description:'Unclear service',groupLabels},jev);
 assert.equal(result.status,'unresolved');assert.equal(result.reason,'ambiguous');assert.equal(result.calls,2);
});

test('account selection requires an invoice-scoped source and passes only that text',async()=>{
 const without=await selectInvoiceAccount({accounts,direction:'purchase',description:'Towels',sourceText:'Spice rack invoice'},evaluator([]));
 assert.equal(without.reason,'invoice_source_boundary_unavailable');assert.equal(without.calls,0);
 const jev={ask:async(packet,{node})=>{
  assert.deepEqual(packet.state.sourcePart,{pages:[3,4],text:'Towel invoice only'});
  const choice=node.includes('kind')?'k_60':node.includes('parent')?'g_6035':'a_1';
  return {answers:{choice:{choice,confidence:.9,probabilities:{[choice]:.9,NONE:.1}}}};
 }};
 const selected=await selectInvoiceAccount({accounts,direction:'purchase',description:'Towels',sourcePart:{pages:[3,4],text:'Towel invoice only'},groupLabels},jev);
 assert.equal(selected.status,'selected');
});

test('long invoice text reaches Jev without silently dropping later pages',async()=>{
 const sourcePart={pages:[1,2],text:`First page ${'x'.repeat(12000)}\nSecond page software testing`};
 const jev={ask:async(packet,{node})=>{
  assert.ok(packet.state.sourcePart.text.endsWith('Second page software testing'));
  const choice=node.includes('kind')?'k_61':node.includes('parent')?'g_6132':'a_2';
  return {answers:{choice:{choice,confidence:.9,probabilities:{[choice]:.9,NONE:.1}}}};
 }};
 const result=await chooseInvoiceAccount({accounts,direction:'purchase',description:'Software testing',sourcePart,groupLabels},jev);
 assert.equal(result.status,'selected');
});

test('a lower-confidence exact leaf is accepted after leading kind and parent',async()=>{
 const choices=['k_61','g_6152','a_3'],jev={ask:async(_packet,{node})=>{
  const choice=choices.shift(),leaf=node.includes('.account.v3'),probability=leaf?.35:.95;
  return {answers:{choice:{choice,confidence:leaf?.21:.95,probabilities:{[choice]:probability,NONE:leaf?.26:.05}}}};
 }};
 const result=await chooseInvoiceAccount({accounts,direction:'purchase',description:'Train ticket',groupLabels},jev);
 assert.equal(result.status,'selected');assert.equal(result.account_id,3);
 assert.equal(result.leafConfidence,.21);assert.equal(result.leafProbability,.35);assert.equal(result.selectionBasis,'best_fit_within_supported_parent');
 assert.equal(result.decisions.account.confidence,.21);
 assert.equal(result.decisions.account.probabilities.NONE,.26);
});

test('NONE as the highest leaf score remains unresolved',async()=>{
 const choices=['k_61','g_6152','a_3'],jev={ask:async(_packet,{node})=>{
  const choice=choices.shift(),leaf=node.includes('.account.v3');
  return {answers:{choice:{choice,confidence:leaf?.2:.95,probabilities:leaf?{[choice]:.31,NONE:.4}:{[choice]:.95}}}};
 }};
 const result=await chooseInvoiceAccount({accounts,direction:'purchase',description:'Unknown travel charge',groupLabels},jev);
 assert.equal(result.status,'unresolved');assert.equal(result.reason,'no_fit');assert.equal(result.calls,3);
 assert.equal(result.decisions.account.choice,'NONE');
});

test('a uniquely leading leaf is accepted below the former probability floor',async()=>{
 const choices=['k_61','g_6152','a_3'],jev={ask:async(_packet,{node})=>{
  const choice=choices.shift(),leaf=node.includes('.account.v3');
  return {answers:{choice:{choice,confidence:leaf?.1:.8,probabilities:leaf?{[choice]:.29,NONE:.28,AMBIGUOUS:.22,a_10:.21}:{[choice]:.8,NONE:.2}}}};
 }};
 const result=await chooseInvoiceAccount({accounts,direction:'purchase',description:'Travel item',groupLabels},jev);
 assert.equal(result.status,'selected');assert.equal(result.leafProbability,.29);
});

test('AMBIGUOUS as the highest leaf score stops account selection',async()=>{
 const choices=['k_61','g_6152','AMBIGUOUS'],jev={ask:async(_packet,{node})=>{
  const choice=choices.shift(),leaf=node.includes('.account.v3');
  return {answers:{choice:{choice,confidence:.6,probabilities:leaf?{AMBIGUOUS:.6,a_3:.3,NONE:.1}:{[choice]:.8,NONE:.2}}}};
 }};
 const result=await chooseInvoiceAccount({accounts,direction:'purchase',description:'Unclear travel item',groupLabels},jev);
 assert.equal(result.status,'unresolved');assert.equal(result.reason,'ambiguous');assert.equal(result.calls,3);
 assert.equal(result.decisions.account.choice,'AMBIGUOUS');
});

test('even a fully populated four-digit parent stays below the Jev choice limit',async()=>{
 const many=Array.from({length:100},(_,i)=>({id:i+100,code:`6130${String(i).padStart(2,'0')}`,name:`Service ${i}`,account_type:'expense'}));
 const result=await chooseInvoiceAccount({accounts:many,direction:'purchase',description:'Service 99',groupLabels},evaluator(['k_61','g_6130','a_199']));
 assert.equal(result.status,'selected');assert.equal(result.account_id,199);assert.equal(result.calls,3);
});
