# ADR 0004: No account for the core flow; data stays on the device by default

Status: accepted (Phase 1)

## Context
The core answer does not need a person. Accounts add data collection, login friction, and a larger privacy surface.

## Decision
- No sign-in. Search, scan, and results need none.
- The app stores only the council or postcode district the user chooses. It stays on the device unless the user opts to store it with the service. Recent searches are stored on the device.
- The device has a random UUID, used only for rate limiting and report de-duplication. The server stores an HMAC of it, not the UUID.
- Reports store the item, region, optional note, and the device hash. They do not store names, emails, or IP addresses.
- Data deletion: the app can clear local data. Server-side, there is nothing to delete beyond report records, which the user can ask us to remove by quoting the report ID. Deletion by report ID is a Phase 3 feature.

## Alternatives considered
- **Optional accounts for sync.** Deferred. Not needed for the launch.
- **Storing the full postcode.** Rejected. A district is enough to pick rules.

## Consequences
- Anti-abuse relies on proof-of-work challenges and rate limits, not on identity.
- Analytics (search hit rate, unknown rate) are aggregate counters, not per-user.
