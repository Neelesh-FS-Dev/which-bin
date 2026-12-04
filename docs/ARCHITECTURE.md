# Which Bin: architecture

Status: all four phases built. Backend tested end to end. Mobile builds and unit-tests; device and E2E runs are open items. See "Build status" at the end.

## Principles

1. **Accuracy first.** Every served answer comes from an approved, versioned rule. No rule means "unknown" with next steps. The system never guesses between items.
2. **No accounts.** The core flow needs no identity. The only stored user choice is the council (or postcode district), stored on device by default.
3. **Offline-capable.** The app caches the rules for the chosen council and recent results.

## Diagram

```mermaid
flowchart LR
  subgraph Device[Expo app (iOS / Android)]
    UI[Screens + design tokens]
    LC[(expo-sqlite cache: rules, recent results)]
    CAM[Camera barcode scanner]
    UI --> LC
    UI --> CAM
  end

  subgraph API[FastAPI /v1]
    R[Routers] --> M[Matching: normalise, synonyms, fuzzy]
    R --> RL[Rate limits]
    R --> PC[Proof-of-work challenge]
    M --> IDX[In-memory index per region]
    R --> SVC[Services: search, product, reports]
  end

  subgraph Data
    PG[(PostgreSQL: regions, items, rules, rule_versions, audit, products, report_flags)]
    RD[(Redis: result cache, barcode cache, rate limits, challenges)]
  end

  OFF[Open Food Facts API]
  ING[Ingestion CLI: validate, import, approve]
  SRC[(Council rules files: JSON + schema)]
  REV[Review queue: report_flags]

  UI -- HTTPS JSON --> R
  SVC --> PG
  SVC --> RD
  SVC -- cache miss --> OFF
  SRC --> ING --> PG
  ING -- pending_review --> PG
  SVC --> REV
  REV -. human approves via ING .-> PG
```

## Components

| Component | Choice | Why |
|---|---|---|
| API | FastAPI, Pydantic v2, Python 3.12+ | Typed contract, generated OpenAPI |
| DB | PostgreSQL 16, SQLAlchemy 2.x, Alembic | Versioned rules and audit need relational integrity |
| Cache and limits | Redis | TTL caching, fixed-window rate limits, single-use challenges |
| Matching | Normalise, synonym map, `rapidfuzz` | See `docs/matching.md`; tested thresholds |
| Barcode source | Open Food Facts API | Free, ODbL; see `docs/licensing.md` |
| Ingestion | CLI with JSON Schema + semantic checks | Rows rejected or quarantined, never auto-published |
| Mobile | Expo (React Native, TypeScript), expo-router | Single codebase for iOS and Android |
| Mobile cache | expo-sqlite | Offline rules and recent results |
| Scanner | expo-camera barcode scanning, expo-haptics | Haptic feedback on success |
| Observability | JSON logs with request IDs, OpenTelemetry (no-op without endpoint), Prometheus metrics, Sentry (optional DSN) | Metrics for hit rate, unknown rate, barcode match rate, provider latency |
| Tests | pytest + coverage, respx (OFF mocks), contract tests against `openapi/contract.yaml`; Jest + RNTL, Maestro for E2E | See the test section in the README |

## Request flow: search

1. The app sends `GET /v1/search?q=...&region_id=guildford`.
2. The server normalises `q`, applies synonyms, and matches against the region index. Exact and synonym matches come first. Fuzzy matches are always returned as candidates.
3. Each matched item is joined to its **current approved** rule version. Items with no approved rule return `unknown` (`item_known_no_rule`).

   For offline use the app calls `GET /v1/regions/{region_id}/catalogue` (ETag, `If-None-Match`). It holds every item with its aliases and every approved rule. The phone runs exact alias matching on it and never fuzzy matching, so an offline typo shows "we don't know" rather than a guess.
4. Results are grouped by bin category. The response includes `as_of` and `cache.hit`.
5. The app stores the response with each rule version, so a later rule change never rewrites what the user saw.

## Rules lifecycle

```
ingest file --validate--> pending_review --approve (named reviewer)--> approved (immutable version N)
                                   |                                       |
                                   +--reject--> rejected                   +--change--> pending_review (version N+1)
```

- Every approval writes a `rule_audit` row.
- Approved versions are never edited. A change creates a new version.
- The API serves only `approved` versions. `GET /v1/rules/{rule_id}/versions/{version}` returns an immutable snapshot.

## Caching and rate limits (TTLs are documented in the README)

- Search: Redis, key `search:{region}:{rules_revision}:{normalised_q}:{limit}`, TTL 15 min. The rules revision is bumped on approval, so cache entries expire with the rules. Search reads the revision and the region from an in-process catalogue, so a cache hit costs one DB read and one Redis read.
- Product: stored in the `products` table with `fetched_at`. TTL 7 days when found, 1 hour when not found (negative cache). A stale row is refreshed on the next lookup.
- Rate limits (fixed window in Redis): search and autocomplete 120/min per IP and 60/min per device; product 60/min per device; challenge 10/min per IP; reports 5/hour per device and 20/hour per IP. Limits are settings (`RL_*`), so staging can raise them for load tests.
- Failure policy: cache and rate-limit errors fail open (the answer still comes from Postgres). Challenge storage fails closed, so reports are refused.

## Build status

| Phase | Scope | State |
|---|---|---|
| 1 | Architecture, data model, OpenAPI contract, rules schema, launch region and licensing notes, matching approach, design tokens | Written in this folder |
| 2 | Rules validator and ingestion, launch-region load, search and matching endpoints | See `backend/` |
| 3 | Product lookup (Open Food Facts), report flow with proof-of-work | See `backend/` |
| 4 | Mobile app: nine screens, offline catalogue, barcode scanner, report flow | Built in `mobile/`. Not yet run on a device or simulator. |

Open items are listed in the README and in `docs/licensing.md`.

## Related documents

- `docs/data-model.md`
- `docs/matching.md`
- `docs/licensing.md`
- `docs/adr/` (rules storage, matching approach, region coverage, no-account)
- `openapi/contract.yaml`
- `schemas/region-rules.schema.json`
- `design/tokens.json`
