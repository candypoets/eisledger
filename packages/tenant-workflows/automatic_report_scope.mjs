// Calendar scheduling from configured Odoo fiscal boundaries, not accounting
// calculations. Odoo retains all report amounts, tax calculations and rounding.
const iso=d=>d.toISOString().slice(0,10);
const validDate=value=>typeof value==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(value)&&Number.isFinite(Date.parse(value))&&iso(new Date(value))===value;
export function fiscalPeriodFor(day,company){
 const month=Number(company.fiscalyear_last_month),lastDay=Number(company.fiscalyear_last_day);
 if(!validDate(day)||!Number.isInteger(month)||month<1||month>12||!Number.isInteger(lastDay)||lastDay<1||lastDay>31)throw Error('report_fiscal_calendar_required');
 const endFor=year=>new Date(Date.UTC(year,month-1,Math.min(lastDay,new Date(Date.UTC(year,month,0)).getUTCDate())));
 let year=Number(day.slice(0,4));if(day>iso(endFor(year)))year++;
 return {period_start:iso(new Date(endFor(year-1).getTime()+86400000)),period_end:iso(endFor(year))};
}
export async function automaticReportScopes({rpc,companyId,kind}){
 const fields=await rpc('res.company','fields_get',[],{attributes:['type']});
 const names=['name','fiscalyear_last_day','fiscalyear_last_month','l10n_lu_vat_filing_regime'].filter(f=>fields[f]);
 const [company]=await rpc('res.company','read',[[companyId],names]);
 const rows=await rpc('account.move','search_read',[[['company_id','=',companyId],['state','=','posted']]],{fields:['date'],order:'date,id',limit:10001});
 if(rows.length>10000)return {reason:'report_activity_candidate_limit',owner:'internal_workflow'};
 if(!rows.length)return {scopes:[],reason:'no_posted_activity',company};
 const dates=[...new Set(rows.map(r=>r.date))];
 if(dates.some(d=>!validDate(d)))return {reason:'report_activity_date_invalid',owner:'internal_workflow'};
 const provenance={source:'verified_odoo_ledger_activity',companyId,companyConfiguration:company};
 if(kind==='year_end'){
  const established=await rpc('lu.annual.accounts','search_read',[[['company_id','=',companyId]]],{fields:['period_start','period_end'],limit:101});
  if(established.length>100)return {reason:'report_scope_candidate_limit',owner:'internal_workflow'};
  const periods=new Map();
  for(const day of dates){
   const known=[...new Map(established.filter(p=>p.period_start<=day&&p.period_end>=day).map(p=>[JSON.stringify([p.period_start,p.period_end]),p])).values()];
   if(known.length>1)return {reason:'report_period_ambiguous',owner:'internal_review'};
   let period;try{period=known.length?{period_start:known[0].period_start,period_end:known[0].period_end}:fiscalPeriodFor(day,company);}catch{return {reason:'report_fiscal_calendar_required',owner:'internal_workflow'};}
   periods.set(JSON.stringify(period),period);
  }
  return {scopes:[...periods.values()],provenance,company};
 }
 const frequency=company.l10n_lu_vat_filing_regime;
 if(frequency==='annual_only')return {reason:'annual_vat_requires_annual_report_adapter',owner:'internal_workflow',provenance,company};
 if(!['monthly','quarterly'].includes(frequency))return {reason:'filing_frequency_required',owner:'client',request:'Please confirm whether you file VAT monthly or quarterly.',provenance,company};
 const existing=await rpc('lu.vat.declaration','search_read',[[['company_id','=',companyId]]],{fields:['period_start','period_end','filing_frequency','accounting_regime'],limit:1001});
 if(existing.length>1000)return {reason:'report_scope_candidate_limit',owner:'internal_workflow'};
 const defaults=await rpc('lu.vat.declaration','default_get',[['accounting_regime']]);
 const periods=new Map(),step=frequency==='monthly'?1:3;
 for(const day of dates){
  const year=Number(day.slice(0,4)),month=Number(day.slice(5,7))-1,startMonth=Math.floor(month/step)*step;
  const period_start=iso(new Date(Date.UTC(year,startMonth,1))),period_end=iso(new Date(Date.UTC(year,startMonth+step,0)));
  const matches=existing.filter(p=>p.period_start===period_start&&p.period_end===period_end);
  const regimes=[...new Set(matches.map(p=>p.accounting_regime))];
  if(matches.some(p=>p.filing_frequency!==frequency)||regimes.length>1)return {reason:'vat_filing_configuration_conflict',owner:'internal_review'};
  const accounting_regime=regimes[0]??defaults.accounting_regime;
  if(!['cash','accrual'].includes(accounting_regime))return {reason:'vat_accounting_regime_required',owner:'client',request:'Please confirm whether sales VAT is accounted for on invoices or collections.',provenance,company};
  const period={period_start,period_end,filing_frequency:frequency,accounting_regime};periods.set(JSON.stringify(period),period);
 }
 provenance.accountingRegimeDefault=defaults.accounting_regime;
 return {scopes:[...periods.values()],provenance,company};
}
