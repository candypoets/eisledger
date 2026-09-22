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
