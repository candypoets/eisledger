const id=value=>Array.isArray(value)?value[0]:value;

// One vote per posted invoice per account or tax. A large itemized invoice
// must not dominate the tenant's ordinary choices merely by having many lines.
export async function recentInvoiceChoices({rpc,companyId,direction,accounts,taxes}){
 const moveTypes=direction==='purchase'?['in_invoice','in_refund']:['out_invoice','out_refund'];
 const allowedAccounts=new Set(accounts.map(row=>row.id)),allowedTaxes=new Set(taxes.map(row=>row.id));
 const rows=await rpc('account.move.line','search_read',[[
  ['company_id','=',companyId],['move_id.state','=','posted'],['move_id.move_type','in',moveTypes],
 ]],{fields:['move_id','account_id','tax_ids','display_type'],order:'id desc',limit:1001});
 const accountVotes=new Set(),taxVotes=new Set(),moves=new Set();
 for(const row of rows.slice(0,1000)){
  if(row.display_type&&!['product'].includes(row.display_type))continue;
  const move=id(row.move_id),account=id(row.account_id);
  if(!Number.isSafeInteger(move)||!allowedAccounts.has(account))continue;
  moves.add(move);accountVotes.add(`${move}:${account}`);
  for(const tax of row.tax_ids??[])if(allowedTaxes.has(tax))taxVotes.add(`${move}:${tax}`);
 }
 const count=votes=>Object.fromEntries([...votes].reduce((counts,key)=>{
  const choice=Number(key.split(':')[1]);counts.set(choice,(counts.get(choice)??0)+1);return counts;
 },new Map()));
 return {accounts:count(accountVotes),taxes:count(taxVotes),invoiceCount:moves.size,source:'posted_odoo_invoice_lines'};
}
