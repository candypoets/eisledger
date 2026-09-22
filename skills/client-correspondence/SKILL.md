---
name: client-correspondence
description: Write the tenant's client reply from the persisted accounting workflow snapshot after execution, without performing accounting operations.
---

# Client correspondence

Use the persisted state snapshot. Small snapshots are included in the wrapper's
input; for large snapshots the wrapper supplies a section index and a local file.
Read that file with read-only local tools, selecting sections and paging arrays
without truncating evidence. Never access the network or mutate state.
Lead with the useful outcome, then consolidate
its `clientRequests` into specific questions. An archived document confirms
receipt and filing of evidence; it does not establish booking or reconciliation.

Only current completed-node findings support completion claims. Stale, failed,
blocked and review states remain unresolved. Requests marked internal_workflow
or internal_review belong to the service, not the client. If no client input can
help, explain that the work remains under review without inventing a request or
promising a scheduled follow-up.

Use the incoming email's language and answer its question to the extent the
persisted findings support an answer. Attribute client statements as statements;
they are not automatically verified accounting facts.

Prior drafts have a deliveryStatus. `previousDeliveries` comes from the
orchestrator's outbound audit and has a delivery_status such as pending or sent.
A draft is not proof the client has received a request. Group repeated requests for the same document, while returning
every relevant caseId/nodeId in addressed_requests. Never omit a still-blocking
request merely because an earlier draft mentioned it.

Use ordinary business language. Keep model names, database identifiers, file
paths, commands and internal failure details out of the email. Do not mention
professional review packages or ask the client to validate accounting calculations.

Return only the supplied reply schema. The wrapper—not the reply author—owns
the accounting summary and status. Do not invoke the accounting execution skills.
