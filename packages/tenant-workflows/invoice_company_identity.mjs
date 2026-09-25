const compact=value=>String(value??'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,'');
const placeholder=value=>!value||/^company name pending verification$/i.test(value)||/^eisledger tenant tnt_[a-z0-9]+$/i.test(value);
export async function applyInvoiceCompanyIdentity({identity,services,withLock=async(_key,run)=>run()}){
 if(!identity)return {status:'not_supplied'};
 return withLock(`company-identity:${services.companyId}`,async()=>{
  const [current]=await services.rpc('res.company','read',[[services.companyId],['name','vat']]);
  if(!current||current.id!==services.companyId)throw Error('Tenant company identity unavailable');
  if(placeholder(current.name)||compact(current.name)!==compact(identity.name))return {status:'unverified_company_name',currentName:current.name};
  if(current.vat)return {status:compact(current.vat)===compact(identity.vat)?'existing':'conflict',currentVat:current.vat};
  const values={vat:identity.vat};
  if(await services.rpc('res.company','write',[[services.companyId],values])!==true)throw Error('Tenant VAT write failed');
  const [readback]=await services.rpc('res.company','read',[[services.companyId],['name','vat']]);
  if(!readback||readback.id!==services.companyId||readback.vat!==identity.vat||compact(readback.name)!==compact(identity.name))throw Error('Tenant VAT readback mismatch');
  return {status:'updated',companyId:services.companyId,name:readback.name,vat:readback.vat,evidence:identity.evidence};
 });
}
