import {referenceAnchor} from './accounting/workflows/source_table.mjs';
const rid=v=>Array.isArray(v)?v[0]:v;
// Accounting remains invoice-driven. A bank row is data; no replayable event is
// created per movement. Fixed subscriptions wake this handler as invoices post.
export async function selectedBatchItems(ctx,services,line,move,item){
 const refs=new Set([move.ref]);
 for(const row of ctx.registry.all("SELECT content FROM domain_events WHERE kind IN ('invoice.extracted','credit_note.extracted')")){
  const ref=JSON.parse(row.content).facts?.reference?.value;
  if(ref&&referenceAnchor(line.payment_ref,ref))refs.add(ref);
 }
 if(refs.size===1)return item.id;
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
 const result=await ctx.ask({state:{payment:line,invoices:moves,instructions:'Interpret the unchanged bank reference only. The candidate invoices have exact reference anchors, a common currency and matching payment direction. Do not add amounts or assess numerical completeness; Odoo calculates it.'},questions:{relationship:{type:'choice',instructions:'Does this bank reference explicitly identify one combined payment for ALL listed invoice references?',criteria:{batch:'Explicit combined settlement of all listed invoices',ambiguous:'Unclear, conflicting or unrelated references'}}}},{node:'invoice.batch_relationship.v1'});
 const answer=result.answers?.relationship;
 if(answer?.choice!=='batch'||!(answer.confidence>=.9)||(answer.probabilities?.batch??0)<.9)ctx.fail('ambiguous_batch_payment',{owner:'internal_review'});
 return items.map(i=>i.id).sort((a,b)=>a-b);
}
