import {numericInput} from './accounting/workflows/values.mjs';
import {currentBankHints} from './bank_hints.mjs';
import {executionServices,requireRpc,rid} from './accounting_services.mjs';
import {validateInvoiceSettlement} from './invoice_settlement_interpreter.mjs';

export const paymentDifferenceDependencies=Object.freeze(['hint.bank','payments.updated','document.archived']);

// The immutable content retains the identified invoice/payment pair. A later
// bank hint supplies current-run evidence; it does not redo payment matching.
export async function invoicePaymentDifference(ctx){
 const {moveId,bankLineId,itemIds,relationship}=ctx.event.content;
 const companyId=ctx.registry.identity.companyId;
 const services=executionServices(ctx,requireRpc(ctx),ctx.services.withLock,'payment-difference');
 const rpc=services.rpc;
 const [invoice]=await rpc('account.move','read',[[moveId],['ref','state','move_type','company_id','partner_id','currency_id','amount_residual','payment_state']]);
 const [payment]=await rpc('account.bank.statement.line','read',[[bankLineId],['company_id','payment_ref','date','amount','currency_id','foreign_currency_id','amount_currency','is_reconciled','move_id']]);
 if(!invoice||!payment||rid(invoice.company_id)!==companyId||rid(payment.company_id)!==companyId)
  ctx.fail('payment_difference_identity_mismatch',{owner:'internal_review'});
 const complete=(result,evidence=[],settled=invoice)=>{
  ctx.enqueue(`${ctx.event.kind.split('.')[0]}.reconciled`,{status:result.status,moveId,invoiceRef:invoice.ref,bankLineId,relationship,reconciliation:result,settled,records:[{model:'account.move',id:moveId,state:'posted',ref:invoice.ref,payment_state:settled.payment_state,amount_residual:settled.amount_residual}]},
   {tags:{run_id:ctx.services.runId,resolved_event_id:ctx.event.id,unblocked_by:evidence}});ctx.finalize();
 };
 if(invoice.state!=='posted')ctx.park('invoice_not_posted',{owner:'internal_review'});
 if(payment.is_reconciled){
  // An unrelated bank allocation must never stand in for this invoice match.
  const links=await rpc('account.partial.reconcile','search_read',[[['company_id','=',companyId],'|','&',['debit_move_id','in',itemIds],['credit_move_id.move_id','=',rid(payment.move_id)],'&',['credit_move_id','in',itemIds],['debit_move_id.move_id','=',rid(payment.move_id)]]],{fields:['id'],limit:1});
  if(links.length&&invoice.amount_residual===0){complete({status:'already_reconciled'});return;}
  ctx.park('saved_payment_relationship_changed',{owner:'internal_review'});
 }
 if(invoice.amount_residual===0)ctx.park('saved_payment_relationship_changed',{owner:'internal_review'});
 const kwargs={allow_cross_currency:rid(payment.currency_id)!==rid(invoice.currency_id)};
 const plan=await rpc('account.bank.statement.line','eisledger_reconcile_selected',[[bankLineId],itemIds],kwargs);
 if(plan.status==='reconciled_native'){
  const [check]=await rpc('account.move','read',[[moveId],['amount_residual','payment_state']]);
  if(check?.amount_residual!==0)ctx.park('partially_reconciled_awaiting_remainder',{owner:'internal_review',reconciliation:plan});
  complete(plan,[],{...invoice,...check});return;
 }
 if(plan.reason!=='native_plan_incomplete'||!plan.difference)
  ctx.park(plan.reason??'payment_difference_plan_unavailable',{owner:'internal_workflow',reconciliation:plan});
 const pending={invoiceRef:invoice.ref,moveId,bankLineId,itemIds,relationship,difference:plan.difference};
 const request=`Was invoice ${invoice.ref} settled in full by the payment dated ${payment.date} (${payment.payment_ref})? Odoo shows an unallocated difference of ${plan.difference.amount} ${plan.difference.currency}. Please clarify whether the entire difference was a transfer fee, an exchange difference, or another amount; If it combines fees and FX, please provide each amount and currency and whether the FX component was a gain or loss, or send the transfer receipt showing fees and the recipient amount.`;
 const wait=()=>ctx.park('payment_difference_requires_clarification',{owner:'client',request,...pending});
 if(invoice.move_type!=='in_invoice'||payment.amount>=0||itemIds.length!==1)
  ctx.park('payment_difference_allocation_unsupported',{owner:'internal_workflow',...pending});
 const hints=currentBankHints(ctx);
 if(!hints.length){wait();return;}
 if(!ctx.services.interpretInvoiceSettlement)ctx.fail('payment_difference_interpreter_unavailable',{owner:'internal_workflow',...pending});
 const accounts=await rpc('account.account','search_read',[[['company_id','=',companyId],['deprecated','=',false],['account_type','in',['expense','income']]]],{fields:['id','code','name','account_type','group_id'],limit:1001});
 if(accounts.length>=1001)ctx.fail('fee_account_context_requires_segmentation',{owner:'internal_workflow'});
 const input={invoice,payment,difference:plan.difference,relationship,hints,accounts};
 const decision=validateInvoiceSettlement(await ctx.services.interpretInvoiceSettlement(input),input);
 services.save('settlement-clarification.json',{input,decision});
 if(decision.decision==='other_explained')ctx.park('payment_difference_treatment_requires_review',{owner:'internal_workflow',...pending,clarification:decision,evidence:hints.filter(h=>decision.hint_ids.includes(h.eventId))});
 if(!['fees','mixed'].includes(decision.decision)){wait();return;}
 const evidence=hints.filter(h=>decision.hint_ids.includes(h.eventId));
 const settlement_fee={account_id:decision.account_id,amount:plan.difference.amount,currency_id:plan.difference.currency_id,
  full_settlement:true,entire_difference_is_fee:true,evidence};
 const settlement_allocation=decision.decision==='mixed'?{
  full_settlement:true,evidence,fee:{...decision.fee,amount:numericInput(decision.fee.amount_literal),account_id:decision.account_id},
  fx:{...decision.fx,amount:numericInput(decision.fx.amount_literal),account_id:decision.fx_account_id,direction:decision.fx_direction}
 }:null;
 const result=await rpc('account.bank.statement.line','eisledger_reconcile_selected',[[bankLineId],itemIds],{...kwargs,...(settlement_allocation?{settlement_allocation}:{settlement_fee})});
 if(result.reason==='settlement_breakdown_inconsistent')ctx.park(result.reason,{owner:'client',...pending,request:`The fee/FX breakdown for ${invoice.ref} does not agree with the bank payment and Odoo balances. Please provide the transfer receipt showing fees, currencies and recipient amount.`,reconciliation:result});
 if(result.status!=='reconciled_native')ctx.park(result.reason??'fee_allocation_incomplete',{owner:'internal_workflow',...pending,reconciliation:result});
 const [finalInvoice]=await rpc('account.move','read',[[moveId],['amount_residual','payment_state']]);
 const [finalPayment]=await rpc('account.bank.statement.line','read',[[bankLineId],['is_reconciled']]);
 if(finalInvoice?.amount_residual!==0||!finalPayment?.is_reconciled)ctx.fail('fee_settlement_readback_failed',{owner:'internal_review',reconciliation:result});
 complete(result,evidence,{...invoice,...finalInvoice});
}
