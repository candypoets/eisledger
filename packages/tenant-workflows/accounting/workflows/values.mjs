// Transport typing only. Source literals/spans are retained separately. No totals,
// rates, signs, rounding or accounting calculations are derived here.
const canonical=s=>{
 const sign=s.startsWith('-')?'-':'',unsigned=s.replace(/^[+-]/,'');
 const [whole,fraction='']=unsigned.split('.'),w=whole.replace(/^0+(?=\d)/,''),f=fraction.replace(/0+$/,'');
 return (w==='0'&&!f?'':sign)+w+(f?'.'+f:'');
};
export function numericInput(literal){
 if(typeof literal!=='string'||!/^[-+]?\d+(?:\.\d+)?$/.test(literal))throw Error('Unsupported numeric source representation');
 const value=Number(literal);
 if(!Number.isFinite(value)||canonical(String(value))!==canonical(literal))throw Error('Numeric transport would change source precision');
 return value;
}
// Date representation conversion only; all three components must be explicit.
export function dateInput(literal){
 const match=typeof literal==='string'&&literal.match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/);
 if(!match||Number(match[1])<1)return null;
 const normalized=`${match[1]}-${match[2].padStart(2,'0')}-${match[3].padStart(2,'0')}`;
 const date=new Date(normalized+'T00:00:00Z');
 return Number.isFinite(date.getTime())&&date.toISOString().slice(0,10)===normalized?normalized:null;
}

