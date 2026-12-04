# Which Bin — project write-up

A mobile app that tells you which bin an item goes in, for the council area you live in. It answers only from rules a human reviewer has approved. When no approved rule exists, it says so instead of guessing.

Repository: https://github.com/Neelesh-FS-Dev/which-bin

---

## The problem

UK recycling rules are set by each local authority, so the correct answer to "can I recycle this?" changes between neighbouring towns. The usual sources are a council web page, a PDF calendar, or a general-purpose search engine. All three fail the same way: they give you an answer that sounds confident and may be wrong for your address.

A wrong answer is not harmless. Putting the wrong item in a recycling bin contaminates the load. Guildford Borough Council's own guidance says a contaminated bin is not collected, and the resident waits up to two weeks for the next collection.

That set the design constraint for the whole project: **an app that guesses is worse than no app.** Everything below follows from taking that seriously.

## What it does

- Search for an item by name, or scan a product barcode.
- Get the bin, the preparation steps, the council the rule came from, and the date the rule was checked.
- If the item is unknown, or known but has no approved rule for your council, the app says so and offers next steps: check the council site, contact the council, or report the gap.
- Everything works offline once you have chosen your council.

## Architecture

```
Expo app (React Native, TypeScript)
  screens + design tokens
  expo-sqlite: cached catalogue, recent searches, chosen council
  barcode camera
        │  HTTPS JSON
        ▼
FastAPI /v1
  matching: normalise → alias → fuzzy (candidates only)
  fixed-window rate limits
  proof-of-work challenge for reports
  in-memory catalogue per region
        │
        ├──► PostgreSQL: regions, items, rules, rule_versions, rule_audit, products, report_flags
        ├──► Redis: search cache, rate limits, report challenges
        └──► Open Food Facts API (product lookups, cached)

Ingestion CLI: validate → import → approve → publish
```

### The part that matters: rules are reviewed, versioned and immutable

This is the core of the project and the reason the rest is shaped the way it is.

A council's rules enter the system as a JSON file checked against a JSON Schema plus semantic rules. Importing does not make them live. Import creates a **`pending_review` version**. A different person must approve it, and the code enforces that the approver's identifier differs from the importer's — a two-person rule, recorded in an ADR (`docs/adr/0001-rules-storage.md`).

Approved versions are never edited. A change is a new version. Every state change — imported, approved, rejected, retired — writes a row to `rule_audit`. A database check constraint enforces that an approved row has both an approver and an approval timestamp.

The search path only ever joins an item to its **current approved** rule version. If there isn't one, the API returns `unknown` with the reason `item_known_no_rule`: the item is in the catalogue, but nothing has been approved to say where it goes. The app surfaces that honestly rather than falling back to a plausible default.

A region with no approved rules cannot be published at all.

### Matching: never guess between items

The matching pipeline (`docs/matching.md`) is deliberately conservative:

1. **Normalise** — NFKD, casefold, strip accents, non-alphanumerics to spaces, collapse whitespace.
2. **Drop filler words** — `the, a, my, please, bin, which, where, do, i, put` and similar. Note the subtlety: `bin` is stripped from queries but retained inside the alias `black bin`.
3. **Singularise** — with guards, so `glass` doesn't become `glas`. Irregular plurals are handled as explicit aliases.
4. **Longest-phrase alias match** — `paint tin` must beat `tin`, and `yogurt pot` must beat `pot`. These resolve to opposite bins, so phrase order is a correctness requirement, not an optimisation.
5. **Decide** —
   - one item for the alias → `match`
   - several items share the alias (`foil`, `bottle`, `glass`, `bag`) → `candidates`, the user picks
   - no alias hit → fuzzy match (`rapidfuzz.WRatio`, score ≥ 78), top 5 returned **as candidates only**
   - nothing above threshold → `unknown`

The rule that does the real work: **a fuzzy result is never returned as a match.** A typo always costs the user one tap to confirm. The system will ask rather than assume.

### Offline

Choosing a council downloads that region's catalogue and caches it in `expo-sqlite`. When the network is gone, the app matches against the cached catalogue using **exact alias matching only** — no fuzzy scoring offline, because a typo must not become a confident answer when there is no way to double-check. The UI shows an offline banner so the user knows which path produced the answer.

### Failure modes, chosen deliberately

- Cache and rate-limit errors **fail open** — answers still come from PostgreSQL if Redis is down.
- Report challenge storage **fails closed** — reports are refused rather than accepted unverified.

### Privacy

No accounts. Device identifiers are HMAC-hashed with a server secret (`DEVICE_HASH_SECRET`) before storage. Location is used once to find your council and is not stored or transmitted. Report submissions keep the note and the rule version, not the reporter.

### Third-party data

Barcode lookups use Open Food Facts. Their licensing was read in full and documented in `docs/licensing.md`: ODbL for the database, attribution on every screen showing product data, and no bulk republication — the app caches only the lookups users actually make (7 days found, 1 hour not-found), so no share-alike obligation arises.

## Engineering practices

- **Contract-first API.** `openapi/contract.yaml` is the contract; `openapi/openapi.json` is generated from the code and CI fails if it drifts.
- **Design tokens as source of truth.** `design/tokens.json` generates `mobile/src/theme/tokens.ts`, and CI fails if the generated file is stale.
- **Typed throughout.** mypy strict on the backend, TypeScript on the mobile app.
- **Errors as RFC 7807 problem documents**, with a request ID on every response.
- **Migrations verified from empty** in CI, not just applied locally.
- **Docker image runs as non-root**, with a health check, and refuses to start in production without a real secret and contact address.

### Verification

| | |
|---|---|
| Backend | 126 tests, 94% coverage (gate at 85%), ruff, mypy strict |
| Mobile | 80 Jest tests, typecheck, lint, expo-doctor 20/20 |
| End-to-end | 3 Maestro flows on the iOS simulator, including an offline search |
| Load | p95 search latency script against a running API |
| Stack | Docker Compose: Postgres, Redis, one-shot migration, API — verified end to end |

## A second project inside the project: the promo pipeline

The 40-second product video is generated by code, not assembled by hand (`promo/`). The pipeline is interesting on its own:

- **One source of truth.** `script.json` holds the narration and beat lengths. A build step measures the real duration of each generated voice line, writes `timeline.json`, and every other stage — audio mix, captions, motion design — reads that one file. Audio, captions and picture cannot drift apart.
- **Claims are checked against the repository.** `facts_check.py` maps every on-screen and spoken claim to an entry in `facts.json`, and each entry cites a repository `path:line`. The build fails if a claim has no source or a cited line no longer exists. The video cannot make a claim the codebase doesn't support.
- **The app demo is really the app.** Playwright drives the actual build — typing, tapping, scrolling — and logs every pointer event, so the on-screen cursor in the final render follows the real interaction. Flow timings are measured from the recording, not hand-typed.
- **Captions obey readability limits.** 42 characters per line, two lines, under 17 characters per second — enforced, with the build failing otherwise.
- **Audio is mixed to broadcast-style levels** with ffmpeg: narration normalised to −16 LUFS, music at −22 LUFS ducked 10 dB under speech, limiter holding true peak at −1.4 dBFS.
- **Rendering** is Remotion (React), output 1080×1350 and 1920×1080, with all key content inside a shared 1080×1080 safe square so one design serves both aspect ratios.

Debugging that pipeline produced some genuinely instructive bugs. The offline demo step kept showing an online answer: Chrome's HTTP cache was serving the repeat request from the earlier response (the API sends `max-age=60`), so the app never saw a network failure. The fix was to route API calls through Playwright and fail them explicitly, which is what the Maestro spec achieves by stopping the API. A separate 1.2-second desync between the video and the cursor overlay came from starting the clock before the browser launched rather than when the page — and therefore the recording — began.

## Honest status

This is a working local project, not a deployed product.

- **Not deployed.** There is no public URL. The video's demo was recorded against a local build of the app, and the end card's app link is a placeholder.
- **The backend CI job is currently failing** on the pytest step. The lint and format failures before it were fixed; this one has not been diagnosed yet. The mobile job passes.
- **Guildford's reuse licence is unresolved.** The council's website terms state ownership and disclaimers but grant no reuse licence and do not mention the Open Government Licence. Until written permission exists, that region is marked development-only, the CLI refuses to publish it without an explicit override flag, and the promo videos are held back from publication. This is recorded as a blocker rather than worked around.
- **Coverage is one borough**, with a seed list of postcode districts that is known to be incomplete — a postcode district can straddle a council boundary, and the schema has no finer unit, so districts are added only after a check rather than in bulk.
- **The video's audio has never been listened to.** It was verified by measurement — levels, durations, timing — but not by ear.

Those are written down in the repository as blockers, with what would resolve each one. The same instinct that makes the app say "we don't know" applies to the project's own status.

## Stack

**Mobile** — Expo SDK 58, React Native 0.88, TypeScript, expo-router, expo-sqlite, Jest, Maestro
**Backend** — Python 3.12, FastAPI, SQLAlchemy, Alembic, PostgreSQL 16, Redis 7, rapidfuzz, pytest, mypy, ruff
**Tooling** — Docker, GitHub Actions, OpenAPI, JSON Schema
**Video** — Remotion, Playwright, ffmpeg, edge-tts
