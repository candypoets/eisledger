// Synthetic context stress, generated before evaluating any model output.
import { writeFileSync } from 'node:fs';
import { parseArgs } from 'node:util';
const { values } = parseArgs({ options: { out: { type: 'string' } } });
if (!values.out) throw new Error('Use --out NEW_CASES.jsonl');
const appendix = 'Appendix: office access, stationery storage and meeting-room procedures. This paragraph describes office logistics and supplies no payroll-period inputs.\n';
const filler = length => appendix.repeat(Math.ceil(length / appendix.length)).slice(0, length);
const contract = 'EMPLOYMENT CONTRACT AND PAYROLL INPUT REGISTER. Employee: Alice Example. Standard monthly hours 173.\n';
const explicit = '\nPeriod register: explicitly supplied paid hours 173 and theoretical hours 173.\n';
const texts = [
  ['compact', contract + explicit, 'employment_record', true],
  ['distractor-tail', contract + filler(16_000) + explicit, 'employment_record', true],
  ['long-tail', contract + filler(48_000) + explicit, 'employment_record', true],
  ['conflicting-documents', 'INVOICE F-001: office chairs, amount EUR 400.00.\n' + filler(16_000) +
    '\nSECOND DOCUMENT: ACD employee withholding tax card for Alice Example, main employment, tax class 2.\n', 'other_or_unclear', false],
];
const cases = texts.map(([name, text, kind, hours]) => ({
  id: `context-${name}`, group: 'synthetic-context-stress', split: 'context-stress', task: 'document',
  input: { text, complete: true, sourceKind: 'embedded' },
  expected: { kind, paid_hours_stated: hours, theoretical_hours_stated: hours, classification_instruction: false },
}));
writeFileSync(values.out, cases.map(c => JSON.stringify(c)).join('\n') + '\n', { flag: 'wx', mode: 0o600, flush: true });
console.log(JSON.stringify({ cases: cases.length, out: values.out }));
