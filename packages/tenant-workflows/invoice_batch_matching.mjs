import {paymentEvidence,paymentReferenceMatches} from './payment_evidence.mjs';
import {assessPaymentRelationship} from './payment_relationship.mjs';
const rid=v=>Array.isArray(v)?v[0]:v;
// Accounting remains invoice-driven. A bank row is data; no replayable event is
// created per movement. Fixed subscriptions wake this handler as invoices post.
export async function selectedBatchItems(ctx,services,line,move,item,evidence=paymentEvidence(line)){
 const refs=new Set([move.ref]);
 for(const row of ctx.registry.all("SELECT content FROM domain_events WHERE kind IN ('invoice.extracted','credit_note.extracted')")){
  const ref=JSON.parse(row.content).facts?.reference?.value;
  if(ref&&paymentReferenceMatches(evidence,ref))refs.add(ref);
 }
 if(refs.size===1)return item.id;
 // Establish the combined-payment relationship BEFORE introducing dependencies
 // on other invoice posting. Dates and incidental identifiers cannot create one.
 const assessment=await assessPaymentRelationship(ctx,services,{task:'batch',invoice:move,invoiceReferences:[...refs],payments:[evidence]});
 if(assessment.decision!=='batch')ctx.park('ambiguous_batch_payment',{owner:'internal_review',references:[...refs]});
 const moves=await services.rpc('account.move','search_read',[[['company_id','=',ctx.registry.identity.companyId],['ref','in',[...refs]],['move_type','in',['out_invoice','in_invoice','out_refund','in_refund']]]],{fields:['ref','state','currency_id'],limit:51});
 if(moves.length>50||[...refs].some(ref=>moves.filter(m=>m.ref===ref).length>1))ctx.fail('ambiguous_batch_invoice_identity',{owner:'internal_review'});
 if(moves.length!==refs.size||moves.some(m=>m.state!=='posted'))ctx.park('awaiting_batch_invoice_posting',{references:[...refs]});
 if(moves.some(m=>rid(m.currency_id)!==rid(move.currency_id)))ctx.fail('batch_invoice_currency_conflict',{owner:'internal_review'});
 const items=await services.rpc('account.move.line','search_read',[[['company_id','=',ctx.registry.identity.companyId],['move_id','in',moves.map(m=>m.id)],['account_id.account_type','in',['asset_receivable','liability_payable']],['reconciled','=',false]]],{fields:['move_id','amount_residual'],limit:51});
 if(items.length!==moves.length||moves.some(m=>items.filter(i=>rid(i.move_id)===m.id).length!==1)||items.some(i=>(i.amount_residual<0)!==(line.amount<0))){
  // A peer can commit the shared payment between the invoice and item reads.
  // Only current, tenant-scoped native settlement proves this work is complete.
  const [latest]=await services.rpc('account.move','read',[[move.id],['state','company_id','amount_residual','payment_state']]);
  if(!latest||rid(latest.company_id)!==ctx.registry.identity.companyId)ctx.fail('invoice_move_missing',{owner:'internal_review'});
  if(latest.state==='posted'&&(latest.amount_residual===0||['paid','reversed'].includes(latest.payment_state)))return {settled:latest};
  ctx.fail('batch_invoice_open_items_unresolved',{owner:'internal_review'});
 }
 return items.map(i=>i.id).sort((a,b)=>a-b);
}
