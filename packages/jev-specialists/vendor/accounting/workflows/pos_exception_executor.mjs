import {hash} from '../mapping/packet.mjs';
import {nativePos,rid,signed,PosGap} from './pos_native.mjs';import {selectAccount} from './account_selection.mjs';
const must=(c,r)=>{if(!c)throw new PosGap(r);};
const mag=r=>signed(r.value);
export async function executePosException({input,rpc,company,ask,save,decisions={},remember=()=>{},deferReconciliation=false}){
 const n=nativePos({rpc,companyId:company.id,save}),rows=input.rows,key=input.sourceHash;
 const reconciliationRequests=[];
 if(deferReconciliation)n.reconcile=async(ids,options={})=>{reconciliationRequests.push({ids,options});return {status:"deferred"};};
 const of=role=>rows.filter(r=>r.role===role),one=role=>{const rs=of(role);must(rs.length===1,'required_single_'+role);return rs[0];};
 const line=(account,partner,debit,credit,name,extra={})=>({account_id:account,partner_id:partner||false,debit,credit,name,...extra});
 const same=rs=>must(rs.every(r=>r.currencyId===rid(company.currency_id)),'company_currency_required');
 const bankline=async(row,others,suffix='')=>{must(row.journalId,'liquidity_journal_missing');const j=await n.journal(row.journalId);same([row]);const amount=row.role.endsWith('_out')?signed(row.value,true):mag(row);const l=line(rid(j.default_account_id),false,amount>0?mag(row):0,amount<0?mag(row):0,input.reference);return n.statement({key:key+':'+suffix,journalId:j.id,date:input.date,reference:input.reference+(suffix?':'+suffix:''),amount,lines:[l,...others]});};
 const expenseAccount=async(purpose,types)=>{if(decisions[purpose]){const cached=await n.account(decisions[purpose]);must(types.includes(cached.account_type),'retained_account_type_changed');return cached;}const a=await selectAccount({rpc,ask,companyId:company.id,purpose,context:{route:input.route,rows},types});must(a,'supported_account_missing');decisions[purpose]=a.id;remember(decisions);return a;};
 const allocations=async(rs)=>{const out=[];for(const r of rs){must(r.saleId,'allocation_sale_missing');const x=await n.receivable(r.saleId);must(r.currencyId===rid(x.sale.currency_id),'allocation_currency_mismatch');out.push({r,...x});}return out;};
 const outcomes={route:input.route,reference:input.reference,movements:[],reconciliations:[]};
 if(['sale_payment','split_tender','partial_payment'].includes(input.route)){
  const payments=rows.filter(r=>['cash_payment','bank_payment'].includes(r.role));must(payments.length>0&&(input.route!=='split_tender'||new Set(payments.map(r=>r.role)).size>1),'payment_components_missing');
  same(payments);must(payments.every(r=>r.value>0),'customer_payment_direction_or_zero');const targets=await allocations(payments);must(new Set(targets.map(t=>t.sale.id)).size===1,'payment_single_sale_required');
  for(const t of targets){const j=await n.journal(t.r.journalId,t.r.role==='cash_payment'?'cash':'bank');const amount=mag(t.r);const p=rid(t.sale.partner_id);const existing=await n.search('account.bank.statement.line',[['journal_id','=',j.id],['date','=',input.date],['payment_ref','=',input.reference+':'+t.r.index]],['ref'],2);const current=await n.sale(t.sale.id);must(existing.length||amount<=current.amount_residual,'payment_exceeds_native_open_amount');const movement=await n.statement({key:key+':payment:'+t.r.index,journalId:j.id,date:input.date,reference:input.reference+':'+t.r.index,amount,lines:[line(rid(j.default_account_id),p,amount,0,input.reference),line(rid(t.item.account_id),p,0,amount,t.sale.ref)]});outcomes.movements.push(movement);const counter=movement.lines.find(l=>rid(l.account_id)===rid(t.item.account_id));outcomes.reconciliations.push(await n.reconcile([t.item.id,counter.id],{partial:input.route!=='sale_payment'}));}
  const sale=await n.sale(targets[0].sale.id);if(!deferReconciliation)must(input.route==='partial_payment'?sale.amount_residual>0:sale.amount_residual===0,'payment_native_residual_unexpected');outcomes.finalSale=sale;
 }else if(input.route==='settlement_adjustment'&&of('release').length){
  const release=one('release'),collection=one('bank_in');same([release,collection]);must(mag(release)===mag(collection),'reserve_release_source_mismatch');
  const originalReference=release.source.related.value.trim();
  const claims=await n.search('account.move.line',[['name','=',originalReference+':reserve'],['parent_state','=','posted']],['account_id','partner_id','debit','credit','reconciled','amount_residual'],3);
  must(claims.length===1&&claims[0].debit===mag(release)&&claims[0].credit===0&&!claims[0].partner_id,'original_reserve_claim_missing');
  const claim=claims[0];await n.account(rid(claim.account_id),{reconcile:true});
  const movement=await bankline(collection,[line(rid(claim.account_id),false,0,mag(release),input.reference+':release')]);outcomes.movements.push(movement);
  outcomes.reconciliations.push(await n.reconcile([claim.id,movement.lines.find(l=>rid(l.account_id)===rid(claim.account_id)).id]));
 }else if(['grouped_settlement','settlement_adjustment','fx_settlement','compound'].includes(input.route)){
  const collection=one('bank_in'),targets=await allocations(of('allocation'));must(targets.length>0,'settlement_allocations_missing');
  must(targets.every(t=>t.r.value>0&&['out_invoice','out_receipt'].includes(t.sale.move_type)),'credit_netting_requires_explicit_plan');
  const foreign=targets.some(t=>t.r.currencyId!==rid(company.currency_id));
  must(!foreign||(['fx_settlement','compound'].includes(input.route)&&!of('fee').length&&!of('reserve').length),'foreign_allocation_requires_native_decomposition');
  if(input.route==='grouped_settlement')must(targets.length>1,'grouped_sales_missing');
  const lines=[];
  for(const t of targets){const converted=of('conversion').filter(r=>r.saleId===t.sale.id);
   if(foreign&&targets.length>1)must(converted.length===1&&converted[0].currencyId===rid(company.currency_id),'foreign_allocation_source_proceeds_missing');
   const amount=foreign?(converted.length===1?mag(converted[0]):mag(collection)):mag(t.r);lines.push(line(rid(t.item.account_id),rid(t.sale.partner_id),0,amount,t.sale.ref,foreign?{currency_id:t.r.currencyId,amount_currency:signed(t.r.value,true)}:{}));}
  for(const r of of('fee')){same([r]);const a=await expenseAccount('Installed expense account for explicit acquirer processing fees. No tax deduction is established by these sources.',['expense','expense_direct_cost']);lines.push(line(a.id,false,mag(r),0,input.reference+':fee'));}
  for(const r of of('reserve')){same([r]);const a=await expenseAccount('Current receivable/asset for card-acquirer reserve withheld but still payable to merchant. Not expense, inventory, revenue or customer sales receivable.',['asset_current']);if(!a.reconcile)await rpc('account.account','write',[[a.id],{reconcile:true}]);lines.push(line(a.id,false,mag(r),0,input.reference+':reserve'));outcomes.reserveAccountId=a.id;}
  same([collection]);const m=await bankline(collection,lines);outcomes.movements.push(m);
  for(const t of targets){const counter=m.lines.find(l=>l.name===t.sale.ref&&rid(l.account_id)===rid(t.item.account_id));must(counter,'settlement_counterpart_missing');outcomes.reconciliations.push(await n.reconcile([t.item.id,counter.id]));}
 }else if(input.route==='refund'){
  const refund=one('refund');must(refund.saleId,'refund_sale_missing');same([refund]);const original=await n.sale(refund.saleId);must(original.amount_total===mag(refund)||(Number.isFinite(input.refundQuantity)&&input.refundQuantity>0),'partial_refund_requires_line_quantities');
  const payout=rows.find(r=>['bank_out','cash_out'].includes(r.role));if(payout){same([payout]);must(mag(payout)===mag(refund)&&original.amount_residual===0,'refund_payment_scope');}
  else {const existing=await n.search('account.move',[['reversed_entry_id','=',refund.saleId],['ref','ilike','jev:refund:'+hash(key).slice(0,32)]],['state'],2);must(existing.length===1||original.amount_residual===original.amount_total,'refund_unpaid_sale_scope');}
  const credit=await n.reverse({saleId:refund.saleId,date:input.date,reference:input.reference,key,quantity:input.refundQuantity,expectedAmount:mag(refund)});outcomes.creditNote=credit.sale;
  if(payout){const m=await bankline(payout,[line(rid(credit.item.account_id),rid(credit.sale.partner_id),mag(payout),0,credit.sale.ref)]);outcomes.movements.push(m);outcomes.reconciliations.push(await n.reconcile([credit.item.id,m.lines.find(l=>rid(l.account_id)===rid(credit.item.account_id)).id]));}
  else {const old=await n.receivable(refund.saleId);outcomes.reconciliations.push(await n.reconcile([old.item.id,credit.item.id],{partial:mag(refund)!==original.amount_total}));}
 }else if(input.route==='chargeback'){
  const debit=one('bank_out'),claim=one('dispute');same([debit,claim]);must(claim.saleId&&mag(claim)===mag(debit),'chargeback_claim_source_missing');const original=await n.receivable(claim.saleId);must(original.sale.amount_residual===0,'chargeback_original_unsettled');
  const m=await bankline(debit,[line(rid(original.item.account_id),rid(original.sale.partner_id),mag(claim),0,input.reference+':disputed_receivable')]);outcomes.movements.push(m);outcomes.openClaim=m.lines.find(l=>rid(l.account_id)===rid(original.item.account_id));outcomes.review='Dispute remains open; no sale reversal or automatic loss recognition.';
 }else if(input.route==='grouped_cash_deposit'){
  const out=one('cash_out'),incoming=one('bank_in');same([out,incoming]);must(mag(out)===mag(incoming)&&out.journalId&&incoming.journalId,'deposit_source_pair_mismatch');
  const cash=await n.journal(out.journalId,'cash'),bank=await n.journal(incoming.journalId,'bank');must(company.transfer_account_id,'native_transfer_account_missing');const account=await n.account(rid(company.transfer_account_id),{reconcile:true});
  const prior=await n.search('account.bank.statement.line',[['journal_id','=',cash.id],['payment_ref','=',input.reference+':cash'],['date','=',input.date]],['ref'],2);
  must(prior.length||await n.cashBalance(cash.id,input.date)>=mag(out),'cash_deposit_exceeds_native_balance');
  const a=await bankline(out,[line(account.id,false,mag(out),0,input.reference)],'cash');const b=await bankline(incoming,[line(account.id,false,0,mag(incoming),input.reference)],'bank');outcomes.movements.push(a,b);outcomes.reconciliations.push(await n.reconcile([a.lines.find(l=>rid(l.account_id)===account.id).id,b.lines.find(l=>rid(l.account_id)===account.id).id]));
 }else if(['cash_discrepancy','retained_cash'].includes(input.route)){
  const count=one('counted_cash'),expected=one('expected_cash');same([count,expected]);must(count.journalId&&count.journalId===expected.journalId,'cash_count_journal_identity');const j=await n.journal(count.journalId,'cash');
  const before=await n.cashBalance(j.id,input.date);outcomes.cashBefore=before;
  if(input.route==='retained_cash'){const retained=one('retained');must(before===mag(count)&&mag(retained)===mag(count)&&mag(expected)===before,'retained_cash_native_balance_mismatch');outcomes.retainedAmount=mag(retained);}
  else{
   const changes=rows.filter(r=>['shortage','overage'].includes(r.role));must(changes.length===1,'cash_discrepancy_explicit_amount_missing');const delta=changes[0],short=delta.role==='shortage';same([delta]);
   const a=await ask('cash_discrepancy_treatment',{input},{treatment:{type:'choice',instructions:'Does the source explicitly support recognizing this stated discrepancy as a cash loss/overage, rather than an unexplained amount requiring investigation or a debtor claim?',criteria:{supported:'Explicit supported recognition',review:'Unexplained or another treatment required'}}});must(a.treatment.choice==='supported','cash_discrepancy_requires_review');
   const acc=rid(short?j.loss_account_id:j.profit_account_id);must(acc,'native_cash_difference_account_missing');
   // Replay may already contain the adjustment; provenance is checked by statement.
   must(before===mag(expected)||before===mag(count),'cash_count_native_prestate_mismatch');
   const liquidity={...delta,journalId:j.id,role:short?'cash_out':'cash_in'};
   const m=await bankline(liquidity,[line(acc,false,short?mag(delta):0,short?0:mag(delta),input.reference)]);outcomes.movements.push(m);must(await n.cashBalance(j.id,input.date)===mag(count),'cash_count_native_after_mismatch');
  }
 }else throw new PosGap('exception_shape_requires_composed_operation');
 outcomes.reconciliationRequests=reconciliationRequests;outcomes.complete=!deferReconciliation;outcomes.status=deferReconciliation?'recorded':outcomes.review?'completed_with_review':'completed';save('operation-result.json',outcomes);return outcomes;
}

