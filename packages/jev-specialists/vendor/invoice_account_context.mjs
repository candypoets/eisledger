// Account evidence comes from the existing Gemini extraction for one invoice.
// Raw PDF/OCR text and neighbouring invoice lines do not enter this packet.
export function invoiceAccountContext(input, line) {
 const pages=[...(input.sourcePart?.pages??[])];
 const inBoundary=fact=>fact&&(!Number.isInteger(fact.source?.page)||pages.includes(fact.source.page));
 const fields=value=>Object.fromEntries(Object.entries(value??{}).filter(([,fact])=>
  typeof fact!=='object'||inBoundary(fact)));
 const facts=fields(Object.fromEntries([
  'partner','reference','date','due','currency','net','tax','total',
 ].filter(key=>input.facts?.[key]!==undefined).map(key=>[key,input.facts[key]])));
 const taxContext=fields(input.taxContext);
 const context=(input.invoiceContext??[]).filter(inBoundary);
 const currentLine=fields(Object.fromEntries([
  'line_index','description','quantity','unit_price','printed_amount','basis','amountOnly','discount',
 ].filter(key=>line[key]!==undefined).map(key=>[key,line[key]])));
 const invoiceEvidence={
  sourceSha256:input.primaryInvoice?.sourceSha256??input.document?.sourceSha256??null,
  pages,direction:input.transaction?.direction??input.direction,
  relationshipEvidence:input.sourcePart?.relationshipEvidence??null,
  facts,taxContext,context,line:currentLine,
 };
 const quotes=[...new Set([...Object.values(currentLine),...Object.values(facts),
  ...Object.values(taxContext),...context].map(fact=>fact?.source?.quote)
  .filter(quote=>typeof quote==='string'&&quote.trim()))];
 return {invoiceEvidence,sourcePart:{pages,text:quotes.join('\n\n')}};
}
