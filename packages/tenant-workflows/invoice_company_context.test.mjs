import test from 'node:test';
import assert from 'node:assert/strict';
import {invoiceCompanyContext} from './invoice_company_context.mjs';
function fixture(){
 const hint={source:{mailEventId:'mail'},hint:{kind:'company',text:'Client states software consulting',quote:'We provide software consulting'}};
 const registry={get:()=>({content:JSON.stringify({message:{subject:'Accounting',body:hint.hint.quote}})}),all:()=>[{id:'hint',content:JSON.stringify(hint)}]};
 const services={save(){},rpc:async(model,method)=>{assert.equal(model,'res.partner');return method==='fields_get'?{industry_id:{type:'many2one'}}:[{id:7,industry_id:[9,'IT services']}];}};
 return {company:{id:1,name:'Company',partner_id:[7,'Company']},registry,services,rootId:'mail'};
}
test('native company activity and source-bound current mail hints reach decision context',async()=>{
 const result=await invoiceCompanyContext(fixture());
 assert.deepEqual(result.partnerActivity.industry_id,[9,'IT services']);assert.equal(result.companyHints[0].evidenceKind,'client_statement');
 assert.equal(result.companyHints[0].quote,'We provide software consulting');
});
test('unavailable optional native activity does not abort supported invoice work',async()=>{
 const f=fixture();let saved;f.services.rpc=async()=>{throw Error('Read unavailable')};f.services.save=(_file,d)=>saved=d;
 const result=await invoiceCompanyContext(f);assert.equal(result.name,'Company');assert.equal(saved.message,'Read unavailable');
});
test('hint without an exact current-email quote is excluded, not treated as company fact',async()=>{
 const f=fixture();f.registry.get=()=>({content:JSON.stringify({message:{body:'Different email'}})});
 assert.deepEqual((await invoiceCompanyContext(f)).companyHints,[]);
});
