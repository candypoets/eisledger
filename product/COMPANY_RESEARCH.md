# STATEC company research

The shared read-only service indexes the supplied quarterly STATEC XML exports.
It uses the orchestrator application image but runs an independent FastAPI app,
with only the public reference directory mounted read-only. It has no tenant
workspace, Docker socket, Odoo secret or PostgreSQL credentials. It exposes no
host port and joins `EISLEDGER_ODOO_API_NETWORK`, the network used by tenant jobs.
Production and HTTP-test agents share this public dataset, never tenant state.

The initial 2026-09-14 archive imported 18 quarterly files (2022 Q1–2026 Q2),
111,491 RCS identities and 575,164 distinct filings. Thirty filings have no published
company name and remain available by RCS with an explicit issue flag.

## Import and update

From the repository root, with the application installed in `.venv`:

```sh
.venv/bin/python -m eisledger.company_research statec-xml-2026-09-14.zip \
  --database /srv/eisledger-reference/statec.sqlite3
sh scripts/deploy.sh
```

Set `EISLEDGER_COMPANY_RESEARCH_ROOT` in Compose if the reference directory differs.
Retain original ZIPs in durable archival storage; responses identify the archive by
filename and SHA-256 and the XML member by its full name. The initial ZIP is also archived under `/srv/eisledger-reference/archives/`; it remains
in the repository working directory and is excluded from Docker build contexts.
The service stores reserialized declaration XML as an additional convenience.

For quarterly updates, run the importer against the same database with the new
ZIP. The importer streams XML directly from the ZIP, preserves exact value strings,
field hierarchies, nil values and comparative values, and performs no accounting
calculations. An archive hash plus member name identifies an imported source.
Canonical declaration hashes deduplicate identical records while retaining source
occurrences, names and changed filings. Missing names are flagged and remain
searchable by RCS. Invalid XML or required identity/filing metadata aborts publication;
the previous database remains usable. The importer does not fetch new releases.

Imports serialize using a filesystem lock, build a separate snapshot and atomically
replace the database only when complete. Allow disk space for the old and new index.
Requests open their own read-only connections so subsequent requests see the update
without restarting. `/v1/company-research/status` reports exact imported coverage;
publication quarters are not accounting periods or a guarantee of completeness.

## Agent commands

The runtime sets `EISLEDGER_COMPANY_RESEARCH_URL=http://company-research:8080`.
Custom deployments must attach the reference service to their agent network and
set that URL in the orchestrator environment. Local runtimes can set it directly.
The agent operating instructions explain candidate resolution, evidence retention,
missing data, corrections, and Odoo's exclusive ownership of calculations.

```sh
eisledger-company search --name "LOG 2 GO"
eisledger-company search --rcs B83197
eisledger-company profile B83197
eisledger-company filings B83197 --limit 20 --offset 0
eisledger-company filing FILING_ID
eisledger-company status
```

Search accepts exactly one of `name` or `rcs`. Names use accent-insensitive,
case-insensitive token-prefix matching (all query tokens must match); exact normalized
names sort first. This is candidate retrieval, not fuzzy identity adjudication.
Every result includes the RCS and all published names. No TVA mapping is inferred.

## HTTP API

OpenAPI is available at `/openapi.json`, interactive documentation at `/docs`.
All business endpoints start with `/v1/company-research`:

- `GET /search?name=...` or `/search?rcs=...`: candidates, `limit`, `offset`, `next_offset`.
- `GET /companies/{rcs}`: published identity, reporting periods and up to ten
  filings for the most recent period, with complete hierarchical fields and sources.
  The profile name comes from the latest deposit with a nonempty name, with its
  filing ID and deposit date exposed; all historical names remain available.
  A truncation flag directs the caller to filing history. Multiple versions remain visible.
- `GET /companies/{rcs}/filings`: paginated filing metadata, newest reporting period first.
- `GET /filings/{id}`: complete fields, declaration attributes and source references.
- `GET /filings/{id}/xml`: reserialized declaration XML, not byte-identical archive content.
- `GET /status`: source manifests and import timestamps.

Invalid queries return 422, unknown records 404, and an absent index 503. No
write/import endpoint is exposed. No automatic Odoo posting or company replacement
occurs. Agents save selected source responses inside their own tenant workspace.
