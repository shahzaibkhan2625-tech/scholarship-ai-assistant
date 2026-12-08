# Data Model: Source Coverage at Scale (006)

Written 2026-12-09. **Alembic chain of revisions, one per batch that needs one**, applied together at the single production deploy (the batches below are merged to `main` one at a time, but deployed once). The first revision's `down_revision` is the head read from `backend/migrations/versions` at the time (`d7f3a1b8c906` on `5f6b5da`; the revision's test reads `alembic heads` first, as 004's did). Revision ids are generated at implementation time and shown here as `<rev-B1>` ... `<rev-B7>`.

**Everything is additive. There is no destructive and no non-reversible data step.** Two data steps exist (jurisdiction back-fill of 5 registry rows, B4; a back-fill of the new `candidate_sources` columns, B6); both write only nullable new columns, are idempotent and are reversible by dropping the columns. Existing columns (`source_registry.country`, `.region`, `scholarships.country`, ...) are **kept and untouched**.

All new tables and columns work for the least-privilege role `scholarship_app` (no DDL; `SELECT/INSERT/UPDATE` as listed); the role script (`scripts/db/`) is re-run after the migrations (010, runbook §14). Rows that are append-only get no `UPDATE`/`DELETE` grant for the app role, like `audit_log`.

---

## B1 `<rev-B1>` — Token measurement (story 3)

### New table: `llm_usage` (one row per provider call that was made)

| Column | Type | Notes |
|---|---|---|
| `id` | `uuid` PK | |
| `at` | `timestamptz` NOT NULL DEFAULT `now()` | when the reply was received |
| `budget_day` | `date` NOT NULL | the gate's budget day (America/Los_Angeles boundary), same value as the ledger row of that call |
| `request_type` | `varchar(16)` NOT NULL | `generate` or `embed` (the existing `RequestType` values) |
| `priority_class` | `varchar(24)` NOT NULL | the existing `Priority` values |
| `source_id` | `uuid` NULL, FK `source_registry.id` ON DELETE SET NULL | set when the call is bound to a source by the context scope (below); NULL otherwise |
| `model` | `varchar(64)` NULL | the configured model name used for the call |
| `input_tokens` | `integer` NULL | `usage_metadata.prompt_token_count`; NULL = unmeasured |
| `output_tokens` | `integer` NULL | `usage_metadata.candidates_token_count`; NULL = unmeasured |
| `thinking_tokens` | `integer` NULL | `usage_metadata.thoughts_token_count`; NULL when the model reports none |
| `total_tokens` | `integer` NULL | `usage_metadata.total_token_count` |
| `input_chars` | `integer` NULL | embed: the total length of the texts sent (measured locally); generate: the prompt length |
| `measured` | `boolean` NOT NULL | true only when `input_tokens` and `output_tokens` were both returned by the provider (generate); embed rows are always `false` on the Developer API (research R-3) |
| `outcome` | `varchar(24)` NOT NULL DEFAULT `ok` | `ok` or `provider_error` (a call that reached the provider and failed has no tokens; kept so counts match the ledger) |

Indexes: `ix_llm_usage_day (budget_day, request_type, priority_class)`, `ix_llm_usage_source_day (source_id, budget_day)`.
**No prompt, response, page text, user id or e-mail is stored** (FR-TOKEN-1). A refused or deferred call writes **no** `llm_usage` row (it made no request); it stays in the existing ledger.
Retention: same window as `llm_budget_ledger` (the 011-era retention job's budget-ledger window; the plan adds `llm_usage` to the existing prune function, one more `DELETE` by `budget_day`); app role: `SELECT, INSERT, DELETE` (the retention job runs as the app role).
Failure rule: a failed insert of a usage row is logged by class and swallowed; it never fails the LLM call or the route (FR-TOKEN-3: measurement observes, it does not gate).

**Context scope (code, not schema)**: a new context manager `llm_source(source_id)` beside `llm_priority`, set by the monitoring tick, the confirmation step and the import for the source they work on. No signature changes.

**No configuration table.** Prices are settings: `LLM_PRICE_INPUT_PER_MTOK`, `LLM_PRICE_OUTPUT_PER_MTOK` (decimal, per million tokens, optional) and `LLM_PRICE_CURRENCY` (default `USD`). With no prices configured the view reports tokens only (FR-TOKEN-4).

---

## B2 `<rev-B2>` — Multi-page official records (stories 1, 2)

### New table: `record_page` (the pages of a record's official page set)

| Column | Type | Notes |
|---|---|---|
| `id` | `uuid` PK | |
| `scholarship_id` | `uuid` NOT NULL, FK `scholarships.id` ON DELETE CASCADE | |
| `url` | `text` NOT NULL | the fetched page URL (after redirects, as stored by the confirmation step today) |
| `role` | `varchar(16)` NOT NULL | `intro`, `eligibility`, `apply`, `funding`, `documents`, `other` |
| `position` | `smallint` NOT NULL | 0 = the intro page; the rest in the deterministic selection order |
| `fingerprint` | `varchar(64)` NULL | `content_fingerprint.fingerprint_html` of the page; NULL when not fetched |
| `truncated` | `boolean` NOT NULL DEFAULT `false` | the page text exceeded the model input limit |
| `outcome` | `varchar(24)` NOT NULL | `fetched`, `fetch_failed`, `robots_blocked`, `skipped_cap`, `skipped_size`, `not_included` |
| `fetched_at` | `timestamptz` NULL | |
| `created_at` | `timestamptz` NOT NULL DEFAULT `now()` | |

Unique `(scholarship_id, url)`; index `(scholarship_id, position)`. The intro page is also kept in `scholarships.official_scholarship_url` (replaced only on promotion, 004 OQ-2: unchanged), so every existing reader of that column is unaffected. Delete-and-reinsert per run is the replacement rule (a page set is a snapshot of the last run). App role: `SELECT, INSERT, UPDATE, DELETE`.

### New columns on `record_confirmation` (004's state table)

| Column | Type | Notes |
|---|---|---|
| `page_set_fingerprint` | `varchar(64)` NULL | hash of the ordered page fingerprints; equal on a re-run = no model request (FR-PAGES-6) |
| `pages_fetched` | `smallint` NULL | count of `fetched` pages in the last run |
| `pages_skipped` | `smallint` NULL | count of pages skipped for cap, size or robots |

The existing single `page_fingerprint` keeps its meaning (the intro page) so 004's unchanged-page check still works for records without siblings.

### New nullable column: `evidence_url`

`scholarship_fields.evidence_url text NULL`, `requirements.evidence_url text NULL`, `funding_details.evidence_url text NULL`. The URL of the page of the set in which the fact's quote was re-found (FR-PAGES-4: "the evidence names its page"). NULL for all pre-006 facts (they came from a single page whose URL is the record's official URL). No other change to the three tables.

### Status values (no DDL)

`record_confirmation.state` gains no value; `last_reason` (free `varchar`) gains `page_set_partial`, `sibling_robots_blocked`, `sibling_fetch_failed`, `page_set_size`. `scholarships.lifecycle_status` and `verification_status` gain no value.

---

## B3 `<rev-B3>` — Throttling and URL identity (stories 9, 10)

### New table: `activation_queue` (approved sources waiting for capacity)

| Column | Type | Notes |
|---|---|---|
| `source_id` | `uuid` PK, FK `source_registry.id` ON DELETE CASCADE | the registry row exists with `status = pending` (existing `SourceStatus.PENDING`; connectors already refuse non-`active` sources) |
| `queued_at` | `timestamptz` NOT NULL DEFAULT `now()` | |
| `priority` | `integer` NOT NULL | lower first; set from the pack order (D-4) then the candidate priority (B6); ties by `queued_at`, then `source_id` |
| `activated_at` | `timestamptz` NULL | set when the source is moved to `active` |
| `override_by` | `uuid` NULL | the operator who activated it ahead of capacity (audited) |
| `override_note` | `text` NULL | the expected deferral increase shown at the time (text, no secret) |

Row lifetime: inserted at approval when capacity does not allow immediate activation; `activated_at` set on activation; the row is kept as history. App role: `SELECT, INSERT, UPDATE`. The queue position is computed (`ORDER BY priority, queued_at, source_id` over rows with `activated_at IS NULL`), never stored.

### No schema change for URL identity (story 10)

`scholarships.official_scholarship_url` is unchanged; the lookup changes in code (see plan). A partial index `ix_scholarships_official_url` on the column is added **if** the plan's read of the existing indexes shows none (checked at implementation with `\d scholarships`; an additive non-unique index).

---

## B4 `<rev-B4>` — Jurisdiction, robots, honest coverage (stories 4, 7 robots part, 8)

### New columns on `source_registry`

| Column | Type | Notes |
|---|---|---|
| `level` | `varchar(16)` NULL | `national`, `regional`, `institution`, `supranational` (D-2 A); NULL = not yet classified (flagged, never guessed) |
| `country_code` | `char(2)` NULL | ISO 3166-1 alpha-2 via the 004 country table; NULL for `supranational` sources and for unmapped legacy values |
| `region_code` | `varchar(6)` NULL | ISO 3166-2 subdivision code (e.g. `PK-PB`) for `regional` sources; NULL otherwise |
| `institution_id` | `uuid` NULL, FK `universities.id` ON DELETE SET NULL | for `institution` sources |
| `parent_source_id` | `uuid` NULL, FK `source_registry.id` ON DELETE SET NULL | self reference; a source with an inactive parent is not monitored (FR-JUR-4) |
| `language` | `varchar(8)` NOT NULL DEFAULT `en` | primary language of the source's pages (BCP-47 primary subtag); gate for FR-LANG-4 |
| `terms_status` | `varchar(16)` NOT NULL DEFAULT `not_reviewed` | `not_reviewed`, `permitted`, `restricted`, `forbidden` |
| `terms_url` | `text` NULL | |
| `terms_note` | `text` NULL | a human-written note (no page content) |
| `terms_reviewed_by` | `uuid` NULL | |
| `terms_reviewed_at` | `timestamptz` NULL | |

Existing `country` and `region` text columns are **kept**. A CHECK is **not** added (the repository's enum columns are `native_enum=False` VARCHAR without CHECK; level validation is in the schema layer like the other enums). Index `(country_code, level)`.

**Data step (idempotent, only fills NULLs)**:
- `country_code` := the existing `country` when it is an ISO alpha-2 code in the 004 table; `EU` is not a country: `country_code` stays NULL and `level := 'supranational'`. The five production values (PK, EU, DE, HU, SA) all resolve; any other value stays raw and the source is listed in the migration's output as "needs classification".
- `level` := `institution` for `source_type IN (university, department)`; `supranational` for `country = 'EU'`; `national` for the other types **only** when `country_code` was resolved; otherwise NULL.
- `region_code`, `institution_id`, `parent_source_id`, `terms_*` stay NULL / `not_reviewed`. Linking KAUST to a `universities` row is an operator CLI step, not a guess in the migration.
- `language := 'en'` for all five (the default; the plan's research found the existing sources' pages in English for HEC and EACEA; DAAD, Stipendium Hungaricum and KAUST are bilingual or English listings; this is the pre-006 behaviour, not a verification of every page).
Reversible: dropping the new columns restores the previous shape.

### New columns on `universities`

| Column | Type | Notes |
|---|---|---|
| `country_code` | `char(2)` NULL | from the 004 table; the existing `country` text column stays |
| `name_key` | `varchar(200)` NULL | the one shared normalised-name key (`core/names.py`, 004) |
| `website_host` | `varchar(255)` NULL | normalised host (no `www.`) |
| `source_id` | `uuid` NULL, FK `source_registry.id` ON DELETE SET NULL | the institution source that created or claimed the row |
| `created_at` | `timestamptz` NOT NULL DEFAULT `now()` | |

Unique `(name_key, country_code)` WHERE both are NOT NULL (a partial unique index): one institution, one row (FR-JUR-3). `programs` is unchanged in 006 (program-level facts stay out of the first expansion; the table is reachable from `universities`).

### New table: `source_robots` (the recorded robots.txt verdict per host)

| Column | Type | Notes |
|---|---|---|
| `host` | `varchar(255)` PK | normalised host (no `www.`) |
| `fetched_at` | `timestamptz` NOT NULL | |
| `expires_at` | `timestamptz` NOT NULL | refresh time (`ROBOTS_REFRESH_HOURS`, default 24) |
| `outcome` | `varchar(24)` NOT NULL | `rules` (200 with rules), `none_4xx` (4xx: no restriction, RFC 9309), `unreachable` (5xx, timeout, DNS: treated as disallow), `blocked_challenge` (a bot-challenge page: not fetchable automatically), `invalid` |
| `http_status` | `smallint` NULL | |
| `rules_text` | `text` NULL | the robots.txt body, capped at 64 KB (the parser input; the body is a public file) |
| `content_hash` | `varchar(64)` NULL | |
| `previous_hash` | `varchar(64)` NULL | the hash before the last change |
| `changed_at` | `timestamptz` NULL | when `content_hash` last changed |
| `crawl_delay_seconds` | `real` NULL | for the product token, else `*` |
| `last_good_at` | `timestamptz` NULL | the last time the outcome was `rules` or `none_4xx` (used by the stale policy, decision P-6) |

App role: `SELECT, INSERT, UPDATE`. The verdict for a *path* is computed from `rules_text` at use time (never stored per path). The change history is `previous_hash` + `changed_at` + the fetch-log outcome rows; a full history table is not added.

### `source_fetch_log.outcome` (varchar(24), existing column) gains values

`robots_blocked` (the path is disallowed or the verdict is unavailable; stored with `status = ok`, `items_found = NULL`, like `unchanged`, so the failure streak and "last real extraction" readers ignore it — ADR-0014 decision 7 pattern), `robots_unavailable`, `blocked_challenge`. No DDL (the column is `varchar(24)`; the longest new value is 19 characters). The coverage service reads them (story 8).

---

## B5 `<rev-B5>` — Roles, queue, cross-check, per-source budget (stories 6, 7 rest)

### New table: `role_assignment`

| Column | Type | Notes |
|---|---|---|
| `id` | `uuid` PK | |
| `user_id` | `uuid` NOT NULL, FK `users.id` ON DELETE CASCADE | |
| `role` | `varchar(16)` NOT NULL | `reviewer` in 006 (the operator stays `users.is_operator`) |
| `scope_type` | `varchar(16)` NULL | NULL = no scope (all candidates). **Later**: `country` |
| `scope_value` | `varchar(64)` NULL | NULL when `scope_type` is NULL. **Later**: an ISO alpha-2 code |
| `granted_by` | `uuid` NULL | NULL when granted by the server command (no signed-in actor) |
| `granted_at` | `timestamptz` NOT NULL DEFAULT `now()` | |
| `revoked_at` | `timestamptz` NULL | |
| `revoked_by` | `uuid` NULL | |

CHECK `((scope_type IS NULL) = (scope_value IS NULL))` (the pair is both set or both NULL; this is the **only** CHECK the plan adds, and it is what lets a later scope be a row with values rather than a column change). Unique partial index `(user_id, role, COALESCE(scope_type,''), COALESCE(scope_value,'')) WHERE revoked_at IS NULL` (one active assignment per scope). An index on `(user_id) WHERE revoked_at IS NULL`. App role: `SELECT` only on this table: **granting and revoking are server commands run with the owner connection**, never through the app (A22); the app reads it to authorise.

### New columns on `candidate_sources`

| Column | Type | Notes |
|---|---|---|
| `country_code` | `char(2)` NULL | the directory entry's country (B6) or derived from the host's ccTLD by a fixed table when deterministic; NULL otherwise. **The attribute a later country scope compares against** |
| `decision` | `jsonb` NULL | `{decided_by, role_used: "operator"\|"reviewer", scope_at_decision: null\|{type,value}, decided_at, snapshot: {precheck, robots, terms}}`; written once at approve/reject; never updated |

`reviewed_by` and `reviewed_at` (existing) stay in use. Existing rows: `decision` NULL.

### New table: `llm_source_ledger` (per-source background counts, atomic with the gate)

| Column | Type | Notes |
|---|---|---|
| `budget_day` | `date` | PK part |
| `source_id` | `uuid` | PK part, FK `source_registry.id` ON DELETE CASCADE |
| `request_type` | `varchar(16)` | PK part |
| `event` | `varchar(24)` | PK part: `allowed`, `deferred_source_budget` |
| `count` | `integer` NOT NULL DEFAULT 0 | |
| `updated_at` | `timestamptz` | |

Incremented in the same transaction and under the same advisory lock as `llm_budget_ledger` (ADR-0014 decision 5). Same retention. App role: `SELECT, INSERT, UPDATE, DELETE`.

### New columns on `source_registry`

`llm_daily_budget integer NULL` (calls per budget day for this source in background classes; NULL = no per-source budget, the default, FR-SRCRULE-3) and `llm_weekly_budget integer NULL`. Changed only by the existing operator CLI `source_rules` (audited, 003), extended with `budget`.

---

## B6 `<rev-B6>` — Directories, seed packs, bulk import (story 5)

### New table: `import_directory`

| Column | Type | Notes |
|---|---|---|
| `id` | `uuid` PK | |
| `name` | `varchar(200)` NOT NULL | |
| `url` | `text` NOT NULL | the directory page (or `file:` label for an owner CSV; no path to a server file is stored) |
| `owner_organisation` | `varchar(200)` NOT NULL | |
| `country_code` | `char(2)` NULL | |
| `level` | `varchar(16)` NOT NULL | the level of the sources the directory lists |
| `format` | `varchar(16)` NOT NULL | `html_list`, `csv` |
| `parser` | `jsonb` NULL | the declarative selector set for `html_list` (item, name, link, region); validated by a schema, no code |
| `status` | `varchar(16)` NOT NULL DEFAULT `proposed` | `proposed`, `approved`, `rejected`, `retired` |
| `approved_by` | `uuid` NULL | |
| `approved_at` | `timestamptz` NULL | |
| `robots` | `jsonb` NULL | verdict snapshot at approval: `{outcome, fetched_at, path_allowed, crawl_delay}` |
| `terms_status` / `terms_url` / `terms_note` | as `source_registry` | a directory is a third-party page; its terms are reviewed by a human before import |
| `created_at` | `timestamptz` NOT NULL DEFAULT `now()` | |

App role: `SELECT, INSERT, UPDATE` (operator routes only).

### New table: `seed_pack`

| Column | Type | Notes |
|---|---|---|
| `id` | `uuid` PK | |
| `country_code` | `char(2)` NOT NULL | |
| `name` | `varchar(200)` NOT NULL | e.g. `Pakistan` |
| `order_rank` | `smallint` NOT NULL | the D-4 pack order (1 Pakistan, 2 Germany + EU, 3 Hungary + Italy, 4 Gulf); changeable by the owner before tasks |
| `status` | `varchar(16)` NOT NULL DEFAULT `draft` | `draft`, `in_review`, `approved`, `rejected` |
| `reviewed_by` / `reviewed_at` | `uuid` / `timestamptz` NULL | pack-level decision |
| `exceptions` | `jsonb` NOT NULL DEFAULT `[]` | per-entry exceptions `[{candidate_id, decision, note}]` recorded with the pack decision |

### New columns on `candidate_sources` (besides B5's)

| Column | Type | Notes |
|---|---|---|
| `directory_id` | `uuid` NULL, FK `import_directory.id` ON DELETE SET NULL | NULL for link-detected candidates (ADR-0005) |
| `pack_id` | `uuid` NULL, FK `seed_pack.id` ON DELETE SET NULL | |
| `level` | `varchar(16)` NULL | |
| `host_key` | `varchar(255)` NULL | the normalised host (no `www.`); the dedupe key (FR-IMPORT-6); unique partial index among `status = pending` |
| `precheck` | `jsonb` NULL | `{checks: [{name, result: pass|fail|skipped, reason_class}], at}` |
| `robots` | `jsonb` NULL | `{outcome, fetched_at, path_allowed, crawl_delay}` |
| `terms` | `jsonb` NULL | `{url, found_link: bool, note}` (a note is human-written at review) |
| `priority` | `integer` NULL | the deterministic queue rank (lower first) |
| `import_rejection` | `varchar(32)` NULL | the reason class for an entry that failed a pre-check (such entries are stored with `status = rejected` and a reason, so they are not re-fetched on the next import) |

Data step: fill `host_key` for existing rows from `url` with the 004 normaliser (idempotent; rows with an unparseable URL keep NULL).

**Guardrail (a test, not a column)**: no module under `app/services/source_import*` or `app/sources/import*` may call a `source_repo` write other than candidate writes (AST test, like ADR-0005's guardrail for the Discovery Agent). Approval still goes through the existing approve route.

---

## B7 `<rev-B7>` — Languages, query dimensions, follow-ups (stories 11–13)

### New column on `source_registry`

`additional_official_hosts jsonb NOT NULL DEFAULT '[]'` — `[{host, path_prefixes: [..], note, approved_by, approved_at}]` (D-9). Changed only by an audited operator command (`python -m app.services.source_hosts add|remove`). Used by `find_detail_link` (an extra accepted host) and nothing else; it does not make the host a registry source and never relaxes the fetch gate for other purposes.

### New column on `source_fetch_log`

`content_chars integer NULL` — the length of the page text offered to the extractor. Needed to decide, from measurement, whether any listing exceeds the 20 000-character cut (D-10; research R-12). No other change.

### No schema for languages and query dimensions

Keyword lists, month tables and the language gate are code and configuration (`app/data/reference/`), plus the B4 `language` column. Query dimensions use existing columns (`scholarships.university_id`, `funding_status`, `deadline`, requirement categories, `intake` on `programs`); where a dimension has no stored data the query reports "not covered" (FR-QUERY-1).

---

## What each new table is for, in one place (entry points)

| Table / column | Written by | Read by |
|---|---|---|
| `llm_usage` | the LLM wrapper after every provider reply (all entry points) | operator usage route, CLI report, throttle headroom |
| `record_page`, `evidence_url`, `page_set_fingerprint` | the confirmation step (scheduler, CLI) | the scholarship read route, URL match, indexing |
| `activation_queue` | source approval; the daily activation step | operator queue route, scheduler |
| `source_registry` jurisdiction columns | migration; source approval; operator CLI | coverage, query plan, scheduler (parent rule) |
| `universities` columns | source approval (institution sources); `POST /discovery` | coverage, query plan |
| `source_robots` | the robots gate on first use and refresh; import pre-check | every fetch path, coverage |
| `role_assignment` | the server command only | route dependencies (queue, decisions) |
| `candidate_sources` new columns | the import; approve/reject routes | the queue route, coverage |
| `llm_source_ledger` | the gate (admission) | the gate, operator usage route |
| `import_directory`, `seed_pack` | operator routes and CLI | the import, the queue |
| `additional_official_hosts` | the audited operator command | `find_detail_link` |
