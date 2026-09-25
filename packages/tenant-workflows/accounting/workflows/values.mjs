// Transport typing only. Source literals/spans are retained separately. No totals,
// rates, signs, rounding or accounting calculations are derived here.
import {dateCandidates} from '../../document_dates.mjs';
const canonical=s=>{
 const sign=s.startsWith('-')?'-':'',unsigned=s.replace(/^[+-]/,'');
 const [whole,fraction='']=unsigned.split('.'),w=whole.replace(/^0+(?=\d)/,''),f=fraction.replace(/0+$/,'');
 return (w==='0'&&!f?'':sign)+w+(f?'.'+f:'');
};
export function numericInput(literal){
 if(typeof literal!=='string')throw Error('Unsupported numeric source representation');
 // Lexical representation conversion only. Preserve the original quoted span.
 // Two separators establish the decimal convention; a lone comma with three
 // trailing digits remains ambiguous and is never silently interpreted.
 if(/^[-+]?\d{1,3}(?:,\d{3})+\.\d+$/.test(literal))literal=literal.replaceAll(',','');
 else if(/^[-+]?\d{1,3}(?:\.\d{3})+,\d+$/.test(literal))literal=literal.replaceAll('.','').replace(',','.');
 else if(/^[-+]?\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d+)?$/.test(literal))literal=literal.replace(/[ \u00a0\u202f]/g,'').replace(',','.');
 else if(/^[-+]?\d+,\d+$/.test(literal)&&literal.split(',')[1].length!==3)literal=literal.replace(',','.');
 if(!/^[-+]?\d+(?:\.\d+)?$/.test(literal))throw Error('Unsupported numeric source representation');
 const value=Number(literal);
 if(!Number.isFinite(value)||canonical(String(value))!==canonical(literal))throw Error('Numeric transport would change source precision');
 return value;
}
// Date representation conversion only; all three components must be explicit.
export function dateInput(literal){
 if(typeof literal!=='string')return null;
 const found=dateCandidates({text:literal,source_hash:'',text_hash:''}).filter(candidate=>
  candidate.kind==='date'&&candidate.text===literal);
 const iso=literal.match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/);
 if(found.length!==1&&!iso)return null;
 const normalized=found.length===1?found[0].value:
  `${iso[1]}-${iso[2].padStart(2,'0')}-${iso[3].padStart(2,'0')}`;
 const date=new Date(normalized+'T00:00:00Z');
 return Number.isFinite(date.getTime())&&date.toISOString().slice(0,10)===normalized?normalized:null;
}

// Explicit printed currency designators, not a guess from supplier geography.
export function currencyLookup(literal){
 const aliases={'US$':'USD','$US':'USD','CA$':'CAD','$CA':'CAD','AU$':'AUD','$AU':'AUD','NZ$':'NZD','$NZ':'NZD','HK$':'HKD','$HK':'HKD'};
 const value=aliases[literal]??literal;
 return {field:/^[€£$]$/.test(value)?'symbol':'name',value};
}
