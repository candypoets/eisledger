import test from 'node:test';import assert from 'node:assert/strict';
import {parseTable,detectTable,referenceAnchor} from './source_table.mjs';
test('CSV decoder preserves Unicode byte occurrences and quoted multiline values',()=>{
 const text='\uFEFFref;amount;note\r\n"Ä-4";-27.50;"one\n""quoted"" line"\r\n';
 const t=detectTable(text);assert.equal(t.delimiter,';');assert.equal(t.rows[0][2].value,'one\n"quoted" line');
 for(const cell of t.rows.flat())assert.equal(Buffer.from(text).subarray(cell.startByte,cell.endByte).toString(),cell.raw);
});
test('ragged/unclosed tables abstain rather than dropping data',()=>{
 assert.throws(()=>parseTable('a,b\n1,2,3\n'));assert.throws(()=>parseTable('a,b\n"unterminated,2'));
});
test('reference evidence requires a whole business identifier',()=>{
 assert.equal(referenceAnchor('Settlement Q-7','Q-7'),true);assert.equal(referenceAnchor('Settlement Q-70','Q-7'),false);assert.equal(referenceAnchor('Q-7 and R-2','R-2'),true);assert.equal(referenceAnchor('anything',''),false);
});
test('explicit PDF text tables retain global source offsets and reject differing blocks',()=>{
 const text='Tenant Ä\nAccount | Currency EUR\n\nBooked | Reference | Amount\n2024-2-29 | Ref-8 | -18.50\n\nFooter\n';
 const r=detectTable(text);assert.equal(r.rows.length,1);assert.equal(r.rows[0][1].value,'Ref-8');
 for(const c of r.rows.flat())assert.equal(Buffer.from(text).subarray(c.startByte,c.endByte).toString(),c.value);
 assert.throws(()=>detectTable(text+'Another | Different | Header\na | b | c\n'),/Ambiguous/);
});
