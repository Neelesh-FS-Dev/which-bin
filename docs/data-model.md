# Data model

PostgreSQL. SQLAlchemy 2.x models; Alembic migrations. All queries are parameterised.

## Tables

### regions
| column | type | notes |
|---|---|---|
| id | text PK | slug, e.g. `guildford` |
| name | text | |
| country | char(2) | `GB` |
| postcode_districts | text[] | outward codes, e.g. `GU1` |
| coverage_note | text null | |
| bins | jsonb | bin definitions (category, label, icon, colour_name) |
| bin_notes | jsonb | per-category notes with source excerpts |
| source_name, source_url | text | |
| source_type | enum | official_council_dataset, council_website, national_guidance, maintainer_check |
| licence | text | `unverified` blocks publication |
| retrieved_on | date | |
| published | bool | regions with no approved rules are not published |

### items
| column | type | notes |
|---|---|---|
| id | text PK | slug |
| name | text | display name |
| material | text | |

### item_aliases
| column | type | notes |
|---|---|---|
| alias_norm | text | normalised alias (see matching.md) |
| item_id | text FK items | |
| PK | (alias_norm, item_id) | an alias may map to several items; that is ambiguity, returned as candidates |

### rules
| column | type | notes |
|---|---|---|
| id | text PK | `{region_id}:{item_id}` |
| region_id | text FK regions | |
| item_id | text FK items | |
| current_version | int null | points at the approved version served |
| UNIQUE | (region_id, item_id) | one rule per item per region |

### rule_versions (immutable once approved)
| column | type | notes |
|---|---|---|
| rule_id | text FK rules | |
| version | int | 1, 2, ... |
| status | enum | pending_review, approved, rejected, retired |
| bin_category | enum | recycling, general_waste, food_waste, garden_waste, special_drop_off, not_accepted |
| preparation_steps | jsonb | array of strings |
| basis | enum | explicit, implied |
| notes | text null | |
| source_excerpt | text | supporting text from the source |
| verified_on | date | the date the row was checked against the source |
| source_snapshot | jsonb | source block plus `bin_label` and `bin_icon` at import time, so later region edits do not change this version |
| content_hash | char(64) | SHA-256 of the row content; re-importing unchanged rows creates no new version |
| confidence | enum | high, medium, low; derived from source_type on import |
| imported_by, imported_at | text, timestamptz | |
| approved_by, approved_at | text, timestamptz null | required when status = approved |
| UNIQUE | (rule_id, version) | |

Check constraint: `status <> 'approved' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL)`.

### rule_audit (append-only)
| column | type | notes |
|---|---|---|
| id | bigint PK | |
| rule_version_id | FK | |
| action | enum | imported, approved, rejected, retired |
| actor | text | the reviewer or importer identifier (not a personal account) |
| at | timestamptz | |
| detail | jsonb | diff against previous version |

### products
| column | type | notes |
|---|---|---|
| barcode | text PK | normalised to digits, 8-14 chars |
| status | enum | found, not_found |
| name, brand, image_url | text null | |
| categories | text null | |
| source | text | `open_food_facts` |
| fetched_at | timestamptz | used for TTL |

Product-to-item mapping is not stored as a fact. It is computed at lookup time by matching the product name and categories, and it returns candidates when ambiguous.

### report_flags
| column | type | notes |
|---|---|---|
| id | uuid PK | |
| kind | enum | incorrect_result, unknown_item, other |
| status | enum | open, triaged, accepted, rejected, duplicate |
| region_id | text FK | |
| query | text null | max 100 chars |
| item_id | text null | |
| rule_id | text null | the rule the user saw |
| rule_version | int null | the version the user saw |
| note | text null | max 500 chars |
| device_hash | char(64) | HMAC-SHA256 of the device UUID with a server secret. Not reversible without the secret. Stored for triage and de-duplication. Rate limits use the raw UUID in Redis for one hour only. |
| created_at | timestamptz | |
| reviewed_by, reviewed_at | text, timestamptz null | |

Reports never write to `rules` or `rule_versions`. Acceptance creates a new `pending_review` version through the ingestion CLI.

## Invariants

- Only `approved` versions are served. `rules.current_version` always points at an approved row.
- A served result always includes `rule_version`, `source`, `verified_on`, and `confidence`.
- No table stores the full postcode, names, emails, IP addresses, or device UUIDs.
