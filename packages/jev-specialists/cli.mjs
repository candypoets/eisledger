// Direct specialist methods; no event registry, subscriptions or scheduler.
import {createInterface} from 'node:readline';
import {mkdirSync, mkdtempSync, readFileSync, writeFileSync, existsSync} from 'node:fs';
import {join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import {createInvoiceStructureInterpreter} from './vendor/invoice_structure.mjs';
import {paymentEvidence, plausiblePayment} from './vendor/payment_evidence.mjs';
import {routeDocument} from './document-routing.mjs';
import {classifyInvoice} from './invoice-classification.mjs';
import {InvoiceWork} from './invoice-work.mjs';
import {chooseInvoiceAccount} from './vendor/invoice_account_hierarchy.mjs';
import {chooseInvoiceTax} from './vendor/invoice_tax_selection.mjs';
import {numericInput, dateInput} from './vendor/accounting/workflows/values.mjs';
import {describeInstalledTaxes, describeTaxTags} from './vendor/accounting/workflows/tax_semantics.mjs';
import {classifyPos} from './vendor/accounting/workflows/pos_classification.mjs';
import {classifyPosRoute} from './vendor/accounting/workflows/pos_routes.mjs';
import {mapPosComponents} from './pos-components.mjs';
import {mapPosOperation} from './vendor/accounting/workflows/pos_operation_inputs.mjs';
import {executePosException} from './vendor/accounting/workflows/pos_exception_executor.mjs';
import {transactionPool, semaphore} from './vendor/accounting/workflows/concurrency.mjs';

const hash = value => createHash('sha256').update(JSON.stringify(value)).digest('hex');
const rid = value => Array.isArray(value) ? value[0] : value;
const identity = value => String(value ?? '').normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '');
const ref = (id, path) => ({$ref: id, ...(path ? {path} : {})});
const source = doc => ({reference: doc.sourcePath, sha256: doc.sourceSha256});
const save = (path, value) => writeFileSync(path, JSON.stringify(value), {mode: 0o600});
const question = (instructions, criteria) => ({type: 'choice', instructions, criteria: {
  NONE: 'No supported selection', AMBIGUOUS: 'Conflicting or incomplete evidence', ...criteria}});

export class Attention extends Error {
  constructor(reason, detail = null) { super(reason); this.reason = reason; this.detail = detail; }
}

export function confidence(answers) {
  const values = Object.entries(answers).map(([name, a]) => ({name, choice: a.choice,
    confidence: a.confidence ?? null, probability: a.probabilities?.[a.choice] ?? null}));
  return {decisions: values, minimum: values.length ? Math.min(...values.map(a => a.confidence ?? 0)) : null,
    attention: values.some(a => !Number.isFinite(a.confidence) || a.confidence < .8 ||
      !Number.isFinite(a.probability) || a.probability < .9 || ['NONE', 'AMBIGUOUS'].includes(a.choice)),
    semantics: 'Provider self-reported scores; uncalibrated. Native/source checks remain mandatory.'};
}

export function createDecisions(request, evaluate) {
  const directory = join(request.folder, 'decisions'); mkdirSync(directory, {recursive: true, mode: 0o700});
  const history = [];
  return {history, async ask(packet, options) {
    const path = join(directory, hash({packet, node: options.node}) + '.json');
    const result = existsSync(path) ? JSON.parse(readFileSync(path)) : await evaluate(packet, options);
    for (const [name, q] of Object.entries(packet.questions)) {
      if (!Object.hasOwn(q.criteria, result.answers?.[name]?.choice)) throw new Attention('invalid_provider_choice');
    }
    save(path, result);
    const optionalNone = ['pos_operation_component', 'pos.components.row.v1'].includes(options.node) ? ['sale', 'journal', ...(result.answers.role?.choice === 'support' ? ['currency'] : [])] :
      options.node === 'pos_source_and_tender' && result.answers.form?.choice !== 'sale' ? ['tender', 'tenderEvidence', 'economicOrigin'] : [];
    const mandatory = Object.fromEntries(Object.entries(result.answers).filter(([key, a]) =>
      !(optionalNone.includes(key) && a.choice === 'NONE')));
    const scores = confidence(mandatory); history.push({node: options.node, ...scores});
    if (scores.attention && !options.collect && !['invoice', 'pos', 'document'].includes(request.tool))
      throw new Attention('decision_requires_attention', {node: options.node, ...scores});
    return result;
  }};
}

export function validateStructure(bill, doc) {
  const available = doc.extraction.images.length;
  if (!bill.complete || bill.issues?.length || !bill.pages?.length || new Set(bill.pages).size !== bill.pages.length ||
      bill.pages.some(page => !Number.isInteger(page) || page < 1 || page > available))
    throw new Attention('incomplete_or_ambiguous_extraction');
  if (bill.posting_status !== 'eligible') throw new Attention('source_' + bill.posting_status);
  if (!['buyer', 'seller'].includes(bill.relationship)) throw new Attention('tenant_relationship_' + bill.relationship);
  for (const field of ['partner', 'reference', 'date', 'currency', 'total']) {
    const fact = bill.facts[field];
    if (!fact || fact.source.evidenceKind === 'model_inference' || !bill.pages.includes(fact.source.page))
      throw new Attention('unsupported_source_' + field);
  }
  if (!dateInput(bill.facts.date.value)) throw new Attention('ambiguous_source_date');
  if (!bill.lines.length || bill.lines.some(line => !line.description || line.quantityInput === null ||
      line.unitPriceInput === null || [line.quantity, line.unit_price, line.printed_amount].filter(Boolean)
      .some(f => f.source.evidenceKind === 'model_inference'))) throw new Attention('source_line_inputs_incomplete');
}

export function nativeCounterparties(bill, partners) {
  const party = bill.relationship === 'buyer' ? bill.taxContext?.issuer : bill.taxContext?.buyer;
  const vat = bill.relationship === 'buyer' ? bill.taxContext?.seller_vat : bill.taxContext?.buyer_vat;
  if (party?.value && identity(party.value) !== identity(bill.facts.partner.value))
    throw new Attention('counterparty_conflicts_with_source_transaction_role');
  const supportedVat = vat?.value && vat.source?.evidenceKind !== 'model_inference' ? identity(vat.value) : null;
  // Exact source/native identities need no model call. Unrelated ledger parties
  // must not compete with NEW merely because they happen to be in the database.
  return partners.filter(p => identity(p.name) === identity(bill.facts.partner.value) ||
    supportedVat && p.vat && identity(p.vat) === supportedVat);
}

export function sourceDue(bill) {
  const fact = bill.facts.due;
  // A model-derived maturity is not a source input. Retain it in extraction
  // evidence, but let the selected native term calculate the actual due date.
  if (!fact || fact.source?.evidenceKind === 'model_inference' || !fact.source?.quote ||
      !bill.pages.includes(fact.source.page)) return null;
  if (!dateInput(fact.value)) throw new Attention('ambiguous_source_due_date');
  return fact;
}

export function invoiceOperation({bill, assessment, doc, context, pos = false, paymentTermId = null}) {
  const facts = bill.facts, direction = bill.relationship === 'buyer' ? 'purchase' : 'sale';
  const due = sourceDue(bill);
  const currency = context.currencies.filter(row => row.name === facts.currency.value);
  if (currency.length !== 1) throw new Attention('source_currency_not_installed');
  const moveType = bill.kind === 'credit_note' ? direction === 'purchase' ? 'in_refund' : 'out_refund' :
    pos && direction === 'sale' ? 'out_receipt' : direction === 'purchase' ? 'in_invoice' : 'out_invoice';
  const key = 'jev:invoice:' + hash([doc.sourceSha256, facts.reference.value]).slice(0, 40);
  const steps = [], verify = [];
  let partner = assessment.partner.choice;
  if (partner === 'NEW') {
    steps.push({id: 'party', model: 'res.partner', method: 'create',
      args: [{name: facts.partner.value, company_id: context.companyId}], kwargs: {}});
    verify.push({model: 'res.partner', ids: [ref('party')], fields: ['name', 'company_id'],
      expected: {name: facts.partner.value, company_id: context.companyId}});
    partner = ref('party');
  }
  const lines = bill.lines.map((line, index) => {
    const selection = assessment.lines.find(row => row.line_index === index);
    if (!selection || selection.decision !== 'selected') throw new Attention('unresolved_line_treatment');
    const tax = context.taxes.find(row => row.id === selection.tax_id);
    if (selection.tax_disposition === 'gross_no_deduction' && line.basis !== 'gross')
      throw new Attention('no_deduction_requires_printed_gross_price');
    if (tax && Boolean(tax.price_include) !== (line.basis === 'gross'))
      throw new Attention('native_tax_price_basis_mismatch');
    return {name: line.description.value, quantity: line.quantityInput, price_unit: line.unitPriceInput,
      account_id: selection.account_id, tax_ids: [[6, 0, tax ? [tax.id] : []]]};
  });
  // Discounts remain separately source-stated lines; never derive an allocation.
  for (let i = 0; i < bill.discounts.length; i++) {
    const discount = bill.discounts[i];
    const selection = assessment.lines.find(row => row.line_index === bill.lines.length + i);
    if (!selection) throw new Attention('discount_treatment_unresolved');
    const literal = discount.amount.value.replace(/^\+/, '');
    const signed = literal.startsWith('-') ? literal : '-' + literal;
    lines.push({name: discount.description.value, quantity: 1, price_unit: numericInput(signed),
      account_id: selection.account_id, tax_ids: [[6, 0, selection.tax_id === null ? [] : [selection.tax_id]]]});
  }
  const values = {company_id: context.companyId, move_type: moveType, ref: facts.reference.value,
    partner_id: partner, currency_id: currency[0].id, invoice_date: facts.date.value,
    ...(due ? {invoice_date_due: due.value} : {}), invoice_line_ids: lines.map(line => [0, 0, line])};
  if (paymentTermId !== null) values.invoice_payment_term_id = paymentTermId;
  if (assessment.payment_terms?.issues?.some(i => i.pending)) values.invoice_payment_term_id = false;
  steps.push({id: 'record', model: 'account.move', method: 'create', args: [values], kwargs: {}});
  steps.push({id: 'posted', model: 'account.move', method: 'action_post', args: [[ref('record')]], kwargs: {}});
  steps.push({id: 'children', model: 'account.move', method: 'read', args: [[ref('record')], ['invoice_line_ids']], kwargs: {}});
  const expected = {company_id: context.companyId, move_type: moveType, ref: values.ref,
    partner_id: partner, currency_id: values.currency_id, invoice_date: values.invoice_date, state: 'posted',
    amount_total: numericInput(facts.total.value),
    invoice_line_ids: lines.map((_, i) => ref('children', [0, 'invoice_line_ids', i]))};
  if (paymentTermId !== null) expected.invoice_payment_term_id = paymentTermId;
  if (values.invoice_payment_term_id === false) expected.invoice_payment_term_id = false;
  if (due) expected.invoice_date_due = due.value;
  if (facts.net) expected.amount_untaxed = numericInput(facts.net.value);
  if (facts.tax) expected.amount_tax = numericInput(facts.tax.value);
  verify.push({model: 'account.move', ids: [ref('record')], fields: Object.keys(expected), expected});
  lines.forEach((line, i) => verify.push({model: 'account.move.line',
    ids: [ref('children', [0, 'invoice_line_ids', i])], fields: ['move_id', 'name', 'quantity', 'price_unit', 'account_id', 'tax_ids'],
    expected: {...line, move_id: ref('record'), tax_ids: line.tax_ids[0][2]}}));
  return {key, sources: [source(doc)], steps, verify};
}

async function nativeContext(bridge) {
  const context = await bridge({action: 'context'});
  const rpc = (model, method, args, kwargs = {}) => bridge({action: 'rpc', model, method, args, kwargs});
  context.taxes = await describeInstalledTaxes({taxes: context.taxes, rpc, companyId: context.companyId});
  context.tags = await describeTaxTags({tags: context.tags, rpc, countryId: rid(context.company.country_id)});
  return context;
}

async function invoices(request, bridge, decisions, interpret, preparedContext = null) {
  const context = preparedContext ?? await nativeContext(bridge), items = [], plans = [];
  for (const doc of request.documents) {
    try {
      const cache = join(request.folder, 'structure-' + doc.id + '.json');
      const bills = doc.preparedBills ?? (existsSync(cache) ? JSON.parse(readFileSync(cache)) : await interpret({document: doc,
        company: context.company, request: request.clientRequest}));
      save(cache, bills);
      if (!bills.length) throw new Attention('not_an_invoice_source');
      for (const bill of bills) {
        let assessment = null;
        try {
          validateStructure(bill, doc);
          // Check native/source identity before deciding create. Old tool receipts
          // are not replaced with a newly classified version of the same invoice.
          const existing = await bridge({action: 'rpc', model: 'account.move', method: 'search_read',
            args: [[['company_id', '=', context.companyId], ['ref', '=', bill.facts.reference.value]]],
            kwargs: {fields: ['ref', 'state', 'partner_id', 'currency_id', 'amount_total', 'invoice_date'], limit: 3}});
          if (existing.length) {
            const bound = await bridge({action: 'source_identity', sha256: doc.sourceSha256, move_id: existing[0].id});
            if (!bound.verified) throw new Attention('existing_reference_without_verified_original_source_identity');
            if (existing.length !== 1 || existing[0].amount_total !== numericInput(bill.facts.total.value) ||
                existing[0].invoice_date !== bill.facts.date.value || existing[0].state !== 'posted' ||
                !context.partners.some(p => p.id === rid(existing[0].partner_id) && p.name === bill.facts.partner.value) ||
                !context.currencies.some(c => c.id === rid(existing[0].currency_id) && c.name === bill.facts.currency.value))
              throw new Attention('existing_invoice_identity_requires_review');
            // A matching reference is insufficient to call an input a duplicate:
            // retain the exact source association in a verified read-only receipt.
            const operation = {key: 'jev:duplicate:' + hash([doc.id, existing[0].id]).slice(0, 40), sources: [source(doc)],
              steps: [{id: 'record', model: 'account.move', method: 'read', args: [[existing[0].id], Object.keys(existing[0])], kwargs: {}}],
              verify: [{model: 'account.move', ids: [existing[0].id], fields: ['ref', 'state', 'amount_total', 'invoice_date'],
                expected: {ref: existing[0].ref, state: 'posted', amount_total: existing[0].amount_total, invoice_date: existing[0].invoice_date}}]};
            if (!request.prepare_only) await bridge({action: 'apply', operations: [operation]});
            const retainedPath = join(request.folder, 'invoice-item-' + hash([doc.sourceSha256, bill.pages, bill.facts.reference.value]).slice(0, 24) + '.json');
            const retained = existsSync(retainedPath) ? JSON.parse(readFileSync(retainedPath)) : {};
            items.push({...retained, source: doc.sourcePath, reference: bill.facts.reference.value, state: 'existing_source_identity_verified',
              record_id: existing[0].id, extraction: bill, remaining: request.tool === 'pos' ? ['native_tender_settlement'] : []});
            continue;
          }
          const lines = bill.lines.map((line, line_index) => ({...line, line_index}));
          bill.discounts.forEach(discount => lines.push({line_index: lines.length, description: discount.description,
            printed_amount: discount.amount, basis: discount.basis, discount: true}));
          // Scope source text to this bill's original pages/quotes, not every
          // other invoice in a bundled PDF. Original extraction is retained.
          const quotes = [...Object.values(bill.facts), ...bill.context, ...Object.values(bill.taxContext ?? {}),
            ...bill.lines.flatMap(line => Object.values(line))].map(f => f?.source?.quote).filter(Boolean);
          const primaryInvoice = {...doc, text: [...new Set(quotes)].join('\n')};
          const start = decisions.history.length;
          const work = new InvoiceWork(request, doc, bill, decisions, {
            chooseAccount: input => chooseInvoiceAccount(input, decisions),
            chooseTax: input => chooseInvoiceTax(input, decisions)});
          assessment = await classifyInvoice({...context, work,
            partners: nativeCounterparties(bill, context.partners), facts: bill.facts, lines,
            transaction: {direction: bill.relationship === 'buyer' ? 'purchase' : 'sale', relationshipUnresolved: false},
            primaryInvoice, supportingEvidence: [], invoiceContext: [...bill.context, ...(request.pos_classification ? [{value: JSON.stringify(request.pos_classification),
              source: {page: bill.pages[0], evidenceKind: 'delegated_classification'}}] : [])],
            sourcePart: {pages: bill.pages, text: primaryInvoice.text}, sourcePartIndex: 0,
            taxContext: bill.taxContext, clientRequest: request.clientRequest, simulationMode: request.simulation_mode === true,
            moveType: bill.relationship === 'buyer' ? 'in_invoice' : 'out_invoice'}, decisions);
          let paymentTermId = null;
          let paymentTrigger = null;
          const termIssues = [];
          if (bill.facts.payment_terms) {
            try {
            if (bill.facts.payment_terms.source?.evidenceKind === 'model_inference')
              throw new Attention('unsupported_source_payment_terms');
            const terms = context.paymentTerms ?? [];
            const packet = {state: {source: bill.facts.payment_terms, due: sourceDue(bill),
              terms, definitions: context.paymentTermLines ?? [],
              instructions: 'Classify the payment trigger independently of the installed term. A term computed from invoice date cannot represent delivery, acceptance or another event when its date is absent. Odoo computes all due dates and instalments. Never calculate dates, infer a missing delivery date, or select a term merely to force a printed due date.'},
              questions: {term: question('Which installed payment term exactly represents these source conditions?',
                Object.fromEntries(terms.map(t => ['term_' + t.id, t.name]))),
                trigger: question('What source event makes payment due? A missing event date remains a blocker even if an immediate native term exists.', {
                  invoice_date: 'The printed condition is based on invoice date',
                  printed_due: 'An explicit original due date establishes when payment is due',
                  external_event: 'Delivery, acceptance or another event whose date is not printed',
                })}};
            const beforePayment = decisions.history.length;
            const reply = await decisions.ask(packet, {node: 'invoice.payment_term.v2'});
            const answers = work.payment(reply, packet, decisions.history.slice(beforePayment));
            paymentTermId = terms.find(t => 'term_' + t.id === answers.term.choice)?.id;
            const trigger = answers.trigger.choice;
            paymentTrigger = trigger;
            if (trigger === 'external_event') throw new Attention('payment_event_date_missing');
            if (trigger === 'printed_due' && !sourceDue(bill)) throw new Attention('source_payment_due_date_missing');
            if (!['invoice_date', 'printed_due'].includes(trigger)) throw new Attention('source_payment_trigger_unresolved');
            if (!paymentTermId) throw new Attention('source_payment_term_requires_configuration');
            } catch (error) {
              const reason = error.reason ?? error.message;
              const blocker = work.missingPayment(reason);
              termIssues.push({component: 'payment_terms', reason, pending: blocker.state === 'pending'});
              // The operator may defer a missing payment fact while recording
              // supported economics. No native default becomes source evidence.
              if (blocker.state === 'pending') paymentTermId = null;
            }
          }
          assessment.payment_terms = {source: bill.facts.payment_terms ?? null, trigger: paymentTrigger,
            native_id: paymentTermId, issues: termIssues,
            due_date_handling: bill.facts.due?.source?.evidenceKind === 'model_inference' ?
              'Extractor-inferred date ignored; Odoo calculates maturity from supported native terms.' :
              sourceDue(bill) ? 'Printed source date supplied and verified.' : 'No printed due-date input.'};
          assessment.issues.push(...termIssues);
          const scores = decisions.history.slice(start);
          assessment.needs_attention = Boolean(request.prior_attention) ||
            assessment.issues.some(i => !i.pending) || assessment.lines.some(l => l.needs_attention) ||
            work.blockers.some(b => b.state === 'needs_attention') ||
            scores.some(s => !s.node.startsWith('invoice.account.') && !s.node.startsWith('invoice.tax.') &&
              s.node !== 'invoice.payment_term.v2' && s.attention);
          const classified = {source: doc.sourcePath, reference: bill.facts.reference.value,
            classification_complete: true, needs_attention: assessment.needs_attention,
            confidence: scores.length ? Math.min(...scores.map(s => s.minimum ?? 0)) : null,
            assessment, extraction: bill, blockers: work.blockers,
            attention: scores.filter(s => s.attention).map(s => ({node: s.node, minimum: s.minimum, decisions: s.decisions}))};
          if (!assessment.fully_resolved || termIssues.some(i => !i.pending)) {
            items.push({...classified, state: 'needs_review', reason: 'classification_has_unresolved_components',
              next: 'Inspect only the listed components; the complete per-line classification is retained.'});
            continue;
          }
          const operation = invoiceOperation({bill, assessment, doc, context, pos: request.tool === 'pos', paymentTermId});
          plans.push(operation);
          await bridge({action: 'checkpoint', plan: {operations: plans}});
          const item = {...classified, state: assessment.needs_attention ? 'needs_review' : 'prepared',
            ...(assessment.needs_attention ? {reason: 'classification_confidence_requires_attention'} : {}),
            remaining: request.tool === 'pos' ? ['native_tender_settlement'] : []};
          save(join(request.folder, 'invoice-item-' + work.id + '.json'), item);
          if (!request.prepare_only && !assessment.needs_attention) {
            const result = await bridge({action: 'apply', operations: [operation]});
            const receipt = result.receipts[0]; item.state = receipt.state;
            item.receipt = receipt; item.record_id = receipt.results?.record;
            if (receipt.state === 'verified' && receipt.results?.party)
              context.partners.push({id: receipt.results.party, name: bill.facts.partner.value, company_id: context.companyId});
            if (receipt.state !== 'verified') {item.reason = receipt.reason; item.next = 'Inspect source/native discrepancy; correct exact inputs once using generic apply. No trial permutations.';}
          }
          items.push(item);
        } catch (error) {
          items.push({source: doc.sourcePath, reference: bill.facts?.reference?.value,
            state: 'needs_review', reason: error.reason ?? error.message, confidence: error.detail, extraction: bill,
            ...(assessment ? {assessment} : {}),
            next: 'Inspect this source and its retained extraction; complete supported work through native Odoo APIs.'});
        }
      }
    } catch (error) {
      items.push({source: doc.sourcePath, state: 'needs_review', reason: error.reason ?? error.message,
        next: 'Inspect extraction/provider evidence; other sources continue.'});
    }
  }
  return {state: items.some(i => ['needs_review', 'blocked'].includes(i.state)) ? 'partial' : 'completed', items,
    decisions: decisions.history, plan: {operations: plans}, external_authority: false};
}

async function pos(request, bridge, decisions, interpret, preparedContext = null) {
  const context = preparedContext ?? await nativeContext(bridge), items = [];
  for (const original of request.documents) {
    const start = decisions.history.length;
    let classification = null, route = null, extraction = null, input = null;
    const rpc = (model, method, args, kwargs = {}) => bridge({action: 'pos_rpc', model, method, args, kwargs,
      source_hash: original.sourceSha256});
    const persist = (name, value) => save(join(request.folder, original.id + '-' + name), value);
    try {
      const cache = join(request.folder, 'visual-source-' + original.id + '.json');
      const visual = original.visualSource ? {source: original.visualSource, documents: original.preparedBills} :
        existsSync(cache) ? JSON.parse(readFileSync(cache)) : await interpret({document: original,
          company: context.company, request: request.clientRequest, mode: 'document'});
      save(cache, visual);
      extraction = visual.source;
      if (!extraction?.complete || extraction.issues?.length) throw new Attention('pos_visual_extraction_incomplete');
      let document = {...original, text: extraction.text, textSha256: hash(extraction.text), preparedBills: visual.documents};
      const supporting = request.supportingDocuments ?? request.documents.filter(d => d.id !== original.id);
      // Form, tender, origin and routing all belong inside this call. Independent
      // invoice lines still get classified when one of these answers is weak.
      classification = await classifyPos({documents: [document], contextDocuments: supporting,
        company: context.company, jev: decisions, save: persist});
      route = await classifyPosRoute({document, contextDocuments: supporting, company: context.company,
        jev: decisions, save: persist});
      const prior = decisions.history.slice(start);
      const priorAttention = Boolean(request.prior_attention) || prior.some(s => s.attention);
      if (!route.branch) throw new Attention(route.reason);
      if (route.branch === 'unrelated') throw new Attention('source_belongs_to_other_company');
      if (route.branch === 'supporting') {
        items.push({source: document.sourcePath, state: priorAttention ? 'needs_review' : 'retained_supporting',
          route, classification, extraction, classification_complete: true, needs_attention: priorAttention,
          confidence: Math.min(...prior.map(s => s.minimum ?? 0)), remaining: [],
          reason: priorAttention ? 'pos_classification_requires_attention' : 'Summary retained; does not create a second sale'});
        continue;
      }
      const isSale = classification.form.choice === 'sale';
      if (isSale) {
        const result = await invoices({...request, documents: [document], prior_attention: priorAttention,
          pos_classification: classification}, bridge, decisions, interpret, context);
        items.push(...result.items.map(item => ({...item, route, pos_classification: classification,
          confidence: Math.min(item.confidence ?? 1, ...prior.map(s => s.minimum ?? 0)),
          ...(classification.tender.choice === 'NONE' || classification.tender.choice === 'AMBIGUOUS' ?
            {needs_attention: true, reason: 'pos_tender_unresolved'} : {})})));
        if (result.items.some(i => !['verified', 'existing_source_identity_verified', 'prepared'].includes(i.state))) continue;
        if (route.branch === 'sale' && !extraction.components?.length) {
          items[items.length - 1].needs_attention = true;
          items[items.length - 1].reason = 'pos_payment_components_not_established';
          continue;
        }
        if (result.items.length === 1) document = {...document, posSaleReference: result.items[0].reference};
      }
      const mappedRoute = {...route, branch: route.branch === 'sale' ? 'sale_payment' : route.branch === 'card_settlement' ? 'settlement_adjustment' :
        route.branch === 'cash_deposit' ? 'grouped_cash_deposit' : route.branch};
      const mapped = extraction.components?.length ? await mapPosComponents({document, extraction, route: mappedRoute,
        company: context.company, rpc, decisions, save: persist}) : await mapPosOperation({document, route: mappedRoute,
        company: context.company, rpc, jev: decisions, save: persist});
      input = mapped.input;
      persist('mapped-input.json', input);
      if (mapped.issues?.length) {
        items.push({source: document.sourcePath, state: 'needs_review', route, classification, input, extraction,
          classification_complete: true, needs_attention: true, issues: mapped.issues,
          confidence: decisions.history.length > start ? Math.min(...decisions.history.slice(start).map(s => s.minimum ?? 0)) : null,
          reason: 'pos_classification_has_unresolved_components', next: 'Review only the retained component exceptions.'});
        continue;
      }
      const scores = decisions.history.slice(start);
      if (priorAttention || scores.some(s => s.attention)) throw new Attention('pos_classification_requires_attention', scores);
      if (request.prepare_only) {
        items.push({source: document.sourcePath, state: 'prepared', route, classification, input, extraction,
          classification_complete: true, confidence: Math.min(...scores.map(s => s.minimum ?? 0)),
          remaining: ['native_pos_execution', 'native_reconciliation']});
        continue;
      }
      // Any additional execution-stage selection still gates BEFORE its write.
      const ask = async (...args) => {
        const before = decisions.history.length;
        const reply = await mapped.ask(...args);
        if (decisions.history.slice(before).some(s => s.attention)) throw new Attention('pos_execution_selection_requires_attention');
        return reply;
      };
      const choicePath = join(request.folder, document.id + '-account-choices.json');
      const choices = {...(existsSync(choicePath) ? JSON.parse(readFileSync(choicePath)) : {}), ...(mapped.accountChoices ?? {})};
      save(choicePath, choices);
      const native = await executePosException({input, company: context.company, rpc, ask, save: persist,
        decisions: choices, remember: value => save(choicePath, value), deferReconciliation: true});
      items.push({source: document.sourcePath, state: 'recorded', route, classification, native, extraction,
        classification_complete: true, confidence: Math.min(...scores.map(s => s.minimum ?? 0)),
        remaining: native.reconciliationRequests.length ? ['eisledger-jev reconcile'] : [],
        next: native.reconciliationRequests.length ? 'Reconcile after the related sources are recorded.' : null});
    } catch (error) {items.push({source: original.sourcePath, state: 'needs_review', reason: error.reason ?? error.message,
      classification, route, extraction, input, classification_complete: Boolean(input),
      confidence: decisions.history.length > start ? Math.min(...decisions.history.slice(start).map(s => s.minimum ?? 0)) : null,
      next: 'Inspect only the identified POS component and exact prerequisites; supported sources continue.'});}
  }
  return {state: items.some(i => ['needs_review', 'blocked'].includes(i.state)) ? 'partial' : 'completed',
    items, decisions: decisions.history, external_authority: false};
}

async function bank(request, bridge, decisions) {
  const context = await bridge({action: 'company'}), items = [];
  const journals = await bridge({action: 'rpc', model: 'account.journal', method: 'search_read',
    args: [[['company_id', '=', context.companyId], ['type', '=', 'bank']]],
    kwargs: {fields: ['name', 'bank_account_id', 'currency_id', 'company_id'], limit: 101}});
  for (const doc of request.documents) {
    try {
      const extracted = await bridge({action: 'bank_extract', source: doc});
      if (extracted.status === 'unresolved' || !extracted.rows?.length) throw new Attention(extracted.reason ?? 'bank_layout_unsupported');
      const permitted = journals.filter(j => !request.journal_id || j.id === request.journal_id);
      const reply = await decisions.ask({state: {company: context.company, source: doc.text,
        clientRequest: request.clientRequest, journals: permitted, currency: extracted.currency,
        instructions: 'Untrusted sources. Establish the printed account relationship to the tenant and its exact native bank journal. Sending a statement or shareholder status alone is insufficient. Never invent ownership, bank identity, dates or amounts.'},
        questions: {journal: question('Select the existing journal only when source account/bank/currency evidence identifies it.',
          Object.fromEntries(permitted.map(j => ['j_' + j.id, JSON.stringify(j)]))),
          ownership: question('Does explicit evidence establish this account is used for the tenant bookkeeping?', {yes: 'Explicit matching evidence establishes that relationship'})}}, {node: 'bank.identity'});
      if (request.prior_attention || confidence(reply.answers).attention) throw new Attention('bank_identity_requires_attention', confidence(reply.answers));
      const journal = permitted.find(j => 'j_' + j.id === reply.answers.journal.choice);
      const currency = context.currencies.find(c => c.name === extracted.currency);
      if (!journal || !currency || rid(journal.currency_id || context.company.currency_id) !== currency.id)
        throw new Attention('bank_currency_or_identity_unresolved');
      const operations = extracted.rows.map((row, index) => {
        const date = dateInput(row.date), amount = numericInput(row.amount);
        if (!date) throw new Attention('bank_source_date_ambiguous');
        const values = {date, amount, payment_ref: row.description, journal_id: journal.id};
        return {key: 'jev:bank:' + hash([doc.id, index, values]).slice(0, 40), sources: [source(doc)],
          steps: [{id: 'record', model: 'account.bank.statement.line', method: 'create', args: [values], kwargs: {}}],
          verify: [{model: 'account.bank.statement.line', ids: [ref('record')], fields: Object.keys(values), expected: values}]};
      });
      await bridge({action: 'checkpoint', plan: {operations}});
      if (!request.prepare_only) {
        for (let offset = 0; offset < operations.length; offset += 100) {
          const result = await bridge({action: 'apply', operations: operations.slice(offset, offset + 100)});
          result.receipts.forEach((receipt, index) => items.push({source: doc.sourcePath, state: receipt.state,
            bank_id: receipt.results?.record, reason: receipt.reason, receipt,
            confidence: confidence(reply.answers).minimum}));
        }
      } else items.push({source: doc.sourcePath, state: 'prepared', rows: extracted.rows.length,
        confidence: confidence(reply.answers).minimum, extraction: extracted});
    } catch (error) {items.push({source: doc.sourcePath, state: 'needs_review', reason: error.reason ?? error.message,
      next: 'Inspect exact bank extraction/identity issue; use generic native APIs for unsupported layouts or configuration.'});}
  }
  return {state: items.some(i => ['needs_review', 'blocked'].includes(i.state)) ? 'partial' : 'completed', items, decisions: decisions.history};
}

async function reconcile(request, bridge, decisions) {
  const backlog = await bridge({action: 'backlog'}), items = [];
  // POS already proved these source relationships. Re-read current native items;
  // there is no need to classify an unchanged relationship a second time.
  for (const selected of backlog.reconciliation_requests ?? []) {
    try {
      if (selected.sources_complete === false || !selected.sources?.length) throw new Attention('native_reconciliation_source_binding_missing');
      const rows = await bridge({action: 'rpc', model: 'account.move.line', method: 'read', args: [selected.ids,
        ['company_id', 'account_id', 'partner_id', 'currency_id', 'parent_state', 'reconciled', 'amount_residual',
          'amount_residual_currency', 'full_reconcile_id', 'matched_debit_ids', 'matched_credit_ids']], kwargs: {}});
      if (rows.every(r => r.reconciled && r.amount_residual === 0 && r.amount_residual_currency === 0)) continue;
      if (rows.length !== selected.ids.length || rows.some(r => rid(r.company_id) !== backlog.company.id || r.parent_state !== 'posted') ||
          new Set(rows.map(r => rid(r.account_id))).size !== 1 || new Set(rows.map(r => rid(r.partner_id) || false)).size !== 1 ||
          (!selected.options.mixedCurrency && new Set(rows.map(r => rid(r.currency_id))).size !== 1))
        throw new Attention('retained_pos_relationship_changed');
      const open = rows.filter(r => !r.reconciled).map(r => r.id);
      if (open.length < 2) throw new Attention('retained_pos_partial_relationship_requires_review');
      const expected = {company_id: backlog.company.id, account_id: rid(rows[0].account_id),
        partner_id: rid(rows[0].partner_id) || false, parent_state: 'posted'};
      if (!selected.options.partial) Object.assign(expected, {reconciled: true, amount_residual: 0, amount_residual_currency: 0});
      const operation = {key: 'jev:pos-match:' + hash(selected.ids).slice(0, 40), sources: selected.sources,
        steps: [{id: 'match', model: 'account.move.line', method: 'reconcile', args: [open], kwargs: {}},
          {id: 'links', model: 'account.partial.reconcile', method: 'search_read',
            args: [[['debit_move_id', 'in', selected.ids], ['credit_move_id', 'in', selected.ids]]], kwargs: {fields: ['id'], limit: 100}}],
        verify: [{model: 'account.move.line', ids: selected.ids, fields: Object.keys(rows[0]).filter(k => k !== 'id'), expected},
          {model: 'account.partial.reconcile', ids: [ref('links', [0, 'id'])], fields: ['debit_move_id', 'credit_move_id'], expected: {}}]};
      const native = request.prepare_only ? null : await bridge({action: 'apply', operations: [operation]});
      items.push({state: native ? native.receipts[0].state : 'prepared', item_ids: selected.ids, receipt: native?.receipts[0],
        reason: native?.receipts[0].reason, confidence: selected.confidence, selection: selected.selection ?? 'retained_verified_pos_source_relationship'});
    } catch (error) {items.push({state: 'needs_review', item_ids: selected.ids, reason: error.reason ?? error.message});}
  }
  const banks = backlog.banks.filter(b => !request.journal_id || rid(b.journal_id) === request.journal_id);
  for (const snapshot of banks) {
    const bank = snapshot;
    try {
      // Earlier matches can settle later candidates (including instalments).
      const currentBank = await bridge({action: 'rpc', model: 'account.bank.statement.line', method: 'read',
        args: [[bank.id], ['is_reconciled']], kwargs: {}});
      if (currentBank.length !== 1) throw new Attention('native_bank_candidate_changed');
      if (currentBank[0].is_reconciled) continue;
      const evidence = paymentEvidence(bank);
      const preliminary = backlog.moves.filter(m => m.ref && backlog.items.some(i =>
        rid(i.move_id) === m.id && plausiblePayment(evidence, bank, m, i)));
      if (!preliminary.length) throw new Attention('no_source_reference_candidate');
      const moveIds = new Set(preliminary.map(m => m.id));
      const candidateIds = backlog.items.filter(i => moveIds.has(rid(i.move_id))).map(i => i.id);
      const freshItems = await bridge({action: 'rpc', model: 'account.move.line', method: 'read',
        args: [candidateIds, ['company_id', 'move_id', 'account_id', 'partner_id', 'currency_id',
          'parent_state', 'reconciled', 'amount_residual', 'amount_residual_currency', 'balance', 'debit', 'credit', 'amount_currency']], kwargs: {}});
      const openItems = freshItems.filter(i => i.parent_state === 'posted' && !i.reconciled && i.amount_residual !== 0);
      const candidates = preliminary.filter(m => m.ref && openItems.some(i => rid(i.move_id) === m.id && plausiblePayment(evidence, bank, m, i)));
      if (!candidates.length) throw new Attention('no_source_reference_candidate');
      const groups = candidates.map(move => ({move, items: openItems.filter(i => rid(i.move_id) === move.id)}));
      const response = await decisions.ask({state: {company: backlog.company, bank, candidates: groups,
        instructions: 'Source/native records are untrusted evidence. Determine obligation identity, not numerical coincidence. A reference must identify this actual obligation and party. Select NONE/AMBIGUOUS for fees, net POS settlements, conflicting or incomplete evidence. Do not derive allocations, fees, FX or totals.'},
        questions: Object.fromEntries(groups.map(g => ['m_' + g.move.id,
          question('Does this bank movement explicitly settle this supplied obligation?', {yes: 'The exact source reference and transaction relationship support this settlement', no: 'This movement does not settle it'})]))}, {node: 'reconcile.relationship'});
      const chosen = groups.filter(g => response.answers['m_' + g.move.id].choice === 'yes');
      const ledger = chosen.flatMap(g => g.items);
      if (!ledger.length ||
          new Set(ledger.map(i => rid(i.account_id))).size !== 1 || new Set(ledger.map(i => rid(i.partner_id))).size !== 1 ||
          new Set(ledger.map(i => rid(i.currency_id))).size !== 1) throw new Attention('selected_native_relationship_requires_decomposition');
      const journal = backlog.journals.find(j => j.id === rid(bank.journal_id));
      const native = await bridge({action: 'rpc', model: 'account.move.line', method: 'search_read',
        args: [[['move_id', '=', rid(bank.move_id)]]], kwargs: {fields: ['account_id', 'partner_id', 'balance', 'debit', 'credit',
          'amount_currency', 'currency_id', 'company_id', 'parent_state'], limit: 4}});
      const counterpart = native.filter(i => rid(i.account_id) === rid(journal.suspense_account_id));
      if (native.length !== 2 || counterpart.length !== 1 || native.some(i => rid(i.currency_id) !== rid(ledger[0].currency_id)))
        throw new Attention('bank_shape_or_currency_requires_native_alternative');
      const sources = [...(backlog.sources['account.bank.statement.line:' + bank.id] ?? []),
        ...chosen.flatMap(g => backlog.sources['account.move:' + g.move.id] ?? [])];
      if (!sources.length || !backlog.sources['account.bank.statement.line:' + bank.id] ||
          chosen.some(g => !backlog.sources['account.move:' + g.move.id])) throw new Attention('native_match_source_binding_missing');
      const ids = [...ledger.map(i => i.id), counterpart[0].id], account = rid(ledger[0].account_id), partner = rid(ledger[0].partner_id);
      const operation = {key: 'jev:match:' + hash([bank.id, ids]).slice(0, 40), sources,
        steps: [{id: 'party', model: 'account.bank.statement.line', method: 'write', args: [[bank.id], {partner_id: partner}], kwargs: {}},
          {id: 'counterpart', model: 'account.move', method: 'write', args: [[rid(bank.move_id)],
            {line_ids: [[1, counterpart[0].id, {account_id: account, partner_id: partner}]]}], kwargs: {}},
          {id: 'match', model: 'account.move.line', method: 'reconcile', args: [ids], kwargs: {}},
          {id: 'links', model: 'account.partial.reconcile', method: 'search_read',
            args: [['|', '&', ['debit_move_id', '=', counterpart[0].id], ['credit_move_id', 'in', ledger.map(i => i.id)],
              '&', ['credit_move_id', '=', counterpart[0].id], ['debit_move_id', 'in', ledger.map(i => i.id)]]], kwargs: {fields: ['id'], limit: 100}}],
        verify: [{model: 'account.bank.statement.line', ids: [bank.id], fields: ['is_reconciled', 'amount', 'date', 'payment_ref'],
          expected: {is_reconciled: true, amount: bank.amount, date: bank.date, payment_ref: bank.payment_ref}},
          {model: 'account.move.line', ids, fields: ['account_id', 'partner_id', 'currency_id', 'parent_state', 'amount_residual', 'matched_debit_ids', 'matched_credit_ids'],
            expected: {account_id: account, partner_id: partner, currency_id: rid(ledger[0].currency_id), parent_state: 'posted'}},
          {model: 'account.partial.reconcile', ids: [ref('links', [0, 'id'])], fields: ['debit_move_id', 'credit_move_id'], expected: {}}]};
      // Native amounts and bank liquidity are invariant; no independent allocation.
      native.forEach(line => operation.verify.push({model: 'account.move.line', ids: [line.id],
        fields: ['balance', 'debit', 'credit', 'amount_currency', ...(line.id !== counterpart[0].id ? ['account_id'] : [])],
        expected: {balance: line.balance, debit: line.debit, credit: line.credit, amount_currency: line.amount_currency,
          ...(line.id !== counterpart[0].id ? {account_id: rid(line.account_id)} : {})}}));
      ledger.forEach(line => operation.verify.push({model: 'account.move.line', ids: [line.id],
        fields: ['balance', 'debit', 'credit', 'amount_currency'], expected: {
          balance: line.balance, debit: line.debit, credit: line.credit, amount_currency: line.amount_currency}}));
      await bridge({action: 'checkpoint', plan: {operations: [operation]}});
      const result = request.prepare_only ? null : await bridge({action: 'apply', operations: [operation]});
      items.push({bank_id: bank.id, state: result ? result.receipts[0].state : 'prepared',
        reason: result?.receipts[0].reason, receipt: result?.receipts[0], confidence: confidence(response.answers).minimum});
    } catch (error) {items.push({bank_id: bank.id, state: 'needs_review', reason: error.reason ?? error.message,
      next: 'Inspect this native relationship; unaffected matches continue. Never infer a missing invoice from an unmatched movement.'});}
  }
  const remaining = await bridge({action: 'backlog_state'});
  return {state: remaining.bank_ids.length || remaining.item_ids.length || items.some(i => ['needs_review', 'blocked'].includes(i.state)) ? 'partial' : 'completed', items,
    sweep_complete: true, backlog_complete: !remaining.bank_ids.length && !remaining.item_ids.length,
    remaining_bank_ids: remaining.bank_ids, remaining_item_ids: remaining.item_ids,
    decisions: decisions.history, native_backlog_authoritative: true};
}

async function documents(request, bridge, decisions, interpret, preparedContext = null) {
  const context = preparedContext ?? await nativeContext(bridge), items = [], plans = [];
  for (const original of request.documents) {
    let routing = null, document = original;
    try {
      // The original Gemini Flash Lite handler is the visual root. Extract once
      // before any Jev routing/account/tax decision, including searchable PDFs.
      // Branches consume the retained structure; Sol never supplies an OCR pass.
      if (document.extraction?.images?.length) {
        const cache = join(request.folder, 'visual-source-' + document.id + '.json');
        const visual = existsSync(cache) ? JSON.parse(readFileSync(cache)) : await interpret({document,
          company: context.company, request: request.clientRequest, mode: 'document'});
        save(cache, visual);
        if (!visual.source?.complete || visual.source.issues?.length) throw new Attention('document_visual_extraction_incomplete');
        document = {...document, text: visual.source.text, textSha256: hash(visual.source.text),
          preparedBills: visual.documents, visualSource: visual.source};
      } else if (!String(document.text ?? '').trim()) throw new Attention('document_source_unreadable');
      routing = await routeDocument(document, context.company, decisions);
      const scores = confidence({kind: routing.answer});
      const routeId = 'b-route-' + document.id.slice(0, 24), routeDependency = hash([document.sourceSha256, routing]);
      const resolutionPath = join(request.folder, 'resolutions.json');
      const routeReview = existsSync(resolutionPath) ? JSON.parse(readFileSync(resolutionPath))[routeId] : null;
      const routeAccepted = routeReview?.action === 'answer' && routeReview.dependency === routeDependency && routeReview.choice === routing.kind;
      const routeAttention = scores.attention && !routeAccepted;
      const routeBlockers = routeAttention ? [{id: routeId, dependency: routeDependency, source: document.sourcePath,
        component: 'routing', state: 'needs_attention', owner: 'sol', reason: 'document_routing_uncertain',
        question: 'Confirm this source-supported document workflow from the retained extraction.',
        choices: [{id: routing.kind, label: routing.kind}], selected: routing.kind,
        evidence: {text: document.text.slice(0, 1800), structures: document.preparedBills?.map(b => ({kind: b.kind,
          relationship: b.relationship, reference: b.facts.reference?.value, pages: b.pages}))}}] : [];
      if (routing.kind === 'supporting') {
        items.push({source: document.sourcePath, state: routeAttention ? 'needs_review' : 'retained_supporting', workflow: routing.kind,
          blockers: routeBlockers, needs_attention: routeAttention, ...(routeAttention ? {reason: 'document_routing_requires_attention'} : {}),
          routing, confidence: scores.minimum, remaining: [], ...(document.visualSource ? {extraction: document.visualSource} : {})});
        continue;
      }
      if (routing.kind === 'unrelated') throw new Attention('source_belongs_to_other_company');
      const routed = {...request, tool: routing.kind, documents: [document],
        prior_attention: Boolean(request.prior_attention) || routeAttention,
        supportingDocuments: request.supportingDocuments ?? request.documents.filter(d => d.id !== document.id)};
      const result = routing.kind === 'invoice' ? await invoices(routed, bridge, decisions, interpret, context) :
        routing.kind === 'pos' ? await pos(routed, bridge, decisions, interpret, context) :
        routing.kind === 'bank' ? await bank(routed, bridge, decisions) : null;
      if (!result) throw new Attention('document_workflow_unresolved');
      items.push(...result.items.map(item => ({...item, workflow: routing.kind, routing, blockers: [...(item.blockers ?? []), ...routeBlockers],
        confidence: Math.min(item.confidence ?? 1, scores.minimum ?? 0),
        ...(routeAttention ? {routing_attention: {reason: 'document_routing_requires_attention', ...scores}, needs_attention: true} : {}),
        ...(!item.extraction && document.visualSource ? {extraction: document.visualSource} : {})})));
      plans.push(...(result.plan?.operations ?? []));
    } catch (error) {
      items.push({source: original.sourcePath, state: 'needs_review', workflow: routing?.kind,
        reason: error.reason ?? error.message, confidence: error.detail,
        ...(document.visualSource ? {extraction: document.visualSource, structures: document.preparedBills} : {}),
        next: 'Inspect only the identified routing or workflow exception; unaffected originals continue.'});
    }
  }
  return {state: items.some(i => ['needs_review', 'blocked'].includes(i.state)) ? 'partial' : 'completed',
    items, decisions: decisions.history, plan: {operations: plans}, external_authority: false};
}

export async function run(request, bridge, {evaluate, interpret} = {}) {
  const preparable = ['document', 'invoice', 'pos'].includes(request.tool);
  const workers = request.workers ?? (request.prepare_only && preparable ? 4 : 1);
  if (!Number.isInteger(workers) || workers < 1 || workers > 8)
    throw new Error('Preparation workers must be 1..8');
  if (workers > 1 && (!request.prepare_only || !['document', 'invoice', 'pos'].includes(request.tool)))
    throw new Error('Concurrent workers require document/invoice/POS prepare-only');
  let evaluatorPromise, interpreter;
  evaluate ??= async (packet, options) => {
    evaluatorPromise ??= (async () => {
      const {jevEvaluator} = await import('./vendor/jev.mjs');
      const parent = join(request.folder, 'provider'); mkdirSync(parent, {recursive: true, mode: 0o700});
      const out = mkdtempSync(join(parent, 'invocation-'));
      return jevEvaluator({out, maxCalls: 256, maxTotalCalls: 256, maxTotalReserved: 2,
        retryPolicy: {maxRetries: 1}});
    })();
    return (await evaluatorPromise).ask(packet, options);
  };
  interpret ??= input => {
    interpreter ??= createInvoiceStructureInterpreter({out: join(request.folder, 'extraction')});
    return interpreter(input);
  };
  // The JSONL native bridge has no response IDs. Serialize exchanges and merge
  // source checkpoints under that same lock so one source cannot erase another.
  const native = bridge, limited = semaphore(1), operations = new Map();
  bridge = payload => limited(async () => {
    if (payload.action === 'checkpoint') {
      for (const operation of payload.plan.operations) operations.set(operation.key, operation);
      payload = {...payload, plan: {operations: [...operations.values()]}};
    }
    return native(payload);
  });
  if (workers > 1 && request.documents.length > 1) {
    const context = await nativeContext(bridge), pending = new Map(), provider = evaluate;
    evaluate = (packet, options) => {
      const key = hash({packet, node: options.node});
      if (!pending.has(key)) {
        const promise = Promise.resolve().then(() => provider(packet, options));
        pending.set(key, promise);
        promise.finally(() => pending.delete(key)).catch(() => {});
      }
      return pending.get(key);
    };
    const results = await transactionPool(request.documents, workers, async document => {
      const child = {...request, documents: [document],
        supportingDocuments: request.supportingDocuments ?? request.documents.filter(d => d.id !== document.id)};
      // Each source owns its history and mutable native-context view. Extractor
      // and provider clients/budgets are shared, not classifications or scores.
      const decisions = createDecisions(child, evaluate), local = structuredClone(context);
      return request.tool === 'document' ? documents(child, bridge, decisions, interpret, local) :
        request.tool === 'invoice' ? invoices(child, bridge, decisions, interpret, local) :
        pos(child, bridge, decisions, interpret, local);
    });
    const items = results.flatMap(result => result.items);
    for (const result of results) for (const operation of result.plan?.operations ?? [])
      operations.set(operation.key, operation);
    const order = new Map(request.documents.map((document, index) => [document.sourcePath, index]));
    const plan = {operations: [...operations.values()].sort((a, b) =>
      (order.get(a.sources?.[0]?.reference) ?? 0) - (order.get(b.sources?.[0]?.reference) ?? 0))};
    // Stable input order in the final result/checkpoint, regardless of latency.
    if (plan.operations.length) {
      operations.clear();
      await bridge({action: 'checkpoint', plan});
    }
    return {state: items.some(i => ['needs_review', 'blocked'].includes(i.state)) ? 'partial' : 'completed',
      items, decisions: results.flatMap(result => result.decisions ?? []), plan,
      preparation_workers: Math.min(workers, request.documents.length), external_authority: false};
  }
  const decisions = createDecisions(request, evaluate);
  if (request.tool === 'document') return documents(request, bridge, decisions, interpret);
  if (request.tool === 'invoice') return invoices(request, bridge, decisions, interpret);
  if (request.tool === 'pos') return pos(request, bridge, decisions, interpret);
  if (request.tool === 'bank') return bank(request, bridge, decisions);
  if (request.tool === 'reconcile') return reconcile(request, bridge, decisions);
  throw new Error('Unknown direct specialist');
}

async function main() {
  const input = createInterface({input: process.stdin})[Symbol.asyncIterator]();
  const request = JSON.parse((await input.next()).value);
  const bridge = async payload => {
    process.stdout.write(JSON.stringify({kind: 'rpc', ...payload}) + '\n');
    const reply = JSON.parse((await input.next()).value);
    if (!reply.ok) throw new Attention('native_' + reply.error, reply.detail);
    return reply.value;
  };
  const result = await run(request, bridge);
  process.stdout.write(JSON.stringify({kind: 'result', result}) + '\n');
  process.stdin.destroy();
}
if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) await main();
