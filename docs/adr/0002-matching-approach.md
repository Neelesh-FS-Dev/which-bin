# ADR 0002: Deterministic matching with synonyms, ambiguity candidates, and fuzzy fallback

Status: accepted (Phase 1)

## Context
Users type informal names ("tin", "crisp packet", "nappy"). Some words mean more than one item ("foil", "bottle"). A wrong bin is worse than no answer.

## Decision
- Normalise text, apply a curated synonym table, and match the longest phrase first.
- An alias that maps to one item is a `match`. An alias that maps to several items is `candidates`.
- Fuzzy matching (`rapidfuzz` WRatio, threshold 78) only ever returns `candidates`.
- No machine-learned model. No LLM.

## Alternatives considered
- **Embeddings and nearest neighbour.** Rejected. Hard to test for guaranteed behaviour, and it would confidently pick the wrong bin for ambiguous words.
- **Fuzzy-only with auto-accept above a threshold.** Rejected. It guesses. A typo must still be confirmed by a tap.
- **Full-text search in PostgreSQL.** Kept as an option for later. The item set is small enough for an in-memory index.

## Consequences
- Coverage is limited to aliases we curate. The `unknown` response and the report flow exist for the rest.
- Every threshold and edge case has a test. Changing a threshold needs a test change.
