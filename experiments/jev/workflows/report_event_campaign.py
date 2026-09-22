"""Read-only report of a full event campaign, including incomplete runs."""
import argparse, collections, json
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__);p.add_argument('campaign',type=Path);a=p.parse_args()
rows=[];reasons=collections.defaultdict(list);gaps=collections.Counter();duplicates=[];reply_samples=[]
for path in sorted(a.campaign.glob('*.json')):
 d=json.loads(path.read_text())
 if 'scenario' not in d or 'stages' not in d:continue
 stages=d['stages'];last=stages[-1] if stages else {};out=Path(last.get('out','/nonexistent'));result=json.loads((out/'result.json').read_text()) if (out/'result.json').exists() else {}
 events=result.get('snapshot',{}).get('events',[])
 for e in events:
  if e['bucket'] in ['failed','replayable','ready']:reasons[(e['kind'],e.get('reason'),e['bucket'])].append(d['scenario'])
  if e['kind']=='document.classified':
   c=e['content'].get('classification',{});kind=c.get('kind')
   if not c.get('reason') and kind in ['company_information','operating_records','expense_receipt','supporting']:gaps[(d['scenario'],kind)]+=1
 native=json.loads((out/'native-after.json').read_text()) if (out/'native-after.json').exists() else {}
 moves=native.get('account.move',{}).get('rows',[]);bank=native.get('account.bank.statement.line',{}).get('rows',[])
 candidates=collections.Counter((r.get('date'),r.get('payment_ref'),r.get('amount')) for r in bank)
 for key,n in candidates.items():
  if n>1:duplicates.append({'scenario':d['scenario'],'date':key[0],'reference':key[1],'amount':key[2],'count':n,'meaning':'Candidate duplicate only; equal date/reference/amount is not proof of duplicate economic activity'})
 invoice_types={'out_invoice','in_invoice','out_refund','in_refund','out_receipt','in_receipt'}
 rows.append({'scenario':d['scenario'],'emails':len(stages),'drafts':sum(bool(s.get('reply')) for s in stages),'complete':sum(bool(s.get('engineComplete')) for s in stages),'nonzero':sum(s['exitCode']!=0 for s in stages),'invoice_receipt_moves':sum(r['move_type'] in invoice_types for r in moves),'posted_invoice_receipt_moves':sum(r['move_type'] in invoice_types and r['state']=='posted' for r in moves),'bank_lines':native.get('account.bank.statement.line',{}).get('count'),'matched_bank_lines':sum(bool(r['is_reconciled']) for r in bank),'payslips':native.get('hr.payslip',{}).get('count'),'final_buckets':dict(collections.Counter(e['bucket'] for e in events)),'jev_calls':sum(s.get('jev',{}).get('calls',0) for s in stages),'attachments':sum(s['attachments'] for s in stages)})
 for stage in stages:
  if stage.get('replyPath'):
   reply_samples.append({'scenario':d['scenario'],'email':stage['email'],'path':stage['replyPath']})
report={'scenarios':rows,'outstandingReasons':[{'kind':kind,'reason':reason,'bucket':bucket,'events':len(scenarios),'scenarios':sorted(set(scenarios))} for (kind,reason,bucket),scenarios in sorted(reasons.items(),key=lambda pair:-len(pair[1]))],'classifiedWithoutDedicatedExecutor':[{'scenario':s,'kind':k,'count':n} for (s,k),n in sorted(gaps.items())],'candidateDuplicateBankLines':duplicates,'replyArtifacts':reply_samples}
(a.campaign/'report.json').write_text(json.dumps(report,indent=2)+'\n')
lines=['# Seven-scenario event experiment','', 'Counts describe observed work, not verified accounting correctness. Bank journal entries are excluded from invoice/receipt counts. Native row details are capped at 1,000 per model; total bank/payslip counts use Odoo search_count.','', '| Scenario | Emails | Drafts | Engine complete | Nonzero exits | Posted invoice/receipt moves | Bank lines | Matched bank lines | Payslips |','|---|---:|---:|---:|---:|---:|---:|---:|---:|']
for r in rows:lines.append('| '+ ' | '.join(str(r[k]) for k in ['scenario','emails','drafts','complete','nonzero','posted_invoice_receipt_moves','bank_lines','matched_bank_lines','payslips'])+' |')
lines+=['','## Outstanding events at each account’s latest recorded stage','','| Kind | Reason | Bucket | Events | Scenarios |','|---|---|---|---:|---|']
for r in report['outstandingReasons']:lines.append(f"| {r['kind']} | {r['reason']} | {r['bucket']} | {r['events']} | {', '.join(r['scenarios'])} |")
lines+=['','## Classification without a dedicated accounting executor','','These classifications may be useful supporting context; they are not evidence that onboarding, opening entries or expense processing occurred.','']
for r in report['classifiedWithoutDedicatedExecutor']:lines.append(f"- {r['scenario']}: {r['kind']} × {r['count']}")
lines+=['','## Inspection files','','- progress.json: latest state per scenario','- <scenario>.json: per-email timing, outcomes, provenance and native counts','- report.json: machine-readable findings and reply artifact paths','- Per-email output directories retain source manifests, model/RPC logs, buckets, native snapshots and live reply artifacts.','- Repeated date/reference/amount bank rows in report.json are investigation candidates, not automatically proven duplicates.']
(a.campaign/'report.md').write_text('\n'.join(lines)+'\n');print(json.dumps(rows,indent=2))
