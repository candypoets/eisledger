// Offline native-operation fixture for serialized payroll stage recovery.
import {mkdtempSync,mkdirSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {hash} from './accounting/mapping/packet.mjs';
const tenant='t1',companyId=1;
const texts={
 employer:`TestCo SARL
RCS B123456
VAT LU12345678
Declarant D999888
Financial year 2026
Currency EUR
Luxembourg standard chart of accounts
Employer registration effective 2026-01-01 to 2026-12-31
CCSS employer matricule 2222222222222
SECUline SEC123
MDE class 2
Occupational health contributions apply
`,
 acd:`ACD employer identifier ACD12345
Valid 2026-01-01 to 2026-12-31
`,
 aaa:`Accident factor 0.85
Valid 2026-01-01 to 2026-12-31
`,
 contract:`Muller Jean
Employee birth 1985-03-17
Employee CCSS matricule 1111111111111
Contract start 2025-06-01
standard Luxembourg employment scheme.
Gross monthly salary 4500
Weekly hours 40
Standard monthly hours 173.33
Adult unqualified worker: standard minimum wage applies
Period start 2026-01-01
Period end 2026-01-31
Paid hours 176
Theoretical hours 174
Scheduled hours 172
`,
 card:`Muller Jean
Card matricule 1111111111111
Valid 2026-01-01 to 2026-12-31
main employment
Tax class 1
Monthly deduction 0
CIS, CO2 credit and CISSM eligibility: yes.
No CIM, no AMVP, no additional allowances or fixed withholding percentage.
`};
const kinds={employer:'employer',acd:'acd_employer',aaa:'aaa_notice',contract:'payroll_inputs',card:'tax_card'};
const documents=Object.entries(texts).map(([key,text])=>({id:`occ_${key}`,kind:kinds[key],messageId:'<m1@x>',receivedAt:'2026-01-05T10:00:00Z',text,sourceSha256:hash(text),textSha256:hash(text),sourcePath:`inbox/m1/${key}.txt`,contentType:'text/plain'}));

const factValues={
 company_name:'TestCo SARL',company_rcs:'B123456',company_vat:'LU12345678',company_declarant:'D999888',company_year:'2026',company_currency:'EUR',company_chart:'Luxembourg standard chart of accounts',
 employer_from:'2026-01-01',employer_to:'2026-12-31',company_ccss:'2222222222222',company_seculine:'SEC123',company_mde:'2',company_health:'Occupational health contributions apply',
 company_acd:'ACD12345',acd_from:'2026-01-01',acd_to:'2026-12-31',company_accident:'0.85',aaa_from:'2026-01-01',aaa_to:'2026-12-31',
 employee_name:'Muller Jean',employee_birth:'1985-03-17',employee_ccss:'1111111111111',
 contract_start:'2025-06-01',contract_scheme:'standard Luxembourg employment scheme.',contract_salary:'4500',contract_weekly:'40',contract_monthly:'173.33',contract_minimum:'Adult unqualified worker: standard minimum wage applies',
 period_start:'2026-01-01',period_end:'2026-01-31',period_paid:'176',period_theoretical:'174',period_scheduled:'172',
 card_employee:'Muller Jean',card_ccss:'1111111111111',card_from:'2026-01-01',card_to:'2026-12-31',card_mode:'main employment',card_class:'1',card_deduction:'0',
 card_credits:'CIS, CO2 credit and CISSM eligibility: yes.',card_exclusions:'No CIM, no AMVP, no additional allowances or fixed withholding percentage.'};
const recordChoices={company:'company_1',employee:'NEW',contract:'NEW',tax_card:'NEW',structure:'structure_3',calendar:'calendar_4'};
const configAnswers={journal:'id_9'};
function makeJev(mode){
 if(mode==='throw')return {ask:async()=>{throw Error('provider down');}};
 if(mode==='empty')return {ask:async()=>({answers:{}})};
 return {ask:async(packet,{node}={})=>{
  const answers={};
  for(const [key,q] of Object.entries(packet.questions)){
   let choice;
   if(key==='evidence_status')choice='sufficient';
   else if(key==='record')choice=recordChoices[node.slice(6)];
   else if(node==='configuration_candidates_with_hierarchy')choice=configAnswers[key]??'NONE';
   else if(factValues[key]!==undefined){
    const want=factValues[key];
    choice=Object.keys(q.criteria).find(k=>!/^(NONE|AMBIGUOUS)$/.test(k)&&q.criteria[k].startsWith(`${want} (`));
    if(!choice)throw Error(`no candidate for ${key}=${want} at ${node}`);
   }else choice='NONE';
   if(!Object.hasOwn(q.criteria,choice))throw Error(`choice ${choice} not in criteria for ${key} at ${node}`);
   answers[key]={type:'choice',choice,probabilities:{[choice]:1}};
  }
  return {answers};
 }};
}

function seedRecords(){return [
 {id:1,model:'res.company',name:'TestCo',company_registry:'B123456',vat:'LU12345678',country_id:[1,'LU'],currency_id:[1,'EUR'],resource_calendar_id:[4,'Std 40h'],lu_payroll_journal_id:false,lu_salary_expense_account_id:false,lu_employer_contribution_expense_account_id:false,lu_net_salary_payable_account_id:false,lu_withholding_payable_account_id:false,lu_social_security_payable_account_id:false,lu_benefit_clearing_account_id:false},
 {id:3,model:'hr.payroll.structure',name:'LU Monthly',code:'LU',company_id:[1,'TestCo']},
 {id:4,model:'resource.calendar',name:'Std 40h',company_id:[1,'TestCo'],hours_per_day:8,active:true},
 {id:9,model:'account.journal',name:'Payroll',code:'PAY',type:'general',company_id:[1,'TestCo']}
];}

function makeRpc({failWrites=false}={}){
 let sourceMessageId='<m1@x>';
 const calls=[],fixture=seedRecords(),store=new Map(),caseFlags={attempt:false,pkg:false};
 const next={ 'hr.employee':9001,'hr.contract':7001,'eisledger.lu.tax.card':7101,'eisledger.authority.document':5001,'hr.payslip':8001,'account.account':6001 };
 const all=model=>[...fixture,...[...(store.get(model)?.values()??[])]].filter(r=>r.model===model);
 const put=(model,rec)=>{if(!store.has(model))store.set(model,new Map());store.get(model).set(rec.id,rec);return rec.id;};
 const rpc=async(model,method,args=[],kwargs={})=>{
  calls.push([model,method]);
  if(failWrites&&['write','create','ingest_document','record_and_apply','action_record'].includes(method)&&model!=='hr.employee')throw Error('synthetic odoo write failure');
  if(method==='fields_get')return model==='account.account'?{company_id:{type:'many2one'}}:{};
  if(model==='eisledger.authority.document'&&method==='describe_application')return {};
  if(method==='search_read'){
   const domain=args[0]??[];
   const match=r=>domain.every(([f,op,v])=>{const a=Array.isArray(r[f])?r[f][0]:r[f];return op==='in'?v.includes(a):a===v;});
   let recs=all(model).filter(match);
   if(Number.isInteger(kwargs.limit))recs=recs.slice(0,kwargs.limit);
   return recs.map(r=>({...r}));
  }
  if(method==='read'){
   const [ids,fields]=args;
   return ids.map(id=>{const r=all(model).find(x=>x.id===id);return r?Object.fromEntries(['id',...(fields??[])].filter((f,i,s)=>s.indexOf(f)===i&&Object.hasOwn(r,f)).map(f=>[f,r[f]])):null;}).filter(Boolean);
  }
  if(method==='create'){
   const values=args[0],id=next[model]??(next[model]=10001);next[model]=id+1;
   const rec={...values,id,model};
   if(model==='hr.employee')rec.company_id=[values.company_id,'TestCo'];
   return put(model,rec);
  }
  if(method==='write'){
   const [ids,values]=args;
   for(const id of ids){const r=all(model).find(x=>x.id===id);if(r)Object.assign(r,values);}
   return true;
  }
  if(method==='ingest_document')return put(model,{...args[0],company_id:[args[0].company_id,'TestCo'],id:next[model]++,model,state:'draft'});
  if(method==='record_and_apply'){
   const [docIds,target,vals,ids]=args;
   for(const d of docIds){const doc=all(model).find(x=>x.id===d);if(doc)doc.state='recorded';}
   if(target==='res.company'){for(const id of ids??[]){const r=all(target).find(x=>x.id===id);if(r)Object.assign(r,vals);}return {model:target,ids:ids??[]};}
   const id=next[target]??(next[target]=20001);next[target]=id+1;put(target,{...vals,id,model:target,state:'draft'});
   return {model:target,ids:[id]};
  }
  if(method==='action_record'){for(const id of args[0]){const r=all(model).find(x=>x.id===id);if(r)r.state='recorded';}return true;}
  if(model==='hr.payslip'&&method==='onchange_employee')return true;
  if(model==='eisledger.lu.payroll.case'){
   if(method==='ensure_period_cases'){sourceMessageId=args[2];return {cases:[{case_id:101}],issues:[],run_id:55};}
   if(method==='inspect')return {cases:[{id:101,company_id:1,employee_id:9001,period:{from:'2026-01-01',to:'2026-01-31'},source_message_id:sourceMessageId,run_id:55,request_key:'rk-101',payslip:all('hr.payslip')[0]?{id:all('hr.payslip')[0].id,state:caseFlags.attempt?'done':'draft'}:null,preparation_state:caseFlags.attempt?'prepared':'new',...(caseFlags.attempt?{latest_attempt:{id:'att-1',payload_sha256:'dg-1'},expert_review_readiness:'ready'}:{}),...(caseFlags.pkg?{latest_review_package:{id:909,payload_sha256:'pk-1'}}:{})}]};
   if(method==='prepare_maximally'){caseFlags.attempt=true;return {cases:[{attempt_id:'att-1',attempt_digest:'dg-1'}]};}
   if(method==='build_review_package'){caseFlags.pkg=true;return {cases:[{case_id:101,package:{id:909}}]};}
  }
  throw Error('unexpected rpc '+model+' '+method);
 };
 // Seed the review package record used by the preparation identity loop.
 put('eisledger.lu.payroll.review.package',{id:909,model:'eisledger.lu.payroll.review.package',name:'PKG-0009',case_id:[101,'case'],state:'built',payload_sha256:'pk-1'});
 return {rpc,calls};
}

function makeWorkspace(){
 const workspace=mkdtempSync(join(tmpdir(),'payroll-diff-'));
 for(const d of documents){
  const dest=join('archive','jev-mapping',d.sourceSha256,d.sourcePath.split('/').at(-1));
  mkdirSync(join(workspace,dest,'..'),{recursive:true});
  writeFileSync(join(workspace,dest),d.text);
 }
 return workspace;
}

export {tenant,companyId,documents,makeJev,makeRpc,makeWorkspace};
