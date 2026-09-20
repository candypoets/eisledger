import {hash, id, json} from './registry.mjs';

// This is an identity registry, not an accounting calculation or fuzzy matcher.
// Call once for the complete extraction, before dispatching any row effects.
export function resolveBankIdentities(registry, {accountId, documentId, sourceHash, textHash, rows}) {
  if (!accountId || !documentId || !sourceHash || !textHash || !Array.isArray(rows)) throw Error('Complete bank identity provenance required');
  return registry.exclusive(() => registry.atomic(() => {
    registry.db.exec(`CREATE TABLE IF NOT EXISTS bank_movements (
      id TEXT PRIMARY KEY, account TEXT NOT NULL, bank_id TEXT, fingerprint TEXT NOT NULL, facts TEXT NOT NULL);
      CREATE UNIQUE INDEX IF NOT EXISTS bank_movement_native_id ON bank_movements(account,bank_id) WHERE bank_id IS NOT NULL;
      CREATE TABLE IF NOT EXISTS bank_occurrences (
      document TEXT NOT NULL, source_hash TEXT NOT NULL, text_hash TEXT NOT NULL, row_index INTEGER NOT NULL,
      movement_id TEXT, fingerprint TEXT NOT NULL, outcome TEXT NOT NULL,
      PRIMARY KEY(document,source_hash,text_hash,row_index));`);
    for(const table of ['bank_movements','bank_occurrences']) for(const operation of ['UPDATE','DELETE'])
      registry.db.exec(`CREATE TRIGGER IF NOT EXISTS ${table}_no_${operation.toLowerCase()} BEFORE ${operation} ON ${table} BEGIN SELECT RAISE(ABORT,'Immutable bank identity history'); END;`);
    const priorDocument = registry.all('SELECT * FROM bank_occurrences WHERE document=?', documentId);
    const prepared = rows.map(row => {
      const facts = {date:row.date, reference:row.reference, amount:row.amount, currency:row.currency};
      const invalid = Object.values(facts).some(x=>typeof x!=='string'||!x);
      if(Object.values(facts).some(x=>typeof x!=='string')) throw Error('Bank source values must be strings');
      const bankId = row.bankTransactionId ?? null;
      if (bankId !== null && (typeof bankId!=='string'||!bankId)) throw Error('Invalid bank transaction ID');
      return {facts, bankId, invalid, fingerprint:hash({accountId,facts,bankId})};
    });
    return prepared.map((row,index) => {
      const old = registry.get('SELECT * FROM bank_occurrences WHERE document=? AND source_hash=? AND text_hash=? AND row_index=?',documentId,sourceHash,textHash,index);
      if (old) {
        if(old.fingerprint!==row.fingerprint) throw Error('Extraction mapping changed; new mapping version required');
        return JSON.parse(old.outcome);
      }
      let reason, movement;
      const duplicates = prepared.filter(x => row.bankId ? x.bankId===row.bankId : x.fingerprint===row.fingerprint);
      if(row.invalid) reason='bank_source_input';
      else if(duplicates.length>1) reason='indistinguishable_bank_movements';
      else if(row.bankId) {
        movement=registry.get('SELECT * FROM bank_movements WHERE account=? AND bank_id=?',String(accountId),row.bankId);
        if(movement && movement.fingerprint!==row.fingerprint) reason='bank_movement_correction_requires_review';
      } else {
        const candidates=registry.all('SELECT * FROM bank_movements WHERE account=? AND fingerprint=?',String(accountId),row.fingerprint);
        const local=candidates.filter(c=>priorDocument.some(p=>p.movement_id===c.id));
        if(local.length===1) movement=local[0];
        else if(candidates.length) reason='possible_duplicate_bank_transaction';
      }
      // An unmatched correction must not become a second ledger posting.
      if(!reason&&!movement&&priorDocument.length) reason='changed_statement_requires_identity_review';
      if(!reason&&!movement) {
        movement={id:id()};
        registry.run('INSERT INTO bank_movements VALUES (?,?,?,?,?)',movement.id,String(accountId),row.bankId,row.fingerprint,json(row.facts));
      }
      const outcome=reason?{status:'needs_review',reason}:{status:'resolved',transactionId:movement.id,operationKey:'jev:bank:'+movement.id};
      registry.run('INSERT INTO bank_occurrences VALUES (?,?,?,?,?,?,?)',documentId,sourceHash,textHash,index,movement?.id??null,row.fingerprint,json(outcome));
      return outcome;
    });
  }));
}
