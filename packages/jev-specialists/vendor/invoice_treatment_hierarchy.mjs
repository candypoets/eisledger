import {chooseInvoiceAccount} from './invoice_account_hierarchy.mjs';
import {chooseInvoiceTax} from './invoice_tax_selection.mjs';

// Account -> native tax handoff for one source-scoped invoice line.
export async function chooseInvoiceLineTreatment(input,jev){
 const account=await chooseInvoiceAccount({accounts:input.accounts,direction:input.direction,description:input.line?.description?.value??null,
  sourcePart:input.accountSourcePart??input.sourcePart,invoiceEvidence:input.accountInvoiceEvidence??null,company:input.company,clientRequest:input.clientRequest??null,groupLabels:input.groupLabels??{}},jev);
 if(account.status!=='selected')return {status:'unresolved',stage:'account',reason:account.reason,account,calls:account.calls};
 const selectedAccount=input.accounts.find(row=>row.id===account.account_id);
 const tax=await chooseInvoiceTax({...input,account:selectedAccount,
  accountDefaultTaxIds:selectedAccount.tax_ids??input.accountDefaultTaxIds??[],
  companyDefaultTaxId:Array.isArray(input.company?.account_purchase_tax_id)?input.company.account_purchase_tax_id[0]:input.companyDefaultTaxId},jev);
 if(tax.status!=='selected')return {status:'unresolved',stage:'tax',reason:tax.reason??tax.status,account,tax,calls:account.calls+tax.calls};
 return {status:'selected',account_id:account.account_id,tax_id:tax.tax_id,tax_disposition:tax.tax_disposition??'native',
  account,tax,calls:account.calls+tax.calls};
}
