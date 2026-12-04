# ADR 0003: Coverage is per council, launched with one council, and shown honestly

Status: accepted (Phase 1)

## Context
Bin rules differ by council. A nationwide answer is not possible from one source, and a generic answer would be a guess.

## Decision
- A region is a council. Rules belong to a region. Lookup is by postcode district (outward code).
- Launch with one region: Guildford Borough Council (see `docs/licensing.md` for its source and the licence blocker).
- A postcode outside coverage returns `404 no_coverage`, and the app says so, with the option to request coverage through the report flow.
- The settings screen shows the list of supported regions and what each covers.

## Alternatives considered
- **National fallback rules.** Rejected. A national guess would contradict local rules, which is the failure we are trying to prevent.
- **Geocoding a point to a council boundary.** Deferred. It needs boundary data we don't have, and postcode districts are enough for launch.

## Consequences
- Adding a council means adding a file, validating it, and approving it. See the README section on adding a region.
- The launch is narrow on purpose.
