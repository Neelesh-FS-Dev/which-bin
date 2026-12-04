# ADR 0001: Rules are stored in PostgreSQL as immutable versions, imported from reviewed files

Status: accepted (Phase 1)

## Context
Rules are the product. Each one must be traceable to a source, and a change must never silently alter a result a user has already seen.

## Decision
- Rules are authored in a JSON file per council, checked against `schemas/region-rules.schema.json`.
- The ingestion CLI validates every row. Bad rows are rejected with a report. Good rows are imported as `pending_review`.
- A named reviewer approves each version. Approved versions are immutable. A change is a new version.
- `rule_audit` is append-only.
- Only approved versions are served.

## Alternatives considered
- **Edit rules in a CMS or admin UI.** Rejected for now. It adds an admin surface and auth, and makes it easy to change a rule without a source.
- **Rules in Git and deployed with the app.** Rejected. Rule changes would need app releases, and offline caching would need the same data path.
- **Rules as a single mutable row.** Rejected. It violates the requirement that past results do not change.

## Consequences
- Every change goes through an import and an approval step. That is slower, and it is intended.
- A rule snapshot can be fetched by version, so the app can show what was true when a user looked.
