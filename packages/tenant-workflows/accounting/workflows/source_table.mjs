// CSV syntax decoding, not semantic interpretation. Every cell retains the exact
// encoded source span, including quotes; value is the standard decoded CSV value.
export function parseTable(text,delimiter=','){
 if(![',',';','\t'].includes(delimiter))throw Error('Unsupported delimiter');
 const rows=[];let row=[],i=text.startsWith('\uFEFF')?1:0;
 while(i<text.length){
  const start=i;let value='';
  if(text[i]==='"'){
   i++;let closed=false;
   while(i<text.length){if(text[i]==='"'){if(text[i+1]==='"'){value+='"';i+=2;}else{i++;closed=true;break;}}else value+=text[i++];}
   if(!closed)throw Error('Unclosed CSV quote');
   if(i<text.length&&![delimiter,'\r','\n'].includes(text[i]))throw Error('Unexpected content after CSV quote');
  }else{
   while(i<text.length&&![delimiter,'\r','\n'].includes(text[i])){if(text[i]==='"')throw Error('Quote inside unquoted CSV cell');value+=text[i++];}
  }
  row.push({value,raw:text.slice(start,i),startByte:Buffer.byteLength(text.slice(0,start)),endByte:Buffer.byteLength(text.slice(0,i))});
  if(text[i]===delimiter){i++;if(i===text.length)row.push({value:'',raw:'',startByte:Buffer.byteLength(text),endByte:Buffer.byteLength(text)});continue;}
  if(text[i]==='\r')i++;if(text[i]==='\n')i++;
  rows.push(row);row=[];
 }
 if(row.length)rows.push(row);
 if(rows.length<2||rows[0].length<2||rows.some(r=>r.length!==rows[0].length))throw Error('Incomplete or nonrectangular table');
 return {headers:rows[0],rows:rows.slice(1)};
}
export function detectTable(text){
 const candidates=[];
 for(const delimiter of [',',';','\t'])try{candidates.push({delimiter,...parseTable(text,delimiter)});}catch{}
 if(!candidates.length)return pipeTable(text);
 if(candidates.length!==1)throw Error('Ambiguous or unsupported table format');
 return candidates[0];
}
function pipeTable(text){
 const blocks=[];let block=[];
 for(const match of text.matchAll(/[^\r\n]*(?:\r\n|\n|$)/g)){
  if(!match[0])continue;
  const line=match[0].replace(/[\r\n]+$/,'');
  if(line.split('|').length<3){if(block.length){blocks.push(block);block=[];}continue;}
  let offset=0;const cells=[];
  for(const raw of line.split('|')){
   const leading=raw.length-raw.trimStart().length,value=raw.trim();
   const start=match.index+offset+leading,end=start+value.length;
   cells.push({value,raw:text.slice(start,end),startByte:Buffer.byteLength(text.slice(0,start)),endByte:Buffer.byteLength(text.slice(0,end))});offset+=raw.length+1;
  }
  block.push(cells);
 }
 if(block.length)blocks.push(block);
 if(!blocks.length||blocks.some(b=>b.length<2))throw Error('No complete delimited text table');
 const headers=blocks[0][0],signature=JSON.stringify(headers.map(c=>c.value));
 if(blocks.some(b=>JSON.stringify(b[0].map(c=>c.value))!==signature||b.some(r=>r.length!==headers.length)))throw Error('Ambiguous table blocks or wrapped rows');
 return {delimiter:'|',format:'explicit_delimited_text',headers,rows:blocks.flatMap(b=>b.slice(1))};
}
export function referenceAnchor(reference,invoiceReference){
 if(!invoiceReference)return false;
 const escaped=invoiceReference.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
 return new RegExp(`(?<![\\p{L}\\p{N}])${escaped}(?![\\p{L}\\p{N}])`,'iu').test(reference);
}

