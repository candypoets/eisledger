const rid=v=>Array.isArray(v)?v[0]:v;
// Exact intended-input recovery only. Native Odoo validates journal balancing.
export async function verifyOpeningMove(rpc,values,id){
 if(values.move_type!=='entry'||!values.ref?.startsWith('Eisledger opening ')||values.line_ids?.length!==2)return null;
 const expected=values.line_ids.map(c=>c[0]===0&&c[1]===0?c[2]:null);
 if(expected.some(l=>!l||!Number.isInteger(l.account_id)||!Number.isFinite(l.debit)||!Number.isFinite(l.credit)))return null;
 const [move]=await rpc('account.move','read',[[id],['company_id','date','journal_id','ref','move_type','state','line_ids']]);
 if(!move||['company_id','journal_id','date','ref','move_type'].some(k=>rid(move[k])!==values[k])||!['draft','posted'].includes(move.state)||move.line_ids.length!==2)return null;
 const lines=await rpc('account.move.line','read',[move.line_ids,['company_id','account_id','name','debit','credit','tax_ids','partner_id']]);
 if(lines.length!==2||lines.some(l=>rid(l.company_id)!==values.company_id||l.tax_ids.length||l.partner_id))return null;
 const unmatched=[...lines];
 for(const wanted of expected){const index=unmatched.findIndex(l=>['account_id','name','debit','credit'].every(k=>rid(l[k])===wanted[k]));if(index<0)return null;unmatched.splice(index,1);}
 return move;
}

// Source-backed comparative corrections retain a partner on their receivable
// line. Recover only the exact two-line move named by the durable intent.
export async function verifyComparativeMove(rpc,values,id){
 if(values.move_type!=='entry'||!values.ref?.startsWith('Eisledger comparative ')||values.line_ids?.length!==2)return null;
 const expected=values.line_ids.map(c=>c[0]===0&&c[1]===0?c[2]:null);
 if(expected.some(l=>!l||!Number.isInteger(l.account_id)||!Number.isFinite(l.debit)||!Number.isFinite(l.credit)))return null;
 const [move]=await rpc('account.move','read',[[id],['company_id','date','journal_id','ref','move_type','state','line_ids']]);
 if(!move||['company_id','journal_id','date','ref','move_type'].some(k=>rid(move[k])!==values[k])||!['draft','posted'].includes(move.state)||move.line_ids.length!==2)return null;
 const lines=await rpc('account.move.line','read',[move.line_ids,['company_id','account_id','name','debit','credit','tax_ids','partner_id']]);
 if(lines.length!==2||lines.some(l=>rid(l.company_id)!==values.company_id||l.tax_ids.length))return null;
 const unmatched=[...lines];
 for(const wanted of expected){const index=unmatched.findIndex(l=>['account_id','name','debit','credit','partner_id'].every(k=>rid(l[k])===(wanted[k]??false)));if(index<0)return null;unmatched.splice(index,1);}
 return move;
}
