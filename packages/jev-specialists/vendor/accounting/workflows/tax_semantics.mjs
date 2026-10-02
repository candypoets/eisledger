// Explain abbreviations only for positively identified installed templates.
// This is candidate context, not a tax rule, rate calculation or ledger write.
// Odoo's naming reference: https://www.odoo.com/forum/help-1/tax-codes-in-luxemburg-186098
// Template identities: odoo/odoo 18.0 addons/l10n_lu/data/template/account.tax-lu.csv
const rid=value=>Array.isArray(value)?value[0]:value;
export async function describeInstalledTaxes({taxes,rpc,companyId}){
 const candidates=taxes.filter(t=>rid(t.company_id)===companyId&&t.amount_type==='percent'&&
  ['purchase','sale'].includes(t.type_tax_use)&&/^\d+% [GS]$/.test(t.name));
 if(!candidates.length)return taxes;
 const bindings=await rpc('ir.model.data','search_read',[[['model','=','account.tax'],['module','=','account'],['res_id','in',candidates.map(t=>t.id)]]],{fields:['module','name','res_id'],limit:501});
 // An incomplete identity query cannot establish template provenance.
 if(bindings.length>500)return taxes;
 return taxes.map(t=>{
  if(!candidates.includes(t))return t;
  const matches=bindings.filter(b=>b.module==='account'&&b.res_id===t.id);
  if(matches.length!==1)return t;
  const binding=matches[0],match=binding.name.match(/^(\d+)_lu_(?:2011|2015)_tax_([AV])([BP])-PA-(\d+)$/);
  if(!match||Number(match[1])!==companyId)return t;
  const use=match[2]==='A'?'purchase':'sale',supply=match[3]==='B'?'goods':'services';
  if(t.type_tax_use!==use||t.amount!==Number(match[4])||t.name!==`${match[4]}% ${supply==='goods'?'G':'S'}`||
   (t.tax_scope&&t.tax_scope!==(supply==='goods'?'consu':'service')))return t;
  return {...t,templateMeaning:`Domestic ${use} of ${supply}. Native amount, repartition and applicable fiscal-position conditions still govern.`,
   templateReference:`account.${binding.name}`};
 });
}

// Numeric tax tags alone hide the treatment (e.g. ordinary receipts versus
// private use). Read the installed report's own labels and ancestry; do not
// invent a tax rule or translate a code from its rate.
export async function describeTaxTags({tags,rpc,countryId}){
 if(!tags.length||!Number.isSafeInteger(countryId))return tags;
 const models=await rpc('ir.model','search_read',[[['model','in',['account.report','account.report.line','account.report.expression']]]],{fields:['model'],limit:4});
 if(!['account.report','account.report.line','account.report.expression'].every(name=>models.some(m=>m.model===name)))return tags;
 const reports=await rpc('account.report','search_read',[[['country_id','=',countryId]]],{fields:['id','name','country_id'],limit:51});
 if(!reports.length||reports.length>50||reports.some(r=>rid(r.country_id)!==countryId))return tags;
 const lines=await rpc('account.report.line','search_read',[[['report_id','in',reports.map(r=>r.id)]]],{fields:['name','parent_id','report_id'],limit:1001});
 if(lines.length>1000)return tags;
 const formulas=[...new Set(tags.map(t=>t.name.replace(/^[+-]/,'')))];
 const expressions=await rpc('account.report.expression','search_read',[[['report_line_id','in',lines.map(l=>l.id)],['engine','=','tax_tags'],['formula','in',formulas]]],{fields:['formula','report_line_id'],limit:1001});
 if(expressions.length>1000)return tags;
 const byId=new Map(lines.map(l=>[l.id,l]));
 return tags.map(tag=>{
  const meanings=[];
  for(const expression of expressions.filter(e=>e.formula===tag.name.replace(/^[+-]/,''))){
   const path=[],seen=new Set();let id=rid(expression.report_line_id),reportId=null,valid=true;
   while(id){
    const line=byId.get(id);
    if(!line||seen.has(id)||(reportId&&rid(line.report_id)!==reportId)){valid=false;break;}
    seen.add(id);reportId=rid(line.report_id);path.unshift(line.name);id=rid(line.parent_id);
   }
   const report=reports.find(r=>r.id===reportId);
   if(valid&&path.length&&report)meanings.push({reportId,lineId:rid(expression.report_line_id),path:[report.name,...path]});
  }
  return meanings.length?{...tag,nativeReportMeaning:meanings}:tag;
 });
}
