// Describe installed Odoo tax effects. This is configuration context, not
// evidence that a particular invoice qualifies for the treatment.
const nonempty=value=>typeof value==='string'&&value.trim()?value.trim():null;

export function describeTaxCode(tax,{repartitions=[],tags=[],moveType='in_invoice'}={}){
 const field=moveType?.endsWith('_refund')?'refund_repartition_line_ids':'invoice_repartition_line_ids';
 const byLine=new Map(repartitions.map(line=>[line.id,line]));
 const byTag=new Map(tags.map(tag=>[tag.id,tag]));
 const reporting=(tax[field]??[]).flatMap(lineId=>{
  const line=byLine.get(lineId);
  if(!line)return [];
  return [{kind:line.repartition_type,factorPercent:line.factor_percent,
   ledgerAccount:Array.isArray(line.account_id)?{id:line.account_id[0],name:line.account_id[1]}:null,
   ecdf:(line.tag_ids??[]).flatMap(tagId=>{
    const tag=byTag.get(tagId);
    return (tag?.nativeReportMeaning??[]).map(meaning=>({box:tag.name??null,reportId:meaning.reportId??null,
     path:Array.isArray(meaning.path)?meaning.path:[]}));
   })}];
 });
 const meaning=nonempty(tax.templateMeaning)??nonempty(tax.description);
 const reportLabels=reporting.flatMap(line=>line.ecdf.flatMap(tag=>tag.path)).join(' ');
 const treatment=/intra.community acquisitions of goods/i.test(reportLabels)?'Odoo treats this as an EU acquisition of goods and records both VAT due and input VAT':
  /supply of services for which the customer is liable/i.test(reportLabels)&&/reverse charge/i.test(reportLabels)?'Odoo makes the customer account for VAT on services and records the configured input VAT':
  /invoiced by other taxable persons/i.test(reportLabels)?'Odoo records VAT invoiced by the supplier as input VAT':null;
 const effects=reporting.flatMap(line=>line.ecdf.map(tag=>{
  const label=tag.path.filter(part=>!/^Sections?\s+[IVX,\s]+$/i.test(part)&&!(/^[IVX]+\./.test(part))).join(' / ')||'unlabelled return box';
  const details=[tag.box,line.kind,line.ledgerAccount?.name].filter(Boolean);
  return details.length?`${label} [${details.join('; ')}]`:label;
 }));
 return {id:tax.id,label:tax.name,direction:tax.type_tax_use,ratePercent:tax.amount,
  active:tax.active!==false,meaning,scope:nonempty(tax.templateMeaning)??nonempty(tax.tax_scope),
  templateReference:nonempty(tax.templateReference),treatment,reporting,
  explanation:[tax.name,meaning,treatment,effects.length?`Odoo VAT return: ${effects.join('; ')}`:null].filter(Boolean).join('; ')};
}
