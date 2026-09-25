// Lexical source candidates only. No mailbox dates, filenames or current clock.
export function dateCandidates(source) {
  const text=source.text, result=[], occupied=[];
  function add(match,value,kind){
    const start=match.index,end=start+match[0].length;
    if(occupied.some(([a,b])=>start<b&&end>a))return;
    occupied.push([start,end]);result.push({id:`date_${result.length}`,value,kind,text:match[0],
      startByte:Buffer.byteLength(text.slice(0,start)),endByte:Buffer.byteLength(text.slice(0,end)),
      sourceHash:source.source_hash,textHash:source.text_hash,context:text.slice(Math.max(0,start-65),end+65)});
  }
  const valid=(y,m,d)=>{const dt=new Date(`${y}-${m}-${d}T00:00:00Z`);return !Number.isNaN(dt.valueOf())&&dt.toISOString().slice(0,10)===`${y}-${m}-${d}`;};
  for(const m of text.matchAll(/\b(\d{4})-(\d{2})-(\d{2})\b/g))if(valid(m[1],m[2],m[3]))add(m,m[0],'date');else occupied.push([m.index,m.index+m[0].length]);
  for(const m of text.matchAll(/\b(\d{2})\.(\d{2})\.(\d{4})\b/g))if(valid(m[3],m[2],m[1]))add(m,`${m[3]}-${m[2]}-${m[1]}`,'date');else occupied.push([m.index,m.index+m[0].length]);
  // Slash dates are accepted only when calendar validity determines one date.
  // 03/03 is unambiguous; 02/04 requires additional evidence and stays unresolved.
  for(const m of text.matchAll(/\b(\d{1,2})\/(\d{1,2})\/(\d{4})\b/g)){
    const a=m[1].padStart(2,'0'),b=m[2].padStart(2,'0'),y=m[3];
    const possibilities=[...new Set([[y,b,a],[y,a,b]].filter(parts=>valid(...parts)).map(parts=>parts.join('-')))];
    if(possibilities.length===1)add(m,possibilities[0],'date');
    else occupied.push([m.index,m.index+m[0].length]);
  }
  for(const m of text.matchAll(/\b(\d{4})-(0[1-9]|1[0-2])\b/g))add(m,m[0],'month');
  const months=['january|janvier|januar|janv|jan','february|février|februar|févr|feb','march|märz|mars|mar',
    'april|avril|avr|apr','may|mai','june|juin|jun','july|juillet|jul','august|août|aug',
    'september|septembre|sept|sep','october|octobre|oktober|oct|okt',
    'november|novembre|nov','december|décembre|dezember|déc|dec|dez'];
  months.forEach((names,i)=>{for(const m of text.matchAll(new RegExp(`\\b(\\d{1,2})\\s+(?:${names})\\s+(\\d{4})\\b`,'giu'))){
    const month=String(i+1).padStart(2,'0'),day=m[1].padStart(2,'0');
    if(valid(m[2],month,day))add(m,`${m[2]}-${month}-${day}`,'date');
    else occupied.push([m.index,m.index+m[0].length]);
  }});
  months.forEach((names,i)=>{for(const m of text.matchAll(new RegExp(`\\b(?:${names})\\.?\\s+(\\d{1,2})(?:st|nd|rd|th)?[,]?[\\s]+(\\d{4})\\b`,'giu'))){
    const month=String(i+1).padStart(2,'0'),day=m[1].padStart(2,'0');
    if(valid(m[2],month,day))add(m,`${m[2]}-${month}-${day}`,'date');
    else occupied.push([m.index,m.index+m[0].length]);
  }});
  months.forEach((names,i)=>{for(const m of text.matchAll(new RegExp(`\\b(?:${names})\\s+(\\d{4})\\b`,'giu')))add(m,`${m[1]}-${String(i+1).padStart(2,'0')}`,'month');});
  for(const m of text.matchAll(/(?<![\w./-])(?:19|20|21)\d{2}(?![\w./-])/g))add(m,m[0],'year');
  return result;
}
export function datingQuestions(candidates){
  const criteria={NONE:'No supported occurrence',AMBIGUOUS:'Conflicting or multiple periods',...Object.fromEntries(candidates.map(c=>[c.id,`${c.kind}: ${c.text}; context: ${c.context}`]))};
  return {
    documentDate:{type:'choice',instructions:'Select the issue date printed on the document itself. Not receipt/email date, payment deadline or reporting period. Select NONE if not supplied.',criteria},
    accountingPeriod:{type:'choice',instructions:'Select the source occurrence identifying the period this document concerns. Prior-year letters use the referenced period; profit allocations use the allocated financial year. Use invoice/transaction date only when it establishes the accounting period. Multiple periods without a single supported assignment require AMBIGUOUS.',criteria},
    periodBasis:{type:'choice',instructions:'What establishes the selected accounting period? Select independently using the source. Do not infer an allocated fiscal year from the meeting date.',criteria:{document_date:'Document or transaction date establishes period',reporting_period:'Explicit reporting, payroll or tax period',fiscal_year:'Explicitly identified financial year, including year of allocated profits',NONE:'No supported period',AMBIGUOUS:'Multiple or conflicting periods'}}
  };
}
export function resolveDating({candidates,selected,company}){
  const documentDate=candidates.find(c=>c.id===selected.documentDate&&c.kind==='date')??null;
  const evidence=candidates.find(c=>c.id===selected.accountingPeriod)??null;
  const base={documentDate,periodEvidence:evidence,periodBasis:selected.periodBasis??null,fiscalYear:null,period:null};
  if(!evidence||!['document_date','reporting_period','fiscal_year'].includes(selected.periodBasis))return {...base,datingReason:'source_period_unresolved'};
  if(selected.periodBasis==='document_date'&&(evidence.kind!=='date'||documentDate?.id!==evidence.id))return {...base,datingReason:'document_date_basis_mismatch'};
  if(selected.periodBasis==='fiscal_year'&&evidence.kind==='year')return {...base,fiscalYear:evidence.value,period:'annual',datingReason:null};
  const year=evidence.value.slice(0,4);
  const end=company.fiscalYearEnd;
  const calendar=end?.month===12&&end?.day===31;
  // Irregular years use supplied native Odoo boundaries, never a guessed label.
  const start=evidence.kind==='date'?evidence.value:evidence.kind==='month'?`${evidence.value}-01`:`${year}-01-01`;
  const finish=evidence.kind==='date'?evidence.value:evidence.kind==='month'?new Date(Date.UTC(Number(year),Number(evidence.value.slice(5)),0)).toISOString().slice(0,10):`${year}-12-31`;
  const matches=(company.fiscalPeriods??[]).filter(p=>/^\d{4}$/.test(p.label)&&p.dateFrom<=start&&p.dateTo>=finish);
  const fiscalYear=matches.length===1?matches[0].label:matches.length===0&&calendar?year:null;
  return {...base,fiscalYear,period:evidence.kind==='year'?'annual':evidence.value.slice(0,7),datingReason:fiscalYear?null:'company_fiscal_period_unresolved'};
}
