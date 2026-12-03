# Data Model: Trustworthy Scholarship Records (004)

Written 2026-12-04. One Alembic revision, `down_revision = b4e7a91c3d52` (003's head, read from `backend/migrations/versions` on 2026-12-04; the revision's test reads `alembic heads` first). **Everything is additive except one step: the reclassification (below), which rewrites existing rows and says how it rolls back.** Table and column names are proposals for the migration; types follow existing conventions (UUID keys, timezone-aware timestamps, non-native enums stored as short strings). Migrations run as the owner; the role script is re-run after them; no grants are written in the revision (010, runbook §14).

## Changed enum value: `VerificationStatus.LISTED`

| What | Detail |
|---|---|
| Python enum | `models/scholarship.py:43-46` gains `LISTED = "listed"` |
| Column | `scholarships.verification_status`, `Enum(..., native_enum=False)` (`models/scholarship.py:113-117`), VARCHAR of the longest member name (`CONFLICTING`, 11); the stored value is the member **name**, so `LISTED` (6 characters) |
| DDL | None expected. The creating migration (`603848a52d5b`, line 66) declares no CHECK. **Read-only SQL 4 (research.md) must confirm the length is at least 11 and that no CHECK constraint mentions the column**; if not, the revision first widens the column or drops the CHECK (design for both outcomes) |
| Not changed | `models/source.py::VerificationStatus` (the provenance enum, `scholarship_sources.verification_status`) stays as is; `schemas/discovery.py:21` stops importing it (api-delta.md) |
| Values | `verified`, `listed`, `unverified`, `conflicting`; `verified` is set only by `scholarship_repo.promote_to_verified` |

## New table: `verification_reclassification`

Written and filled **only by the migration**; it exists so the one non-additive step can be undone. Droppable once 004 is accepted.

| Column | Type | Notes |
|---|---|---|
| `scholarship_id` | `uuid` PK, FK `scholarships.id` ON DELETE CASCADE | |
| `previous_verification_status` | `varchar(11)` NOT NULL | Value before the migration (`VERIFIED`) |
| `previous_lifecycle_status` | `varchar(32)` NOT NULL | Value before the migration |
| `migrated_at` | `timestamptz` NOT NULL DEFAULT `now()` | |

## Migration data step (NOT additive)

In this order, inside the revision, as the owner:

1. `INSERT INTO verification_reclassification (scholarship_id, previous_verification_status, previous_lifecycle_status) SELECT id, verification_status, lifecycle_status FROM scholarships WHERE verification_status = 'VERIFIED' OR lifecycle_status = 'VERIFIED' ON CONFLICT DO NOTHING`.
2. `UPDATE scholarships SET verification_status = 'LISTED' WHERE verification_status = 'VERIFIED'`.
3. `UPDATE scholarships SET lifecycle_status = 'UNVERIFIED' WHERE lifecycle_status = 'VERIFIED'` (a record is lifecycle `verified` only when `verification_status = verified`, `services/lifecycle.py:113-117`; FR-VERIFY-7).

| Property | Statement |
|---|---|
| Rows affected | 56 of 57 on 2026-12-04 (live read-only check); the count at migration time is whatever the table holds |
| Idempotent | Yes: step 1 is `ON CONFLICT DO NOTHING`, steps 2 and 3 select by the old value, so a second run changes nothing |
| `conflicting` rows | Untouched |
| Rollback | `alembic downgrade -1` sets `verification_status` and `lifecycle_status` back from `verification_reclassification`, then drops it. A record promoted to `verified` after the migration has no row there and is left `verified` (the safe direction) |
| Compatibility | Code from before 004 cannot load a row whose status is `LISTED` (not an enum member). Deploy the migration and the new image back to back; to roll the code back, run the downgrade first (plan, "Migration statement") |

## New table: `record_confirmation`

Per-record state of the official-page confirmation step. Its own table, not columns on `scholarships` (same reason as 003's `classify_pending`: what a record means stays a 004 matter, and the table is droppable).

| Column | Type | Notes |
|---|---|---|
| `scholarship_id` | `uuid` PK, FK `scholarships.id` ON DELETE CASCADE | One row per record, created lazily the first time the step reaches a `listed` record |
| `state` | `varchar(16)` NOT NULL DEFAULT `pending` | `pending`, `not_found`, `fetch_failed`, `deferred`, `extracted`, `not_qualified`, `promoted` |
| `official_page_url` | `text` NULL | The record's own page when one was found (plan, "How the confirmation step finds each record's own official page"); never a homepage guess |
| `link_reason` | `varchar(24)` NULL | When not found: `no_detail_link`, `ambiguous_link`, `off_domain_link`, `outside_prefix` |
| `attempts` | `integer` NOT NULL DEFAULT 0 | Counted for extraction attempts that reached the provider, not for gate refusals |
| `backoff_level` | `integer` NOT NULL DEFAULT 0 | Input to `cadence.backoff_minutes` (`services/cadence.py:82-86`) |
| `next_attempt_at` | `timestamptz` NULL | Selection is `next_attempt_at IS NULL OR <= now`, oldest first |
| `last_reason` | `varchar(32)` NULL | A reason class (`page_truncated`, `no_deadline`, `no_eligibility`, `provider_quota`, `provider_error`, `provider_parse`, `fetch_error`, `gate_deferred`), never page or provider text (003 FR-ERR-4) |
| `last_attempt_at` | `timestamptz` NULL | |
| `page_fingerprint` | `varchar(64)` NULL | `content_fingerprint` of the fetched page (003 service), so an unchanged page is not re-extracted |
| `truncated` | `boolean` NOT NULL DEFAULT false | Page text longer than the model input limit; blocks promotion (P4-EL-3) |
| `deadline_kind` | `varchar(16)` NULL | `date`, `rolling`, `not_applicable`, or NULL (unknown) |
| `eligibility_grounded_count` | `integer` NOT NULL DEFAULT 0 | Requirements that passed the grounding rule |
| `confirmed_at` | `timestamptz` NULL | Set only on promotion |
| `created_at`, `updated_at` | `timestamptz` | |

State transitions: `pending` -> `not_found` (no unique link; retried after back-off) | `deferred` (gate refused; retried at the gate's retry time) | `fetch_failed` (retried after back-off) | `extracted` (facts stored, bar not yet checked) -> `promoted` (ADR-0013 holds) | `not_qualified` (a condition is missing; retried only if the page fingerprint changes or the forced re-check interval passes). A `promoted` row whose later confirmation no longer meets the bar goes to `not_qualified` and the record returns to `listed`.

Index: `ix_record_confirmation_due` on (`state`, `next_attempt_at`).

## New table: `scholarship_merges`

Audit trail of the duplicate merge, and the work list for re-pointing Qdrant points.

| Column | Type | Notes |
|---|---|---|
| `loser_id` | `uuid` PK | The merged-away id; not a foreign key (the row is deleted) |
| `survivor_id` | `uuid` NOT NULL, FK `scholarships.id` | |
| `merged_at` | `timestamptz` NOT NULL DEFAULT `now()` | |
| `qdrant_repointed` | `boolean` NOT NULL DEFAULT false | Set true after the loser's points were re-pointed to the survivor; a false row is repaired by the next run |

Index: `ix_scholarship_merges_survivor` on `survivor_id`.

## New columns (all nullable or defaulted; no table rewrite)

| Table.column | Type | Why |
|---|---|---|
| `requirements.evidence_snippet` | `text` NULL | FR-VERIFY-9; grounded quote, at most 300 characters |
| `funding_details.evidence_snippet` | `text` NULL | FR-VERIFY-9 |
| `matches.profile_fingerprint` | `varchar(64)` NULL | AL-06: a profile edit between two matches is not reported as a scholarship change; rows from before 004 are NULL and are treated as different once |
| `monitoring_runs.alerts_dropped` | `integer` NOT NULL DEFAULT 0 | AL-13: owner x event pairs not processed because the cap was hit; constant default is metadata-only on current PostgreSQL |

## Existing columns now written (no schema change)

| Column | Written by | Notes |
|---|---|---|
| `scholarship_fields.evidence_snippet` (`models/scholarship.py:145`) | confirmation step, `url_match` persist node | Never written before (audit row `scholarship_fields`, B-83) |
| `scholarship_fields` rows with keys `deadline`, `deadline_state`, `country_raw`, `_possible_duplicate_of`, `closing_evidence` | confirmation step, country normalisation, dedup | Existing generic shape `key / value / value_status / confidence / source_id` |
| `scholarships.deadline`, `official_scholarship_url`, `closing_status`, `last_verified_at`, `country` | confirmation step (only after grounding), country normalisation | `official_scholarship_url` is replaced by the found page **only on promotion** (OQ-2) |
| `scholarships.country` | normalisation | Canonical value is the ISO 3166-1 alpha-2 code; unknown becomes NULL with the raw text in `country_raw` |

## No new SQL tables or columns for

- Confirmation settings (`CONFIRM_BATCH` default 10, `CONFIRM_BACKOFF_BASE_MINUTES` 60, `CONFIRM_BACKOFF_CAP_MINUTES` 1440, `EMBED_BATCH_MAX`): settings in `core/config.py`.
- The country table and the chunk section keyword table: code (`data/reference/countries.py`, `rag/chunk.py`).
- Candidate-source merging: operates on existing `candidate_sources` rows (`signals.seen_count`, `signals.discovered_from_urls`); no schema change.

## Qdrant (not SQL)

Collection `scholarship_chunks` (single collection, vector size 768 unchanged). Point payload after 004:

| Payload field | Type | Notes |
|---|---|---|
| `scholarship_id` | keyword (indexed, existing) | |
| `source_url` | keyword, **new payload index** | Delete filter |
| `generation` | keyword, **new payload index** | One uuid per ingest; stale chunks have a different value |
| `text`, `retrieved_at` | unchanged | |
| `ingested_at` | ISO timestamp | New |
| `section_type` | string | New: `eligibility`, `funding`, `dates`, `application`, `about`, `other` (research R-11) |
| `degree_level`, `country` | string or null | New: from the stored record; `country` is the ISO alpha-2 code |

Points written before 004 lack `generation`, `section_type`, `degree_level`, `country`; `python -m app.services.reindex_chunks` adds them in place (payload only) and deletes older generations of the same page. No re-embedding, so the migration needs no Qdrant downtime.

## Table-by-table summary of the revision

| Object | Kind | Additive? |
|---|---|---|
| `verification_reclassification` | new table | yes |
| `record_confirmation` | new table + 1 index | yes |
| `scholarship_merges` | new table + 1 index | yes |
| `requirements.evidence_snippet`, `funding_details.evidence_snippet`, `matches.profile_fingerprint`, `monitoring_runs.alerts_dropped` | new columns | yes |
| `scholarships.verification_status`, `scholarships.lifecycle_status` | data update | **no** (rewrites existing rows; rollback from `verification_reclassification`) |
| `scholarships.verification_status` column length / CHECK | none expected | only if SQL 4 shows a problem |
