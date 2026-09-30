// Company context is read-only native metadata plus explicitly attributed mail
// claims. Company activity informs a supply interpretation, never tax entitlement.
export const invoiceCompanyFields=['street','street2','zip','city','state_id','partner_id',
 'industry_id','nace_id','nace_code','business_activity','l10n_lu_nace_id'];

export async function invoiceCompanyContext({company,services,registry,rootId}){
 const result={...company};
 const partnerId=Array.isArray(company.partner_id)?company.partner_id[0]:company.partner_id;
 if(Number.isSafeInteger(partnerId)){
  try{
   const schema=await services.rpc('res.partner','fields_get',[],{attributes:['type']});
   const fields=['industry_id','nace_id','nace_code','business_activity','l10n_lu_nace_id'].filter(key=>schema[key]);
   if(fields.length){
    const [partner]=await services.rpc('res.partner','read',[[partnerId],fields]);
    if(partner?.id===partnerId)result.partnerActivity={model:'res.partner',id:partnerId,
     ...Object.fromEntries(fields.filter(key=>partner[key]).map(key=>[key,partner[key]]))};
   }
  }catch(error){services.save('invoice-company-context-error.json',{message:error.message});}
 }
 const message=registry.get('SELECT content FROM domain_events WHERE id=?',rootId);
 const source=message?JSON.parse(message.content).message:null;
 const text=source?`${source.subject??''}\n${source.body??''}`:'';
 result.companyHints=registry.all("SELECT id,content FROM domain_events WHERE kind='hint.company' AND root_id=? ORDER BY rowid",rootId)
  .map(row=>({id:row.id,content:JSON.parse(row.content)}))
  .filter(row=>row.content.hint?.kind==='company'&&row.content.source?.mailEventId===rootId&&
   row.content.hint.quote&&text.includes(row.content.hint.quote))
  .map(row=>({eventId:row.id,source:row.content.source,text:row.content.hint.text,quote:row.content.hint.quote,
   evidenceKind:'client_statement'}));
 return result;
}
