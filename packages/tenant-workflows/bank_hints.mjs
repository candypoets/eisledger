import {getEvent} from '../workflow-runtime/index.mjs';

// A retried statement belongs to an older run. Context belongs to the current
// execution: the client's new email supplies the clarification that woke it.
export function currentBankHints(ctx){
 const runId=ctx.services.runId;
 if(!runId)return [];
 return ctx.registry.all("SELECT id,content FROM domain_events WHERE kind='hint.bank' AND json_extract(tags,'$.run_id')=? ORDER BY rowid",runId).flatMap(row=>{
  const {hint,source}=JSON.parse(row.content);
  const message=source?.mailEventId&&getEvent(ctx.registry,source.mailEventId)?.content?.message;
  if(hint?.kind!=='bank'||!message||typeof hint.quote!=='string'||!hint.quote.trim()||
    !`${message.subject??''}\n${message.body??''}`.includes(hint.quote))return [];
  return [{eventId:row.id,source,quote:hint.quote,text:hint.text}];
 });
}
