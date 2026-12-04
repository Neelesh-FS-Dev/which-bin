# Which Bin

Tell it an item, or scan a barcode, and it says which bin to use where you live. It answers only from rules a reviewer has approved. If there is no approved rule, it says "we don't know" and does not guess.

- `backend/`: FastAPI, PostgreSQL, Redis. Rules pipeline, search, product lookup, report flow.
- `mobile/`: Expo (React Native, TypeScript, expo-router). Works offline for the chosen council.
- `data/`, `schemas/`: item definitions and council rule files, checked by a JSON Schema plus semantic rules.
- `design/tokens.json`: colours, type, spacing. Source for `mobile/src/theme/tokens.ts`.
- `openapi/contract.yaml`: the API contract. `openapi/openapi.json` is generated from the code and checked in CI.
- `docs/`: architecture, data model, matching, licensing, and ADRs in `docs/adr/`.

## Where to start (handoff)

Status as of 2026-12-04. Repo: https://github.com/Neelesh-FS-Dev/which-bin (public, `main`).

**Done and verified locally**
- Backend: 126 tests pass, coverage 94%, ruff format and lint, mypy strict, OpenAPI up to date.
- Mobile: 80 Jest tests, typecheck, lint, expo-doctor 20/20.
- Docker image and the compose stack. iOS simulator build and three Maestro flows pass.
- Walkthrough video (not in this repo): `/Users/neeleshyadav/which-bin-video/outputs/final.mp4`, with script, captions, post and QA notes next to it.

**Open right now**
1. **CI backend job fails** on the `pytest --cov` step. The `ruff format` failure was fixed in `5748154`. The pytest failure has not been read yet. Start with `gh run view 47359485703 --log-failed`. The mobile job passes.
2. **Nothing is posted to LinkedIn yet.** The post text is in the video folder, and it links to this repo.
3. **Guildford reuse licence** is not confirmed in writing, so that region must not be published.

**Next steps, in order**
1. Read the CI log above, fix the pytest step, and push. Then check that both jobs go green.
2. Post the video and text on LinkedIn.
3. Work through the open items below.

## Architecture

```mermaid
flowchart LR
  subgraph Phone[Expo app]
    UI[Screens + tokens] --> SQ[(expo-sqlite: catalogue, recent, council)]
    UI --> CAM[Barcode camera]
  end
  subgraph API[FastAPI /v1]
    R[Routers] --> M[Matching: normalise, aliases, fuzzy as candidates only]
    R --> RL[Fixed-window rate limits]
    R --> PoW[Proof-of-work challenge for reports]
    R --> CAT[In-memory catalogue per region]
  end
  subgraph Data
    PG[(PostgreSQL: regions, items, rules, rule_versions, audit, products, report_flags)]
    RD[(Redis: search cache, rate limits, challenges)]
  end
  OFF[Open Food Facts API]
  CLI[Ingestion CLI: validate, import, approve]
  UI -- HTTPS JSON --> R
  R --> PG
  R --> RD
  R -- product cache miss --> OFF
  CLI --> PG
```

Rules are immutable versions. An import creates a `pending_review` version. A different person must approve it, and every step writes to `rule_audit`. Only approved versions are served. See `docs/ARCHITECTURE.md` and `docs/adr/0001-rules-storage.md`.

## Setup

### Backend

Requires Python 3.12+, PostgreSQL 16 and Redis 7.

```bash
cd backend
python3.12 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env            # then edit DATABASE_URL, REDIS_URL, DEVICE_HASH_SECRET
alembic upgrade head            # or: docker compose run --rm migrate
python -m app.cli items load
python -m app.cli rules import ../data/regions/guildford.json --by <importer-id>
python -m app.cli rules approve guildford --basis explicit --by <reviewer-id>
python -m app.cli regions publish guildford --accept-unverified-licence   # development only, see Data licensing
uvicorn app.main:create_app --factory --reload
```

`rules approve` approves the pending rows for a region, optionally filtered by `--item` and `--basis`. It refuses any row the same identifier imported, so `--by` must differ from the `--by` used for `rules import`.

### Docker

Build the API image from the repository root, since the Dockerfile copies `data/`, `schemas/` and `openapi/`:

```bash
docker build -f backend/Dockerfile -t whichbin-api .
```

The image runs as a non-root user with a health check. It uses production settings, so it refuses to start without a real `DEVICE_HASH_SECRET` and `OFF_CONTACT`.

`docker-compose.yml` runs Postgres, Redis, a one-shot migration and the API. Its host ports are 5432, 6379 and 8000. If those are in use, override them with a second compose file, for example `ports: !override ["15432:5432"]`. The `!override` tag worked with the standalone `docker-compose` 5.8.1 binary used here. Older Compose versions may not support it.

The full stack was tested this way on Colima: migrations ran, items and rules were loaded, and search and catalogue responses were correct. See "Test results".

### Mobile

Requires Node 22.13 or later, which Expo SDK 58 needs. Use `npx expo install` for every package so the versions match SDK 58.

```bash
cd mobile
npm install
cp .env.example .env.local      # EXPO_PUBLIC_API_URL must point at the API
npx expo start --dev-client     # debug build, see "Run on the iOS simulator"
```

Native modules (camera, SQLite, Sentry) need a development build. Expo Go does not include them. Build one with `npx eas-cli@latest build --profile development`. Build profiles are in `mobile/eas.json`.

#### Run on the iOS simulator

```bash
cd mobile
npx expo run:ios --device "iPhone 18 Pro" --no-bundler   # native build, installs on the simulator
npx expo start --dev-client --port 8081                  # start Metro and keep it running
```

The app reads `EXPO_PUBLIC_API_URL` at build time. The simulator shares the host network, so `http://127.0.0.1:<port>` reaches a local API. The first launch can show a blank screen while the bundle loads. Wait a few seconds, then reopen the app.

## Environment variables

Backend (`backend/app/config.py`). Set in `backend/.env`:

| Variable | Default | Notes |
|---|---|---|
| `APP_ENV` | `development` | `production` refuses the dev secret, an empty `OFF_CONTACT`, and `*` in CORS. The Docker image sets `production`. |
| `DATABASE_URL` | local dev Postgres | SQLAlchemy URL, psycopg 3 driver. |
| `REDIS_URL` | `redis://127.0.0.1:6379/0` | Caches, limits, challenges. |
| `DEVICE_HASH_SECRET` | dev value | HMAC key for device hashes in reports. Must be set in production. |
| `CORS_ORIGINS` | empty | Explicit origins only. |
| `TRUST_PROXY_HEADERS` | `false` | Only `true` behind a proxy that sets `X-Forwarded-For`. |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW` | `10`, `10` | Raise together with worker count. |
| `CHALLENGE_BITS` | `16` | Proof-of-work difficulty, 12 to 24. |
| `OFF_CONTACT` | empty | Ops contact in the Open Food Facts User-Agent. Required in production. |
| `RL_*` | see `config.py` | Rate limits. Raise them for load tests only. |
| `SENTRY_DSN`, `OTEL_EXPORTER_OTLP_ENDPOINT` | empty | Optional. Off when empty. |

Mobile (`mobile/.env.local`). Values starting `EXPO_PUBLIC_` are bundled into the app, so never put secrets there:

| Variable | Notes |
|---|---|
| `EXPO_PUBLIC_API_URL` | API base URL. Defaults to `http://localhost:8000`. |
| `EXPO_PUBLIC_SENTRY_DSN` | Optional crash reporting. No performance traces, no default PII. |

## Data licensing and attribution

Read `docs/licensing.md` before publishing anything. Summary:

- **Barcode data** comes from Open Food Facts, licensed under ODbL. Each product shows the attribution returned by the API and links to its page on openfoodfacts.org. Settings links to the homepage and the ODbL text. The terms (read 2026-12-04) set no limit on caching lookups, and an Open Food Facts maintainer has called an intermediate cache standard practice. See `docs/licensing.md`.
- **Council rules** come from council websites. The Guildford file is marked `licence: unverified`. The council's website terms grant no reuse licence. The publish step refuses an unverified licence unless someone passes `--accept-unverified-licence`, which is for development only. Do not publish the region to users until the licence is confirmed in writing.
- Every answer shows its source, the date it was checked, and its confidence:
  - `official_council_dataset`: high
  - `council_website`, `national_guidance`: medium
  - `maintainer_check`: low

## Adding a region (under an hour)

1. Copy `data/regions/guildford.json` to `data/regions/<region-id>.json`. Set the id, name, postcode districts, bins and the council's source URLs. Add the council's host to `allowed_source_hosts`.
2. For each rule, add a `source_excerpt` quoted from the council page. Use `basis: explicit` only when the page states the rule. Use `implied` when you infer it, and expect a reviewer to check it.
3. Check the licence and set `licence` to what the council actually allows. Do not leave `unverified` when you can confirm it.
4. Check the postcode districts at postcode level, not district level. A district can straddle a council boundary. See `docs/licensing.md`, section 1, for the Guildford example.
5. Validate, which exits 2 if any row is rejected:
   ```bash
   python -m app.cli rules validate ../data/regions/<region-id>.json
   ```
6. Import, approve with a named reviewer, then publish:
   ```bash
   python -m app.cli rules import ../data/regions/<region-id>.json --by <importer>
   python -m app.cli rules pending <region-id>
   python -m app.cli rules approve <region-id> --basis explicit --by <reviewer>
   python -m app.cli rules approve <region-id> --item <item-id> --basis implied --by <reviewer>   # one implied rule at a time
   python -m app.cli regions publish <region-id>
   ```
7. Add any new aliases to `data/items.json`, then re-run `python -m app.cli items load`.
8. Add a region test if the council's rules have edge cases. Run `pytest`.

## Caching and TTLs

| What | Where | TTL |
|---|---|---|
| Search results | Redis, key `search:{region}:{rules_revision}:{q}:{limit}` | 15 min. The revision changes on every approval, so entries expire with the rules. |
| Product (found) | Postgres `products` | 7 days |
| Product (not found) | Postgres `products` | 1 hour (negative cache) |
| Region catalogue (phone) | SQLite `catalogue`, revalidated by `ETag` | Revalidated on each sync. Server sends `max-age=3600`. |
| Rule versions | HTTP | Immutable: `Cache-Control: immutable` |
| Report challenge | Redis | 10 min, single use (GETDEL) |

Cache and rate-limit errors fail open, so answers still come from Postgres. Challenge storage fails closed, so reports are refused when Redis is down.

## Tests

```bash
# Backend. Needs Postgres (TEST_DATABASE_URL) and Redis (TEST_REDIS_URL); see backend/tests/conftest.py.
cd backend
ruff check . && mypy
python -m app.openapi_export --check     # fails if openapi/openapi.json is stale
pytest --cov                            # fail_under = 85
python loadtest/search_p95.py --base http://127.0.0.1:8000 --concurrency 32

# Mobile (unit and component tests, types, lint, tokens)
cd mobile
npm run typecheck && npm run lint && npm run tokens:check && npm test

# Mobile bundle check, without a device
npx expo export --platform android --output-dir /tmp/export

# End-to-end on the iOS simulator. Needs the debug build running and Metro on port 8081.
maestro test e2e/maestro/first-run-search.yaml
maestro test e2e/maestro/unknown-and-report.yaml
maestro test e2e/maestro/offline-search.yaml   # stop the API first; the search must answer from the device cache
```

The Maestro flows use regex matchers. The bin badge and result rows are accessibility groups, so their visible text is part of one label. `clearState` is off, because clearing app data also clears the dev-client's saved server address.

### Test results

Recorded 2026-12-04 on the development machine.

| Check | Result |
|---|---|
| Backend tests | 126 passed, coverage 94%, ruff and mypy strict clean, OpenAPI spec up to date |
| Mobile tests | 80 Jest tests passed (including 26 normaliser checks generated from the Python backend) |
| Mobile typecheck, lint, tokens | Clean |
| `expo-doctor` | 20 of 20 |
| Android bundle | Hermes bundle builds |
| Docker image | Built from the repository root, `backend/Dockerfile`. Health, readiness and search return 200 under production settings. |
| Compose stack | Postgres, Redis, migration and API run. Items, rules, approval and publish work through the CLI in the API container. Search and catalogue return correct results. |
| iOS debug build | Builds and installs on iPhone 18 Pro (iOS 27.2 simulator) |
| Maestro, iOS simulator | Three flows pass: first run and search, unknown item and report form, and offline search with the API stopped |
| Load test, production image in the compose stack | Cached search, 3,000 requests. Concurrency 32: p50 49 ms, p95 116 ms. Concurrency 64: p50 128 ms, p95 188 ms. No errors, no throttling. |

The load test ran on a 4-CPU Colima VM with the load generator on the same machine. Earlier laptop runs with a single uvicorn worker gave p95 of 66 to 98 ms at concurrency 32 and 165 to 186 ms at concurrency 64. Both sets are below the 200 ms target, but the margin at concurrency 64 is thin. Repeat the test on staging hardware before launch.

## Decision records

- [ADR 0001: rules storage](docs/adr/0001-rules-storage.md)
- [ADR 0002: matching approach](docs/adr/0002-matching-approach.md)
- [ADR 0003: region coverage](docs/adr/0003-region-coverage.md)
- [ADR 0004: no account](docs/adr/0004-no-account.md)

## Open items

These need a person, not code:

1. **Guildford licence (blocks publication).** The council's website terms grant no reuse licence, and the bin guidance page carries only a copyright line. Ask the council in writing for permission to reuse the rules with attribution, or re-author them as facts with attribution. Until then the region is not published.
2. **Reviewer sign-off.** The development database was seeded with the placeholder reviewer `dev-seed-reviewer`, and the implied rules are still pending. A named reviewer must approve each rule. Nothing has been approved outside the two-person process.
3. **Postcode coverage.** The seeded list (GU1 to GU5) is incomplete. GU23 (Ripley) lies in the Guildford council area, per two sources, but it is not added, because a district can straddle the boundary. GU12 (Ash) is not confirmed. Check each district at postcode level before adding it. See `docs/licensing.md`.
4. **Open Food Facts API conditions.** The terms of use and an Open Food Facts maintainer's guidance both allow the per-lookup cache. The API documentation page itself was not read. Read it, and set `OFF_CONTACT` to a real address.
5. **Staging load test.** No staging environment exists. Repeat the cached search test on staging hardware, with the production image and real rate limits.
6. **Privacy review.** The code matches the privacy text. Reports store a hashed device ID, the query, the note, and the rule version the user saw. They store no IP address. Settings says the same. A person still needs to sign off on the wording.
7. **GitHub Actions.** The workflow runs on every push to `main`. The backend job fails at `pytest --cov` on the latest runs; the cause is not read yet (see Where to start). The mobile job passes.
8. **Android.** The Maestro flows have run only on iOS. Run them on an Android emulator before release.
9. **Production signing and identifiers.** The bundle identifier `com.example.whichbin`, the `example.org` API URLs in `mobile/eas.json`, and the Sentry settings are placeholders.

## Not verified in this build

- The app on a physical device, and an Android run of the Maestro flows.
- GitHub Actions, including the Postgres and Redis service containers.
- The staging load test (see open item 5).
