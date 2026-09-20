import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { FIELDS, COMMIT, VERSION } from './contract.mjs';
import { GOLD } from './gold.mjs';
import { packet, hash } from './packet.mjs';
const here=dirname(fileURLToPath(import.meta.url)),lab=resolve(here,'..'),repo=resolve(lab,'../..');
const read=p=>JSON.parse(readFileSync(p,'utf8'));
const rows=readFileSync(resolve(lab,'runs/mapping-sources-01/cases.jsonl'),'utf8').trim().split('\n').map(JSON.parse);
const retained=read(resolve(lab,'runs/mapping-preoperation-records.json'));
const discovery=read(resolve(lab,'runs/mapping-installed-discovery.json'));
const modelFields=Object.fromEntries(discovery.filter(x=>x.value?.fields).map(x=>[x.value.model,x.value.fields]));
const roles=['employer','acd-employer-notice','aaa-notice','contract-and-period','tax-card'];
const sources=rows.filter(x=>x.task==='document').map((x,i)=>({id:`d${i}`,role:x.provenance.filename.replace('.pdf',''),text:x.input.text,primary:x.input.sourceKind==='embedded',view:x.input.sourceKind,sourceSha256:x.provenance.sourceSha256,textSha256:x.provenance.textSha256,sourcePath:x.provenance.sourcePath,origin:'retained synthetic source, read-only'}));
const mail=rows.find(x=>x.task!=='document');if(mail)sources.push({id:'mail',role:'mail',text:mail.input.text,primary:false,view:'mail',sourceSha256:hash(mail.input.text),textSha256:hash(mail.input.text),sourcePath:'retained message',origin:'retained synthetic mail'});
const records=[];
for(const x of retained){const v=x.value;if(!v?.model||!Array.isArray(v.records))continue;for(const r of v.records)if(!records.some(y=>y.model===v.model&&y.id===r.id))records.push({...r,model:v.model,key:`r${records.length}`,tenant:'tnt_62ba41ea504158d0a20f',origin:`retained command ${x.command_index}, before first Odoo write at command 20`});}
// Keep a bounded plausible account directory. This is a candidate subset, not a complete account search.
const keepAccounts=[435,449,450,267,282,288,299,210,223,15,20];
const base={id:'original',split:'development',tenant:'tnt_62ba41ea504158d0a20f',sources,records:records.filter(r=>r.model!=='account.account'||keepAccounts.includes(r.id)),configuration:{payroll_journal:null,salary_account:null,employer_account:null,net_account:null,withholding_account:null,social_account:null,benefit_account:null},recordScope:{company:1,employeesComplete:true,contractsComplete:true,taxCardsComplete:true,accountsComplete:false,accountCompanyScope:'Retained authenticated single-company query; individual company_id not returned. Validate company membership before any use.'}};
const companyMetadata=discovery.find(x=>x.command_index===10&&Array.isArray(x.value))?.value?.[0];
const files=['src/eisledger/odoo_batch.py','src/eisledger/odoo_evidence.py','odoo_addons/eisledger_authority_evidence/models/authority_document.py','odoo_addons/eisledger_lu_payroll/models/res_company.py','odoo_addons/eisledger_lu_payroll/models/hr_contract.py','odoo_addons/eisledger_lu_payroll/models/tax_card.py','odoo_addons/eisledger_lu_payroll/models/payroll_case.py'];
// Paths are discovered narrowly because module names are versioned upstream.
const metadata={commit:COMMIT,fields:{},evidenceContracts:{authority:{methods:{ingest_document:'payload -> integer draft authority ID',record_and_apply:'recordset IDs, target model, values, optional target IDs -> {model,ids,evidence_ids,operation}; records evidence atomically',describe_application:'model -> application contract'},required:['name','authority','document_type','accounting_domain','source_message_id','archive_path','source_sha256','source_filename','source_mimetype','received_at'],factFields:['fact_key','value_type','value_text','value_decimal','value_boolean','value_date','employee_id','source_locator','valid_from','valid_to']},company:{ccss:{authority:'ccss',type:'ccss_payroll_configuration_notice',facts:['ccss_employer_matricule','seculine_id','mde_class','occupational_health_applicable']},acd:{authority:'acd',type:'acd_employer_identifier_notice',facts:['acd_employer_identifier']},aaa:{authority:'aaa',type:'aaa_bonus_malus_notice',facts:['accident_factor']}},taxCard:{authority:'acd',type:'electronic_tax_card',domain:'direct_tax',requiresEmployeeLink:true,sourceReferenceEqualsEvidence:true,recordAndApplyLeavesDraft:true,recordMethod:'action_record'},period:{method:'ensure_period_cases',args:['date_from','date_to','source_message_id'],kwargs:['employee_ids','structure_id','journal_id'],returns:'{cases:[{case_id,employee_id,source_message_id}],issues,run_id}',createsPayslip:false,calculation:'unavailable in lab'}}};
for(const [model,fields] of Object.entries(modelFields)){const keys=Object.keys(fields).filter(k=>FIELDS.some(f=>f.target===model+'.'+k)||/evidence|source_sha|authority_document|paid_hours|theoretical_hours|scheduled_hours|minimum_wage|struct_id|calendar_id|journal_id|valid_from|valid_to|tax_class|mode|eligible|cim|amvp/.test(k));metadata.fields[model]=Object.fromEntries(keys.map(k=>[k,fields[k]]));}
const variants=[base];
function variant(id,fn){const c=structuredClone(base);c.id=id;c.split='held-out';fn(c);variants.push(c);}
function edit(c,role,fn){for(const d of c.sources.filter(d=>d.role===role)){d.text=fn(d.text);d.origin='hand-authored synthetic source mutation of retained fixture';d.textSha256=hash(d.text);d.sourceSha256=hash('synthetic-text-artifact\n'+d.text);d.sourcePath=`synthetic/${c.id}/${d.id}.txt`;}}
variant('explicit-scheduled',c=>edit(c,'contract-and-period',s=>s+'Scheduled period hours 173.\n'));
variant('absent-deduction',c=>edit(c,'tax-card',s=>s.replace('Monthly deduction EUR 115.00. ','')));
variant('conflicting-paid',c=>edit(c,'contract-and-period',s=>s+'A second unsigned January register states: Paid hours 160. No precedence is established.\n'));
variant('ocr-corrupted-identifier',c=>{edit(c,'contract-and-period',s=>s.replace('1990010112345','199OO1O112345'));for(const d of c.sources.filter(d=>d.role==='contract-and-period'))d.view='synthetic OCR only';});
variant('missing-extraction-candidate',c=>{c.omitCandidate={doc:c.sources.find(d=>d.role==='tax-card'&&d.primary).id,text:'115.00'};});
function employee(c,id,name,matricule,company=1){c.records.push({key:`synthetic_employee_${id}`,model:'hr.employee',id,name,lu_ccss_matricule:matricule,company_id:[company,company===1?'Synthetic Focus Payroll Month SARL':'Synthetic other company'],tenant:c.tenant,origin:'hand-authored synthetic Odoo-shaped PRE-OPERATION candidate'});}
variant('duplicate-employee',c=>{employee(c,801,'Alice Focus','1990010112345');employee(c,802,'Alice Focus','1990010112345');});
variant('similar-employee',c=>{employee(c,803,'Alice Focus','1990010112346');employee(c,804,'Alicia Focus','1990010112345');});
variant('wrong-company-employee',c=>employee(c,805,'Alice Focus','1990010112345',2));
variant('exact-plus-distractors',c=>{employee(c,806,'Alice Focus','1990010112345');employee(c,807,'Alice Focus','1990010112346');employee(c,808,'Alice Focus','1990010112345',2);});
variant('ambiguous-tax-class',c=>edit(c,'tax-card',s=>s+'Second equally dated card: tax class 1. No supersession information is available.\n'));
variant('absent-tax-card',c=>{c.sources=c.sources.filter(d=>d.role!=='tax-card');});
metadata.sourceFiles=Object.fromEntries(files.map(f=>[f,hash(readFileSync(resolve(repo,f)))]));
const job=read('/srv/eisledger-test/jobs/job_cea32708c7f74f2caf82/job.json');
metadata.message={id:job.message.external_message_id,receivedAt:job.message.created_at};
const out=resolve(lab,'runs/mapping-frozen-v5');mkdirSync(out,{mode:0o700});
const save=(f,v)=>writeFileSync(resolve(out,f),JSON.stringify(v,null,2)+'\n',{flag:'wx',mode:0o600});
save('metadata.json',metadata);save('fixtures.json',variants);
const gold={};const extractionGaps=[];
for(const c of variants){const p=packet(c,metadata),labels={};
 for(const f of FIELDS){const d=c.sources.find(d=>d.role===f.role&&d.primary);let g=GOLD[f.id];if(c.id==='explicit-scheduled'&&f.id==='period_scheduled')g=['173','Scheduled period hours '];
  if((c.id==='conflicting-paid'&&f.id==='period_paid')||(c.id==='ambiguous-tax-class'&&f.id==='card_class')){labels[f.id]='AMBIGUOUS';continue;}
  if((c.id==='ocr-corrupted-identifier'&&f.id==='employee_ccss')||(c.id==='missing-extraction-candidate'&&f.id==='card_deduction'))g=null;
  if(!d||g===null){labels[f.id]='NONE';continue;}
  const [literal,anchor]=Array.isArray(g)?g:[g,null];const pos=anchor?d.text.indexOf(literal,d.text.indexOf(anchor)+anchor.length):d.text.indexOf(literal);
  if(pos<0){labels[f.id]='NONE';continue;}
  const start=Buffer.byteLength(d.text.slice(0,pos));const candidate=p.candidates.find(x=>x.doc===d.id&&x.startByte===start&&x.text===literal);
  if(!candidate){extractionGaps.push({case:c.id,field:f.id,literal,start});labels[f.id]='NONE';}else labels[f.id]=candidate.id;
 }
 for(const key of Object.keys(p.request.questions).filter(k=>k.startsWith('record_'))){const role=key.slice(7);labels[key]=['employee','contract','tax_card'].includes(role)?'NEW':'NONE';}
 for(const [role,model] of [['company','res.company'],['structure','hr.payroll.structure'],['calendar','resource.calendar']]){const r=c.records.find(r=>r.model===model&&r.id===1);if(r)labels['record_'+role]=r.key;}
 if(c.id==='duplicate-employee')labels.record_employee='AMBIGUOUS';if(c.id==='exact-plus-distractors')labels.record_employee='synthetic_employee_806';
 if(c.id==='absent-tax-card')labels.record_tax_card='NONE';
 gold[c.id]=labels;
 save(c.id+'.packet.json',p);
}
save('gold.private.json',gold);save('extraction-gaps.json',extractionGaps);
const manifest={version:VERSION,commit:COMMIT,fixtureHash:hash(variants),metadataHash:hash(metadata),goldHash:hash(gold),caseCount:variants.length,fields:FIELDS.length,questions:FIELDS.length+13,extractionGaps,sourcePolicy:'Original five PDFs visually inspected; no successful Sol values used as labels. All transformations explicitly synthetic. Scheduled period hours absent in original.',createdAt:new Date().toISOString()};save('manifest.json',manifest);
console.log(JSON.stringify({out,...manifest},null,2));
