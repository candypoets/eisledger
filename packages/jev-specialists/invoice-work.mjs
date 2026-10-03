// Retained semantic work. Sol answers one decision; source and sibling work stay local.
import {createHash} from 'node:crypto';
import {existsSync, readFileSync, writeFileSync, renameSync} from 'node:fs';
import {join} from 'node:path';
import {invoiceAccountHierarchy} from './vendor/invoice_account_hierarchy.mjs';
import {invoiceTaxCandidates} from './vendor/invoice_tax_selection.mjs';

const hash = value => createHash('sha256').update(JSON.stringify(value)).digest('hex');
const load = path => existsSync(path) ? JSON.parse(readFileSync(path)) : {};
const save = (path, value) => {writeFileSync(path + '.tmp', JSON.stringify(value), {mode: 0o600}); renameSync(path + '.tmp', path);};
const weak = scores => scores.some(s => s.attention);
const originalConfidence = entry => entry.scores.length ? Math.min(...entry.scores.map(s => s.minimum ?? 0)) : null;

export function taxDependencies(input) {
  // The selector uses the account's supply meaning and defaults. Its identity
  // alone is not a tax dependency (e.g. merchandise inventory -> purchases).
  const shortlist = invoiceTaxCandidates(input);
  return {...Object.fromEntries(['companyId', 'company', 'taxes', 'repartitions', 'tags', 'fiscalPositions', 'fiscalMappings',
    'fiscalPositionId', 'direction', 'facts', 'line', 'lines', 'taxContext', 'sourcePart',
    'accountDefaultTaxIds', 'companyDefaultTaxId', 'simulationMode', 'companyVatEvidenceRejected']
    .map(k => [k, input[k] ?? null])),
    accountScope: {nature: shortlist.nature ?? null, candidates: shortlist.candidates?.map(t => t.id) ?? [],
      steps: shortlist.steps ?? []}};
}

export class InvoiceWork {
  constructor(request, doc, bill, decisions, context) {
    this.id = hash([doc.sourceSha256, bill.pages, bill.facts.reference.value]).slice(0, 24);
    this.path = join(request.folder, 'invoice-work-' + this.id + '.json');
    this.state = load(this.path); this.state.components ??= {};
    this.resolutions = load(join(request.folder, 'resolutions.json'));
    this.doc = doc; this.bill = bill; this.decisions = decisions; this.context = context;
    this.blockers = [];
  }
  handle(component) {return 'b-' + this.id + '-' + component;}
  resolution(component, dependency) {
    const value = this.resolutions[this.handle(component)];
    return value?.dependency === dependency ? value : null;
  }
  async component(name, dependencies, produce) {
    const dependency = hash(dependencies), old = this.state.components[name];
    if (old?.dependency === dependency) {
      this.decisions.history.push(...old.scores);
      return old;
    }
    const start = this.decisions.history.length;
    let result;
    try {result = await produce();} catch (error) {result = {status: 'unresolved', reason: error.reason ?? error.message};}
    const value = {dependency, result, scores: this.decisions.history.slice(start)};
    this.state.components[name] = value; save(this.path, this.state);
    return value;
  }
  selected(component, entry, choices) {
    const resolution = this.resolution(component, entry.dependency);
    const choice = resolution?.action === 'answer' && choices.find(c => c.id === resolution.choice);
    return choice ? {choice, resolution} : null;
  }
  review(component, entry, details) {
    const resolution = this.resolution(component, entry.dependency);
    const blocker = {id: this.handle(component), dependency: entry.dependency,
      source: this.doc.sourcePath, reference: this.bill.facts.reference.value,
      component, ...details};
    if (resolution?.action === 'defer' && details.deferrable) {
      blocker.state = 'pending'; blocker.owner = resolution.owner;
      blocker.reason = resolution.because; blocker.resolution = resolution;
    } else blocker.state = 'needs_attention';
    this.blockers.push(blocker);
    return blocker;
  }
  async account(input, line) {
    const name = 'account-' + line.line_index;
    const entry = await this.component(name, input, () => this.context.chooseAccount(input));
    const choices = invoiceAccountHierarchy(input.accounts, input.direction).eligible
      .map(a => ({id: 'account:' + a.code, native_id: a.id, label: a.code + ' ' + a.name}));
    const selected = this.selected(name, entry, choices);
    if (selected) return {status: 'selected', account_id: selected.choice.native_id,
      selectionBasis: 'sol_component_decision', review: selected.resolution, confidence: originalConfidence(entry), needs_attention: false};
    if (entry.result.status !== 'selected' || weak(entry.scores)) this.review(name, entry, {
      owner: 'sol', reason: entry.result.reason ?? 'account_classification_uncertain',
      question: 'Which installed account represents this line? Establish its business use and applicable bookkeeping treatment.',
      evidence: input.invoiceEvidence, choices, selected: choices.find(c => c.native_id === entry.result.account_id)?.id ?? null,
      scores: entry.scores});
    return {...entry.result, confidence: entry.scores.length ? Math.min(...entry.scores.map(s => s.minimum ?? 0)) : null,
      needs_attention: entry.result.status !== 'selected' || weak(entry.scores)};
  }
  async tax(input, line) {
    const name = 'tax-' + line.line_index;
    const entry = await this.component(name, taxDependencies(input), () => this.context.chooseTax(input));
    // Candidates come from the same source/native guards used by Jev. Special
    // basis/configuration gaps do not become ordinary tax choices here.
    const shortlist = invoiceTaxCandidates(input);
    const choices = (entry.result.candidates ?? shortlist.candidates ?? []).map(t => ({id: 'tax:' + t.id, native_id: t.id,
      label: t.name + (t.templateMeaning ? ' — ' + t.templateMeaning : '')}));
    if (entry.result.status === 'selected' && entry.result.tax_id === null)
      choices.push({id: entry.result.tax_disposition, native_id: null, label: 'Retain source-supported ' + entry.result.tax_disposition});
    const selected = this.selected(name, entry, choices);
    if (selected) return {status: 'selected', tax_id: selected.choice.native_id,
      tax_disposition: selected.choice.native_id === null ? selected.choice.id : 'native',
      review: selected.resolution, confidence: originalConfidence(entry), needs_attention: false};
    if (entry.result.status !== 'selected' || weak(entry.scores)) this.review(name, entry, {
      owner: 'sol', reason: entry.result.reason ?? 'tax_classification_uncertain',
      question: 'Which source-supported native VAT treatment applies to this line?', evidence: {
        line, taxContext: input.taxContext, sourcePart: input.sourcePart}, choices,
      selected: choices.find(c => c.native_id === entry.result.tax_id)?.id ?? null, scores: entry.scores});
    return {...entry.result, confidence: entry.scores.length ? Math.min(...entry.scores.map(s => s.minimum ?? 0)) : null,
      needs_attention: entry.result.status !== 'selected' || weak(entry.scores)};
  }
  payment(reply, packet, scores) {
    const dependency = hash(packet), answers = structuredClone(reply.answers);
    for (const name of ['trigger', 'term']) {
      // No invoice-date native term can represent a missing delivery event.
      // Resolve the event fact rather than asking Sol to force a term choice.
      if (name === 'term' && answers.trigger.choice === 'external_event') continue;
      const component = 'payment-' + name, entry = {dependency};
      const choices = Object.entries(packet.questions[name].criteria)
        .filter(([id]) => !['NONE', 'AMBIGUOUS'].includes(id)).map(([id, label]) => ({id, label}));
      const selected = this.selected(component, entry, choices);
      if (selected) {answers[name] = {...answers[name], choice: selected.choice.id, review: selected.resolution}; continue;}
      const score = scores.flatMap(s => s.decisions).find(s => s.name === name);
      if (!score || score.confidence < .8 || score.probability < .9 || ['NONE', 'AMBIGUOUS'].includes(score.choice))
        this.review(component, entry, {owner: 'sol', reason: 'payment_' + name + '_uncertain',
          question: packet.questions[name].instructions, evidence: {source: packet.state.source, due: packet.state.due},
          choices, selected: choices.find(c => c.id === answers[name].choice)?.id ?? null, scores: score ? [score] : []});
    }
    return answers;
  }
  missingPayment(reason) {
    return this.review('payment-fact', {dependency: hash([this.bill.facts.payment_terms, this.bill.facts.due ?? null, reason])}, {
      owner: 'client', reason, question: 'Provide the source-supported payment event/due date. Preserve invoice treatment; the native due date is not source-verified.',
      evidence: {source: this.bill.facts.payment_terms, due: this.bill.facts.due ?? null}, choices: [],
      deferrable: ['payment_event_date_missing', 'source_payment_due_date_missing'].includes(reason)});
  }
}
