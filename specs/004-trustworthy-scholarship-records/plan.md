# Implementation Plan: Trustworthy Scholarship Records

**Branch**: `004-trustworthy-scholarship-records` | **Date**: 2026-12-04 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/004-trustworthy-scholarship-records/spec.md` (approved by the manager at commit `61f68cd`, with the plan-phase edits A1-A3 of 2026-12-04: citation fix for FR-INDEX-5, decision R-3, supporting audit rows)

## Summary

Every code reading below was done on 2026-12-04 against `main` after features 002, 003 and 010 (Alembic head `b4e7a91c3d52`). The lesson of deviation D-1 (EACEA looked open and was already fixed) was applied to every audit row: no fix is designed before the code was read. Of the 35 audit rows assessed (AL-03 and AL-04 are out by manager decision and not assessed), 33 are still true, 1 is partly fixed (B-19) and 1 was already fixed (B-182, by 002; closed by D-1).

The plan makes five changes:

1. **`listed` and the reclassification** (story 1, 2): one new enum value, a data-only migration that moves every existing `verified` row to `listed` (with a side table so it can be rolled back), `mark_confirmed_by_monitoring` setting `listed`, and every consumer reading the status (Q&A, matching, alerts, coverage, readiness, discovery results).
2. **An official-page confirmation step** (story 1): a scheduler step and an operator CLI that, for each `listed` record, finds the record's own page on its registry source, fetches it, extracts deadline, eligibility, requirements and funding with deterministic grounding, writes an evidence snippet for each stored fact, indexes the page, and promotes the record to `verified` only if ADR-0013 holds. All LLM work runs under 003's backfill class; a failure leaves the record unchanged. It is the answer to P4-EL-2 (a listing cannot give a detail link) and it is what makes deadlines, `expired`, indexing and evidence possible at all, because production has 0 deadlines.
3. **Record-quality fixes** (story 3, 6): country stored by the R-4 rules (host country; a list plus a single column; legacy values copied untouched), the funding value kept, `expired` and `closed` actually set, duplicates prevented (and a merge command kept for future data), the conflict policy running in the live paths, ingestion retries with a real wait, alert gaps closed.
4. **Index fixes** (story 4): re-ingest replaces a page's chunks (new first, old deleted after), payload gains `section_type`, `degree_level`, `country`, a no-embedding maintenance command cleans what is already there.
5. **Candidate `www.` fix** (story 5) and **deploy automation** (decision R-3): one-command deploy that stops at the first failed step.

**Migration: yes. One Alembic revision** with three new tables, four additive columns and one **non-additive data step** (the reclassification). See "Migration statement". Nothing here is implemented yet.

## Technical Context

**Language/Version**: Python 3.12 (existing)
**Primary Dependencies**: FastAPI, SQLAlchemy 2, Alembic, APScheduler 3.x, `google-genai`, `beautifulsoup4`, `qdrant-client` (all declared). **No new dependency.** Country reference data is a committed Python table (no `pycountry`). `shellcheck` is added to CI as a tool, not a Python dependency.
**Storage**: PostgreSQL on Neon; Qdrant Cloud collection `scholarship_chunks`. Three new tables, four new nullable or defaulted columns. The application runs as `scholarship_app` (no DDL); migrations run as the owner; the role script is re-run after them (010, runbook §14).
**Testing**: pytest with the per-test rollback fixture, fake provider, fake clock, fake Qdrant client; no live provider calls in CI (constitution Principle V); one new scored eval case; shellcheck and a stubbed dry-run test for the deploy script.
**Target Platform**: Linux container (podman) on the Oracle VM behind Caddy; one uvicorn worker, scheduler in-process.
**Project Type**: Backend-only modular monolith (frontend deferred).
**Performance Goals**: Confirmation touches at most the backfill share of LLM requests per day (6, 003 value) and at most `CONFIRM_BATCH` records per tick; one HTTP fetch of a record's page per record, paced by the source's `min_request_delay_seconds`. The listing page is fetched once per source per tick, not once per record.
**Constraints**: no secrets or page content in logs or recorded reasons; no fabrication (every stored fact is re-found in the page text by a deterministic check); monitoring and confirmation stay deterministic workflows (not agents); fetches only through `safe_get` and only inside a registry-approved source's domain and `allowed_path_prefixes`.
**Scale/Scope**: 57 scholarships, 5 registered sources (2 monitored web discovery sources), 0 production users. The design works unchanged when 006 multiplies sources.

## What the real code does today (checked before designing)

Result key: **STILL TRUE** (defect present on 2026-12-04), **ALREADY FIXED** (by which feature), **PARTLY**. Decision: **IN** (backs an item of the §22 row; a fix is designed below) or **OUT** (reason). `file:line` was read on 2026-12-04; every task re-reads the file before editing it.

### Audit rows named in the spec

| Row | What the code does now (file:line) | Result | Decision |
|---|---|---|---|
| B-56 | `VerificationStatus` has `VERIFIED / UNVERIFIED / CONFLICTING` only (`models/scholarship.py:43-46`); column is a non-native enum (`:113-117`) | STILL TRUE | IN |
| B-120 | No official-page verification exists; `listed` does not exist | STILL TRUE | IN |
| R-01 | Payload is `scholarship_id, source_url, text, retrieved_at` only (`rag/embed.py:27-35`) | STILL TRUE | IN |
| R-04 | One collection `scholarship_chunks` (`data/vectors/qdrant_client.py:23`); user documents are not vectorised | STILL TRUE | IN for "one collection stays"; other collections OUT (not in the §22 row) |
| R-05 | `ids = [str(uuid.uuid4()) ...]`, no delete (`qdrant_client.py:85`); `url_match` re-ingests on every call (`workflows/url_match/graph.py:124-131`) | STILL TRUE | IN |
| P4-DL-2 | `_normalize_domain` strips `www.` (`tools/detect_candidate_links.py:94-98`) but the caller builds `known_domains` from raw registry domains that keep it (`sources/connectors/official_fetch.py:376`; seeds `www.eacea...`, `www.hec.gov.pk`), so a link back to a registered `www.` source is proposed as a new candidate; the sub-domain case: `domain == own_domain` only (`:143-144`) | STILL TRUE | IN |
| P4-SR-4 | Stored `url` keeps `www.`, the compared `domain` does not: `domain_from_url(candidate.url) == domain` (`data/repositories/source_repo.py:577-579`; `domain_from_url` returns `netloc` at `:529-533`); also `get_source_by_domain(db, domain)` at `:572` compares a stripped domain to registry domains | STILL TRUE | IN |
| B-182 | EACEA zero-candidate problem | ALREADY FIXED (002, T140) | Closed by D-1; no work |

### Alert gaps (Blueprint §22 "alert gaps")

| Row | What the code does now | Result | Decision |
|---|---|---|---|
| AL-06 | `decide_alert` compares the new match with the last stored one (`services/alerts.py:208-219`, prior read at `:274`); a profile edit between the two changes the set and is reported as a scholarship change | STILL TRUE | IN |
| AL-07 | `_FAVORABLE = {eligible, likely, possibly}` (`alerts.py:49`); no prior match and verdict `unknown_requires_verification` (any record with no deadline, BR-06) returns `None` (`:221-222`) | STILL TRUE | IN |
| AL-11 | Every owner x event calls `match_scholarship` (`alerts.py:275`) which always inserts a `matches` row (`services/matching.py:35-58`) and may call the LLM | STILL TRUE | IN |
| AL-13 | Cap hit logs once and `return`s, ending the whole run's alerting (`alerts.py:332-340`) | STILL TRUE | IN |
| SM-08 | A merged duplicate is appended as a `"new"` event (`workflows/source_monitor/graph.py:301-307`) although ingestion returns the existing row on a merge (`workflows/ingestion/graph.py:461-505`) | STILL TRUE | IN |
| P4-LD-2 | `_parse_date` accepts only `date.fromisoformat` (`services/listing_diff.py:35-43`); a datetime-shaped value is "not stated" | STILL TRUE | IN |
| P4-LD-3 | `MONITORED_FIELDS = (deadline, funding_status, degree_level)` taken from the listing and diffed with no check against the page (`listing_diff.py:26,67-74`); only the name is grounded (`tools/extract_listing.py:141`) | STILL TRUE | IN |
| AL-03, AL-04 | SMTP mode and e-mail link | n/a | OUT: SMTP mode was settled in 010 (Gmail 587 STARTTLS); a link needs a frontend (feature 008) |

### Funding dropped

| Row | What the code does now | Result | Decision |
|---|---|---|---|
| P4-NZ-1 | `normalize_record` skips every key ending `_status` or `_confidence` (`services/normalize.py:36-38`), so `funding_status` is never normalised; the store step falls back to the classifier's guess (`workflows/ingestion/graph.py:517-519`) | STILL TRUE | IN |
| P4-NZ-2 | Explicit sidecar status honoured even when it contradicts the value (`normalize.py:52,62`) | STILL TRUE | IN (same function) |

### Closed and expired never set

| Row | What the code does now | Result | Decision |
|---|---|---|---|
| SM-01 | Close by absence needs `extraction_rules.listing_complete is True` (`source_monitor/graph.py:189-197`); a search finds that key only at `graph.py:191,193` (set nowhere); `_is_explicit_closed` reads `closing_status` that the extractor never emits (`graph.py:200-204`; `extract_listing.py` shape has no such field) | STILL TRUE | IN (closing signal from the official page; the per-source `listing_complete` flag is an operator decision, OQ-5) |
| SM-02 | `_expired_by_deadline` only lifts an existing `expired` (`graph.py:219-232`); `evaluate_fetch_outcome`/`evaluate_freshness` never return `expired` (`services/lifecycle.py:74-124`); `compute_lifecycle_status` can (`services/verification.py:41-42`) but runs only at ingestion | STILL TRUE | IN |
| LF-02 | `closed`/`reopened` cannot occur through monitoring, `expired` only for a record that arrives with a past deadline | STILL TRUE | IN (follows SM-01, SM-02) |
| V-10 | `expired` needs a deadline and discovered rows have none | STILL TRUE; production on 2026-12-04: 0 of 57 rows have a deadline | IN (depends on the confirmation step finding deadlines) |

### Ingestion backoff

| Row | What the code does now | Result | Decision |
|---|---|---|---|
| W-07 | `run_with_retry(..., sleep=lambda _delay: None)` (`workflows/ingestion/graph.py:127`): ingestion retries are immediate | STILL TRUE | IN |
| W-11 | HTTP backoff exists (`sources/retry_policy.py:14-16`: 3 tries, 2 s base, 8 s cap); ingestion has none | STILL TRUE | IN |
| B-19 | Same as W-11; the rest of the row (rate limit, backups, SSRF guard) is delivered by 010 or is Neon's | PARTLY (HTTP backoff yes; ingestion no; SSRF and rate limit fixed by 010) | IN for the ingestion part only |

### Evidence snippet

| Row | What the code does now | Result | Decision |
|---|---|---|---|
| audit table row `scholarship_fields` | `evidence_snippet` column exists (`models/scholarship.py:145`); a search of `app/` finds no writer (the only other hits are Q&A's own response field, `agents/research_qa/agent.py:64`, and `ScholarshipSource.evidence_snippet`, `models/source.py:208`, also never written) | STILL TRUE | IN |
| B-83 | No code opens the official page; `evidence_snippet` never written | STILL TRUE | IN |

### Official-page confirmation and "verified is a re-sighting"

| Row | What the code does now | Result | Decision |
|---|---|---|---|
| V-01 | No call passes `official_source_confirmed=True`: `agents/discovery/agent.py:177,247`; `source_monitor/graph.py:299,318`; `run_ingestion` default `False` (`ingestion/graph.py:699`) | STILL TRUE | IN |
| V-02 | Discovery and monitoring store `https://{source.domain}` as the official URL: `agents/discovery/agent.py:175`, `source_monitor/graph.py:297,316`, stored at `ingestion/graph.py:549` | STILL TRUE | IN |
| IG-02 | `official_source_confirmed` is `False` at every call site, so a record is stored `UNVERIFIED` (`ingestion/graph.py:557`) and "official beats unofficial" has no official side | STILL TRUE | IN |
| SM-03 | A matched open listing item is marked verified on re-sighting: `source_monitor/graph.py:327-329` calls `scholarship_repo.mark_confirmed_by_monitoring` (`data/repositories/scholarship_repo.py:91-106`), then `services/lifecycle.py:113-117` reads it | STILL TRUE | IN |
| P4-EL-1 | Only the name is grounded against the page (`tools/extract_listing.py:141`) | STILL TRUE | IN for the confirmation extraction (every stored fact grounded) and for the listing diff (P4-LD-3); the listing extractor itself is unchanged |
| P4-EL-2 | `clean_html_to_text` removes every tag and so every `href` (`extract_listing.py:99-106`); `detail_url` is in the model's output shape (`:61,79`) but invented or visible text, and ingestion never stores it (no `detail_url` in `ingestion/graph.py`). The deterministic rule engine does read hrefs (`tools/rule_extract.py:61-64,114`) but HEC's rule set is shipped disabled (`seed_sources.yaml:120-134`, `enabled: false`; Blueprint v1.10 §49) | STILL TRUE | IN (see "How the confirmation step finds a record's own page") |
| P4-EL-3 | The model sees `page_text[:20000]` while names are grounded against the full text (`extract_listing.py:112,124,141`) | STILL TRUE | IN for the confirmation page (truncation is recorded and blocks promotion); OUT for the listing extractor (OQ-6) |
| R-06 / W-07 / J-08 | `_index_node` needs `raw_html` (`ingestion/graph.py:650-659`); `_ingest_candidates` and `_detect_changes` call `run_ingestion` without it (`agents/discovery/agent.py:172-178`; `source_monitor/graph.py:294-300,313-320`) | STILL TRUE | IN |

### Other facts the design depends on

| Fact (file:line) | Consequence |
|---|---|
| `official_scholarship_url` is `NOT NULL` (`models/scholarship.py:96`); `url_match` dedups by it (`workflows/url_match/graph.py:88`, `scholarship_repo.get_by_official_url`) | The homepage value cannot be nulled; confirmation writes the found page into a new table and replaces the column only on promotion (decision 2) |
| `verification_status` is `Enum(..., native_enum=False)` (`models/scholarship.py:113-117`); the creating migration is `603848a52d5b` line 66 | Stored as VARCHAR sized for the longest name (`CONFLICTING`, 11); `LISTED` (6) fits; no DDL for the enum, only data (verified by read-only SQL 4 in research.md) |
| `DiscoveryResultItem.verification_status` is typed with `models.source.VerificationStatus` (`schemas/discovery.py:21`) but is filled from the scholarship's enum (`agents/discovery/agent.py:191`); cached refs read the provenance row (`sources/connectors/official_fetch.py:289,357`) | A `listed` value would fail response validation; the schema is retyped to the scholarship enum (story 1) |
| Q&A takes no database session and no record (`api/qa.py:19-26` -> `answer_question`, `agents/research_qa/agent.py:44-50`) | Q&A cannot cap confidence by record status today; the route is changed (story 1) |
| `extract_requirements` already returns `deadline` (ISO or null), requirements, `funding_details` and labels its own `confidence` (`tools/extract_requirements.py:24`, T-07) | Reused for confirmation, with two optional additions (evidence, deadline kind) and a deterministic check that overrides the model's own labels |
| `embed_texts` makes one provider request per call regardless of list length (`core/llm.py:85-97`) | One embedding request per indexed page (estimate; batch limits are not assumed away, see research R-12) |
| 003's `backoff_minutes` (`services/cadence.py:82-86`) and `classify_pending` drain (`services/classify_backfill.py`, called from `scheduling/scheduler.py:67-78`) | Pattern reused for per-record back-off and for the scheduler step |
| `scholarship_sources` and `funding_details` constraints: `funding_details.scholarship_id` is unique (`models/funding.py:15`); `scholarship_sources` has no unique constraint | The duplicate merge must merge funding rows, and may re-point provenance rows freely |

## Constitution Check

| Principle | Assessment |
|---|---|
| I. No fabrication | Pass, and strengthened. A fact is stored as known only if its evidence quote is found verbatim in the fetched page text (`tools/ground_check.py`, threshold 1.0); the model's own `confidence` labels no longer decide anything (T-07). No country, deadline or funding is guessed; unknown stays unknown with the raw value kept. |
| II. Deterministic hard-constraint matching | Pass. Matching verdict logic is not changed. A record's status is added to the verdict as information (`unverified_criteria`); a `listed` record never gets a Verified label. |
| III. Human approval before live submission | Not touched. |
| IV. Registry-approved sources only | Pass. A detail page is fetched only if its host equals the source's registered host and its path is inside the source's `allowed_path_prefixes`, through `safe_get`. A link that leaves the domain is not followed; the record stays `listed`. Merging duplicates and the conflict policy are deterministic code. |
| V. Spec-driven, tests and evals gated in CI | Pass. Spec approved, this plan, tasks next; one new scored eval (`record_trust`, threshold 1.0); entry-point map in the spec. |
| Architecture constraints | Pass. No sixth agent, no stack change, no new dependency. The confirmation step is a deterministic workflow beside monitoring, not an agent. |

**Post-design re-check**: unchanged. The confirmation step, its state table and the evidence policy are cross-cutting with lasting consequences, so they meet the ADR test (see "Architecture decision record").

## Design by story

### Story 1 and 2: `listed`, reclassification, consumers (P1)

1. **Enum.** Add `LISTED = "listed"` to `VerificationStatus` (`models/scholarship.py:43-46`). The column is a non-native enum stored as VARCHAR (SQLAlchemy stores the member **name**: `LISTED`). **Production check SQL 4 (2026-12-04): `verification_status` is VARCHAR(11), `lifecycle_status` is VARCHAR(18), and `scholarships` has 0 CHECK constraints, so the migration changes data only; no column DDL.**
2. **Reclassification migration** (the only non-additive step; data only; runs as the owner; the role script is re-run after it). Production on 2026-12-04 (SQL 4): (verification, lifecycle) = (VERIFIED, VERIFIED) 44, (VERIFIED, UPDATED) 12, (UNVERIFIED, NEWLY_DISCOVERED) 1; 57 rows. In the 004 revision: (a) create `verification_reclassification` and copy `(scholarship_id, previous_verification_status, previous_lifecycle_status)` for every row whose status or lifecycle is `VERIFIED` (56 rows); (b) set `verification_status = 'LISTED'` where it is `VERIFIED` (56 rows); (c) set `lifecycle_status = 'UNVERIFIED'` where it is `VERIFIED` (the 44 rows), so lifecycle and status do not contradict (FR-VERIFY-7; `services/lifecycle.py:113-117`); (d) **the 12 (VERIFIED, UPDATED) rows keep lifecycle `updated`; only their status becomes `listed`.** Why: `updated` records that a monitored field changed on a re-sighting (ADR-0009 decision 4) and says nothing about verification, so (LISTED, UPDATED) does not contradict ADR-0013; no rule in `lifecycle.py` leaves `updated` on a sighting (`_EXITS_ON_OPEN_SIGHTING`, `:36-40`, does not include it), so nothing would repair it later, and resetting it would erase the change signal. After promotion, `promote_to_verified` moves lifecycle `unverified` or `newly_discovered` to `verified` and leaves `updated` as it is (ADR-0009 decision 4: `updated` wins over the verified exit). Resulting pairs after the migration: (LISTED, UNVERIFIED) 44, (LISTED, UPDATED) 12, (UNVERIFIED, NEWLY_DISCOVERED) 1, which the migration test uses as its fixture, input and expected output. (e) In the same revision, before any other change, copy every non-null `scholarships.country` value verbatim to a `scholarship_fields` row `country_raw` (decision R-4), idempotent per (scholarship_id, key); the `scholarships.country` column itself is left as it is for pre-004 rows. (f) Idempotent: every UPDATE selects by the old value and the copies use `ON CONFLICT DO NOTHING`; a second run changes nothing. `CONFLICTING` rows are not touched. **Rollback**: `alembic downgrade -1` restores `verification_status` and `lifecycle_status` from the side table, then drops it; a record promoted to `verified` before the downgrade is left as is (its row is not in the side table), which is the safe direction.
3. **`mark_confirmed_by_monitoring`** (`scholarship_repo.py:91-106`): same name and call site (`source_monitor/graph.py:328`), now sets `LISTED` where the status is `UNVERIFIED` (ADR-0013 decision 5); it never touches `CONFLICTING`, `LISTED` or `VERIFIED`. Docstring and the ADR-0009 reference are updated. `lifecycle.py` needs no rule change: `confirmed` stays `verification_status == VERIFIED` (`:113`), so a re-sighted `listed` record exits to lifecycle `unverified` (rule 6/6b), which agrees with ADR-0013.
4. **Setting `verified`** happens in one place only: the confirmation step (story 2 of the design list below). `scholarship_repo.promote_to_verified(db, id, ...)` is the single writer and re-checks FR-VERIFY-1 inside the function from stored data (deadline state, grounded eligibility count, official-page flag), so no caller can promote without the evidence.
5. **ADR-0009 lifecycle mapping.** ADR-0009 decisions 1 and 2 and its consequence at line 36 ("any approved registry source listing a record open verifies it") are superseded by ADR-0013 and ADR-0017. **A dated amendment section was appended to ADR-0009 on 2026-12-04** (original text unchanged): re-sighting sets `listed`, the 6b exit lands on `unverified`, and lifecycle `verified` requires `verification_status = verified`.
6. **Consumers that must treat `listed` as not verified** (every one gets a test starting at its route, per the spec's entry-point map):

| Consumer | file:line today | Change |
|---|---|---|
| Q&A | `api/qa.py:19-26` passes no record; `agents/research_qa/agent.py:44-50` labels `VERIFIED` when the answer is grounded in chunks | Route loads the record and passes its status; for a status other than `verified` the label is capped at `INFERRED` (and `UNKNOWN` when nothing is grounded). `QaAnswer` gains `record_status` |
| Matching verdict | `services/matching.py:35-58` builds `unverified_criteria` from the verdict | When the record is not `verified`, every criterion decided from a stored field of that record is added to `unverified_criteria`; hard-constraint outcomes themselves are unchanged (Principle II). `MatchVerdict` gains `record_status` |
| Alerts | `services/alerts.py:294` writes `change_summary` | `change_summary` gains `verification_status` |
| Rankings | `services/ranking.py:25-30` sorts on verdict and strength only | Unchanged order (deterministic formula); the status travels on the verdict |
| Coverage | `services/coverage.py:193`; `scholarship_repo.py:109-119` counts `VERIFIED` and not closed/expired | Count stays; add `count_listed_opportunities`; `CoverageSummary` gains `listed_opportunities_count` (never merged) |
| Readiness (RD-02) | `services/readiness.py:164-165` treats a requirement as verified when `item.confidence == "verified"`; built at `:257` | When the record is not `verified`, the input confidence is forced to non-verified so the label is `needs_official_verification` |
| Discovery results | `schemas/discovery.py:21,37-38`; `agents/discovery/agent.py:191,229`; `official_fetch.py:289,357` | `DiscoveryResultItem.verification_status` is retyped to the scholarship enum; cached refs read the scholarship's own status (today they read the provenance row, which is always `unverified`) |
| Scholarship read | `api/scholarships.py:20-34`, `schemas/scholarship.py` | Status already returned; now also `deadline_state` and `evidence` (api-delta.md) |
| Ingestion conflict weighting | `ingestion/graph.py:205-206,426` use `== VERIFIED` as "is official" | Unchanged on purpose (only a truly verified record counts as official) |

7. **URL extraction (FR-VERIFY-8).** The record `POST /scholarships/match-url` stores is already `UNVERIFIED` (`url_match/graph.py:103`); the self-label is on the requirement rows (`confidence="verified"` copied from the model, `graph.py:105-115`; T-07; audit RD-02/B-79). Fix: the persist node runs the same deterministic grounding as the confirmation step and overrides each requirement's `confidence` (`verified` only if its evidence quote is found verbatim in the fetched page, else `inferred`; `value_status` becomes `unknown` if no evidence). This also feeds the evidence column (story 3). The record's own status stays `unverified` until confirmed.

### Story 1: the confirmation step

**Names (manager approval needed).** Following the repo convention of operator CLIs as `python -m app.services.<name>` (`app.services.operator`, `app.services.source_rules`), not a new `app/cli` package: scheduler step `drain_record_confirmation` in `app/services/record_confirmation.py`, called after `_drain_classify_queue` inside `_run_scheduled_monitor` (`scheduling/scheduler.py:67-78`; same pattern, runs even when the run failed, never raises); operator CLI `python -m app.services.record_confirmation` with subcommands `status` (read-only), `dry-run` (HTTP only, finds links and reports counts, no LLM, no writes) and `run --limit N` (same code path as the scheduler step, honours the gate). If the manager prefers `app.cli.confirm_records`, only the module path changes.

**How the step finds each record's own official page (P4-EL-2, V-02).**

- *What is stored today for listing-created records:* `official_scholarship_url` = `https://{source.domain}`, the source homepage (V-02; `agents/discovery/agent.py:175`, `source_monitor/graph.py:297,316`, `ingestion/graph.py:549`). The extracted `detail_url` is never stored. **SQL 1 (2026-12-04): 57 scholarships, 2 distinct `official_scholarship_url` values, 57 of 57 are bare host URLs, so every record needs its page found by R-05.**
- *Where a link can come from:* not the LLM (hrefs stripped, `extract_listing.py:99-106`, so any URL it returns is invented or visible text) and not HEC's rule set (disabled in production). Design: the step re-fetches the **listing page of the record's source once** (`resolve_fetch_target(source).url`, through `safe_get`, registry-gated), parses it with `bs4` and collects `<a href>` anchors. For a record, the candidate anchors are those whose **text, or the text of the nearest enclosing card or list item (at most three parent levels up; HEC's anchor text is a generic "read more", `seed_sources.yaml:127-132`), whitespace- and case-normalised, contains the record's stored name verbatim** (research R-05). The href is resolved with `urljoin` against the listing URL. It is accepted only if: scheme https or http, host equals the source's registered host (after the same `www.` normalisation as story 5), path inside the source's `allowed_path_prefixes` (when set), and it differs from the listing URL itself. Exactly one distinct accepted URL for the record is "found"; zero or more than one distinct URL is "not found" (never pick one).
- *When no page is found:* `record_confirmation.state = 'not_found'`, reason class `no_detail_link` or `ambiguous_link` or `off_domain_link`; the record stays `listed`; nothing is guessed, no LLM request, no `last_verified_at` change; the step retries after a back-off (decision 7) in case the listing changed. Research R-05 states the expected outcome per source and `dry-run` prints the real one before any LLM request is spent.
- *Where the found URL is stored:* `record_confirmation.official_page_url` always; `scholarships.official_scholarship_url` is replaced by it **only on promotion to `verified`** (OQ-2, approved 2026-12-04), so a record that never resolves keeps the homepage as before.

**Per-record state** (`record_confirmation`, one row per scholarship, data-model.md): `state` (`pending`, `not_found`, `fetch_failed`, `deferred`, `extracted`, `not_qualified`, `promoted`), `official_page_url`, `attempts`, `backoff_level`, `next_attempt_at`, `last_reason` (a reason class, never page text or provider text), `page_fingerprint`, `truncated`, `deadline_kind`, `eligibility_grounded_count`, `confirmed_at`. Rows are created lazily for every `listed` record the first time the step runs (a `listed` record without a row is `pending`); selection is `next_attempt_at <= now` oldest first, at most `CONFIRM_BATCH` (default 10) per tick.

**Deadline state (FR-VERIFY-1).** Three states, stored on the record so they can be read and tested:
- *known date*: `scholarships.deadline` (existing Date column) set, plus a `scholarship_fields` row `deadline` (`value_status=known`, evidence snippet = the quote);
- *explicit non-date state*: a `scholarship_fields` row `deadline_state` with `value` in {`rolling`, `not_applicable`} and `value_status` `known` or `not_applicable`, its evidence snippet being the verbatim sentence ("applications accepted all year" and similar) re-found in the page; `scholarships.deadline` stays NULL;
- *unknown*: no `deadline` and no `deadline_state` row with a grounded quote. Does not qualify.
The extractor prompt (`tools/extract_requirements.py`, shared with `url_match`) gets two optional keys, `deadline_kind` (`date`, `rolling`, `not_applicable`, or null) and `deadline_evidence` (the verbatim sentence); both optional, so the current output stays valid. A date is accepted only if the evidence quote is found in the page text and a date parsed deterministically from the quote equals the model's ISO date (P4-LD-2: the parser accepts a date or a datetime string, and day-month-year text forms in English; anything else is unknown).

**"Grounded eligibility" (FR-VERIFY-1).** A requirement counts only if (a) its category is `eligibility`, `academic`, `gpa`, `language`, `test`, `age`, `experience`, `nationality` or `research` (not `other`), (b) `value_status` is `known`, and (c) its `evidence` quote passes the existing `ground_check(quote, [page_text], threshold=1.0)` (`tools/ground_check.py`, the same check that grounds listing names, `extract_listing.py:141`) **and** the requirement's value text appears inside that quote. The model's own `confidence="verified"` is ignored (T-07). `eligibility_grounded_count >= 1` is the bar; the count is stored.

**Promotion (`promote_to_verified`).** All of: the page was fetched from a registry-approved source (the link rules above); extraction succeeded and was not truncated (`page_text` shorter than the model input limit, else `truncated=true`, `not_qualified`, reason `page_truncated`: P4-EL-3, nothing silently cut); deadline is a known date or an explicit non-date state with a grounded quote; `eligibility_grounded_count >= 1`; the record is not `conflicting`. Otherwise the record stays `listed`, the facts that did ground are still stored with their evidence (they are better than nothing and labelled), and `state='not_qualified'` with the first missing condition as reason.

**Gate, budget and drain.** The step runs inside `llm_priority(Priority.BACKFILL)` (003 `core/llm_gate.py`); one `generate` request per record with a found page, one `embed` request for indexing it. Per-day ceiling is the backfill share (6, `core/config.py:79`) and the ladder floor; when the gate refuses (`LlmBudgetDeferred`/`LlmTemporarilyUnavailable`), the record gets `state='deferred'` with `next_attempt_at` at the gate's retry time and the loop stops untouched (the `classify_backfill` rule: stop on refusal, no attempt counted). A provider failure is recorded as 003's outcomes (`provider_quota`, `provider_error`, `provider_parse`), counts an attempt, stops on quota/outage and continues on a parse failure. A fetch failure sets `fetch_failed` with the back-off and never touches source health (fetched through the same safe fetch; the registry source's health is not written by this step).

**Failure = record unchanged (FR-VERIFY-11).** The step writes the record only inside `promote_to_verified` or `store_confirmed_facts`, after extraction and grounding succeeded; any exception rolls back and leaves the record, `last_verified_at` and the lifecycle untouched (010 FR-RECOV rollback pattern, `safe_rollback`). A failure never closes, expires or empties a record (spec FR-DATA-3).

**What a successful extraction stores** (even when not promoted): grounded requirements replace the record's requirement rows of the same keys only where the stored value is unknown or came from the listing (never overwrite a known value with an unknown one); `funding_details`; `official_application_url` if grounded; `last_verified_at = now`; `closing_status` only from the closed rule below; and the evidence snippets (story 3).

### Story 3: evidence snippet (FR-VERIFY-9)

- The extractor shape gains an optional `evidence` string on each requirement and on `funding_details` and the deadline keys above. After extraction a deterministic function `ground_facts(page_text, extracted)` (new, `services/fact_grounding.py`) keeps a fact as `known` only if its quote passes `ground_check` at 1.0, stores the quote (trimmed to 300 characters, with ellipsis marks, never invented), and downgrades the fact to `unknown` otherwise.
- Written to `scholarship_fields.evidence_snippet` (`models/scholarship.py:145`, exists, never written today) for `deadline`, `deadline_state`, `funding_status`, `degree_level`, `country`; to new nullable `requirements.evidence_snippet` and `funding_details.evidence_snippet` columns for those rows; the source reference is the existing `scholarship_fields.source_id` and the record's `official_page_url`.
- The same function runs in the `url_match` persist node (FR-VERIFY-8) so URL-matched records get snippets too. Nothing else about `url_match` changes.
- Read side: `GET /scholarships/{id}` returns `evidence` per fact (api-delta.md).

### Story 6: conflict policy actually running (FR-VERIFY-10, S-09)

Today it runs only when dedup returns `merge_with_existing` **and** a field snapshot exists (`ingestion/graph.py:263-270`), and never on the monitoring update path (`:257-260`, `:344-345`, a deliberate ADR-0006 choice). Design, without changing the policy function (`services/conflict_resolution.py`):
1. **Ingestion path:** the merge branch (`ingestion/graph.py:461-505`) builds the snapshot itself from the matched row (`_db_backed_existing` already reads it at `:237`; the missing piece is passing the snapshot when the caller supplies none), so a deterministic-key match always compares fields. This follows from the duplicate-key fix in story 6 (below): once dedup matches listing candidates, the merge branch is reached.
2. **Confirmation path:** the official page is the `official` side for the first time: confirmed values are fed to the policy as `official` against the stored listing values (`recent`, `reliability` from `source_registry`), so an official value beats the listing value and a disagreement between two equal-rank sources becomes `conflicting` (policy output), recorded as a `scholarship_fields` row (existing shape, `ingestion/graph.py:483-499`).
3. **Monitoring path:** ADR-0006's rule stays (a listing value may update a listing-derived field), with one exception: a field whose stored value came from an official-page confirmation (a `scholarship_fields.confidence = verified` row with an evidence snippet) is not overwritten by a listing value; the disagreement goes through the policy instead. No LLM decides any conflict.

### Story 3: country, funding, closed/expired, duplicates

- **Country (FR-DATA-1, decision R-4, 2026-12-04)** (new `services/country.py` + `data/reference/countries.py`). `scholarships.country` means the **host / study country**; eligible nationalities are `requirements` rows with category `nationality`, never `country`. (1) **Prompts**: `tools/extract_listing.py:56` and `tools/extract_requirements.py:18` define `country` as the host / study country and tell the model to put eligible nationalities in `requirements`; tests pin the prompt text of both (a fake provider records it). (2) **Legacy values** (all 57 pre-004 rows, SQL 5: NULL 23, "Pakistan" 17, "Afghanistan" 2, and one each of Azerbaijan, China, France, Hungary, Bangladesh, usa, USA, "Pakistan, UK", "Pakistan, Sri Lanka", "China, Pakistan", "Pakistan, Bangladesh", "USA, Pakistan", "OIC Least Developed Countries", "Commonwealth countries", "Central Asia"): meaning unknown. The migration copies each non-null value verbatim to a `scholarship_fields` row `country_raw` (`value_status = unknown`, reason "meaning not confirmed: pre-004 prompt did not define country") before anything else, and **does not map** them into the host-country list. No legacy value is lost. (3) **New values** (listing extraction, `url_match`, confirmation): split on commas; each part is mapped case-insensitively through an ISO 3166-1 alpha-2 table in code (`lookup_alias()`; its first entries cover every value above: PK, AF, AZ, CN, FR, HU, BD, US with aliases USA and US, GB with alias UK, LK; "usa" and "USA" are one code); the list is stored as a `scholarship_fields` row `countries` (`value_status = known` only when grounded by the confirmation step, `inferred` when it comes from a listing); `scholarships.country` is set only when exactly one code results, else NULL. (4) **Group or region names** ("Commonwealth countries", "OIC Least Developed Countries", "Central Asia") stay raw text in a `scholarship_fields` row `country_groups` with `value_status = conditional`, are never expanded into member countries, and never reach `countries` or the column (that is feature 005's alias work; the table is public so 005 can reuse it for alias matching). (5) A part that is neither a country alias nor a group is kept raw in `country_groups` with `value_status = unknown`. No LLM. Applied in `_store_node` (`ingestion/graph.py:520`), `url_match/graph.py:96`, `classify_backfill.py:63-64` and the confirmation store. Re-deriving the host country of legacy rows happens only through the confirmation step (out of scope otherwise); the legacy `scholarships.country` column is not changed by the migration.
- **Funding kept (FR-DATA-2)** (`services/normalize.py:36-38,52,62`): the sidecar skip applies only to keys that are the sidecar of another present key (`funding_status` is a field; `funding_status_status` would be its sidecar), and a contradictory explicit sidecar (value empty with status `known`, value set with status `unknown`) is ignored in favour of the value rule ("absent is always unknown"). Test: the sample record of P4-NZ-1 keeps `funding_status`. The store step then uses the normalised value before the classifier fallback (`ingestion/graph.py:517-519`), so the page's stated funding is stored and the spurious "funding changed" event no longer arises.
- **Expired (FR-DATA-3, SM-02, LF-02, V-10)**: a deterministic `expire_by_deadline` sweep in the monitor tick (`workflows/source_monitor/graph.py`, beside the stale sweep) uses the existing `compute_lifecycle_status` rule (`services/verification.py:41-42`): `deadline < today` and lifecycle in a non-terminal state gives `expired`; it never runs from a fetch failure; it reuses `_write_lifecycle` (`graph.py:207-212`). It acts on records that have a deadline, which today is none; the confirmation step is what supplies them (V-10).
- **Closed (FR-DATA-3, SM-01)**: two signals only, both explicit. (a) The confirmation extraction's optional `closing_evidence` (a verbatim sentence such as "applications are closed") grounded by `ground_check`: sets `closing_status='closed'` and the existing lifecycle rule closes the record (`lifecycle.py:108-109`). (b) The existing 002 D2 absence gate stays as is (`graph.py:189-197`); setting `listing_complete` for a source is an operator decision, recommended **not** in 004 (OQ-5). A fetch or provider failure never closes (`lifecycle.py:96-105`).
- **Duplicates prevented (FR-DATA-4, S-04)**: the deterministic dedup key (`services/dedup.py:73`, "all three parts non-empty") never matches listing candidates, and lookup is exact normalised name only (`scholarship_repo.py:44-54`). Change: (1) the name key is normalised harder (casefold, diacritics, punctuation, whitespace) in one shared function used by `find_by_name`, the monitor's `_normalized_name` (`graph.py:170-172`) and dedup; (2) when `university` and `intake` are absent the key is `(normalised name, normalised provider)` if both are present, else normalised name alone within the same source; (3) a vector near-duplicate result `flag_for_review`, which nothing reads, now writes a `scholarship_fields` row `_possible_duplicate_of` on the stored record (never merges by similarity, never guesses; operator review stays a later feature, OQ-7). Also SM-08: ingestion returns `created: bool` in its state; the monitor emits a `"new"` event only when it is true (`graph.py:301-307`).
- **Existing duplicates merged**: operator CLI `python -m app.services.merge_duplicates` (`dry-run` default, `--apply`). Groups = same normalised key (same rule as above). Survivor = the record with the most known values, tie broken by the oldest `retrieved_at`, then smallest id. In one transaction per group: `requirements` and `scholarship_fields` rows move to the survivor unless the survivor already has that key with a known value (then the loser's row is dropped; a survivor unknown value is replaced by the loser's known value); `funding_details` (unique per scholarship, `models/funding.py:15`) keeps the survivor's if known, else adopts the loser's; `scholarship_sources` (`models/source.py:192`) re-pointed; `matches`, `alerts` (`models/alert.py:24`) and `applications` (`models/application.py:57`) re-pointed (history kept; no unique constraint blocks it); `classify_pending` and `record_confirmation` of the loser deleted (the survivor's own rows stand); the loser row is deleted and a row is written to `scholarship_merges(loser_id, survivor_id, merged_at, qdrant_repointed=false)`. After commit, the Qdrant points of the loser are re-pointed with `set_payload(scholarship_id=survivor)` by filter (no embeddings, no LLM) and the row flagged `qdrant_repointed=true`; a failure leaves it false and the next run repairs it (idempotent). **SQL 2 (2026-12-04): 0 duplicate groups by normalised name, so the command is a reported no-op today; it is kept (dry-run default) for future data and because its tests must cover every dependent table. SQL 6 (2026-12-04): matches 0, alerts 0, applications 0, scholarship_sources 57, scholarship_fields 124, requirements 0, classify_pending 0, so in production no user data depends on any record and the merge risk today is low.** FR-DATA-4 is therefore prevention plus this command.
- **No country conversion command (R-4).** The earlier `normalize_countries` command is dropped: legacy values are copied to `country_raw` by the migration and are not mapped, so there is nothing to convert; new values are mapped at storage.

### Story 6: alert gaps (FR-DATA-6)

All seven are IN; the first six are small, the seventh needs a decision.
- **AL-06**: add nullable `matches.profile_fingerprint` (hash of the matching-relevant profile fields, computed in `match_scholarship`, `services/matching.py`). `decide_alert` (`alerts.py:208-219`) compares to the prior only if the fingerprints are equal; if they differ the new match is the new baseline and no `eligibility_changed` alert is sent. A prior with a NULL fingerprint (rows before 004) is treated as different once.
- **AL-07**: a new-record alert also fires when the verdict is `unknown_requires_verification` and the **only** unknown hard criterion is the deadline and no criterion failed (the BR-06 case); the alert carries `record_status` and a `deadline_unknown` flag. Recommended; a product decision for the manager (OQ-3). Without it, listing-only records (all of them today) never alert.
- **AL-11**: the alert path calls a `match_scholarship(..., persist=False)` variant that evaluates hard constraints without inserting a `matches` row when no alert follows, and skips the soft-preference LLM call unless a hard-constraint result is favourable; the row is written only for a sent alert (`alerts.py:286-292` already re-reads the latest match, so the write moves just before alert creation).
- **AL-13**: when the cap is hit, `process_changes` stops as today but records `monitoring_runs.alerts_dropped` (new integer, default 0) with the number of owner x event pairs not processed, logged once with the count; a retry queue is not built (OQ-4).
- **SM-08**: above. **P4-LD-2**: `listing_diff._parse_date` accepts `date.fromisoformat` of the first 10 characters of an ISO date or datetime (`2026-01-05T00:00:00Z`) and nothing else. **P4-LD-3**: `diff_listing_fields` (`listing_diff.py:67-74`) takes the page text; a monitored field change is reported (and alerted) only when the new value is re-found in the page by the same deterministic date/enum check, else the field is ignored for events and logged; a listing value that is not grounded never overwrites a stored one.

### Story 6: ingestion backoff (FR-DATA-5; W-07, W-11, B-19)

Two separate gaps, one existing pattern reused:
- *Within a run:* `run_ingestion` gets a `retry_sleep` parameter (default `None` = today's no-wait behaviour for the user-facing `POST /discovery` request thread); the scheduler-run callers (monitor, confirmation) pass `time.sleep` so `run_with_retry` (`sources/retry_policy.py`: 3 tries, 2 s, cap 8 s) really waits (`ingestion/graph.py:127`). A test pins both: the user-facing path never sleeps, the scheduled path calls the injected sleep with the policy delays.
- *Across runs:* a record whose ingestion failed is retried at the source's next due check (003 cadence, `services/cadence.py`) and a persistently unextractable page already backs off through `source_check_state` (`backoff_level`, `next_attempt_at`); the confirmation step reuses `cadence.backoff_minutes` (`:82-86`) on `record_confirmation.backoff_level`, with base `CONFIRM_BACKOFF_BASE_MINUTES` (default 60, the same value as 003's `UNEXTRACTABLE_BACKOFF_BASE_MINUTES`) and cap `CONFIRM_BACKOFF_CAP_MINUTES` (default 1440), research R-09. No new back-off algorithm.

### Story 4: index (FR-INDEX-1..5)

- **Replace on re-ingest (FR-INDEX-2)** in `data/vectors/qdrant_client.py:76-91` and `rag/embed.py:20-37`: each ingest gets a `generation` token (uuid4 string) written in every chunk payload together with `ingested_at`. Order: (1) embed, (2) upsert all new points with the new generation (random point ids, as today), (3) only if (2) returned without error, `client.delete` with the filter `scholarship_id == X AND source_url == U AND generation != <new>`. A failure at (1) or (2) deletes nothing, so the page keeps its old chunks; a failure at (3) leaves old and new chunks briefly side by side (harmless, retrieval returns both), is logged, and is repaired by the next ingest or by the maintenance command. This handles a page that shrinks (fewer chunks), which deterministic ids alone would not. `search_chunks` is unchanged.
- **Payload indexes**: `ensure_collection` (`qdrant_client.py:55-73`) already self-heals a `scholarship_id` keyword index; it gains the same for `source_url` and `generation` (the delete filter uses them). No index on `country`, `degree_level`, `section_type` yet (nothing in 004 filters on them; 005 may add them with the same self-heal pattern).
- **Payload metadata (FR-INDEX-3)**: `ingest_document` takes the record's `degree_level` and `country` (`scholarships.country`: the single host-country code, or null) from the stored scholarship and a deterministic `section_type` per chunk from a keyword table in `rag/chunk.py` (`eligibility`, `funding`, `dates`, `application`, `about`, `other`; first match wins on the chunk text; no LLM; the table is in research R-11). Callers: `url_match` (`graph.py:128`), the confirmation step.
- **Discovered records (FR-INDEX-1)**: indexing a record means indexing **its own official page**, never the listing page (a listing page indexed under each record would put other records' text behind every Q&A answer). So discovered records are indexed by the confirmation step right after its page extraction succeeds, under the backfill class (one embed request). A record whose page cannot be found stays unindexed and Q&A answers Unknown for it, honestly. This is spec deviation D-2 (manager-approved 2026-12-04): a record is indexed when the confirmation step finds and fetches its own page, not when discovery finishes; a record whose page is never found is not indexed. `_index_node` (`ingestion/graph.py:650-659`) stays for callers that do pass `raw_html` and stops swallowing every exception silently (it logs the exception type).
- **FR-INDEX-4 decision: no re-embedding; a one-off no-cost maintenance command plus replace-on-next-ingest.** `python -m app.services.reindex_chunks` (`dry-run` default): (a) per `(scholarship_id, source_url)` keep the points of the newest `retrieved_at` and delete the older ones (the BR-04 pile-up already in the collection); (b) `set_payload` on the remaining points to add `degree_level`, `country` (from Postgres) and `section_type` (from the stored chunk text), plus a `generation` equal to a fresh token. It reads and writes payloads only: **0 embedding and 0 generation requests, no re-fetch**. Why this and not "replace on next ingest only": the pile-up and the missing metadata exist today and would stay until a page happens to be re-ingested (`url_match` pages are ingested once per URL a student submits); why not a full re-embed: it costs one embedding request per page and changes nothing the payload update does not. Every page the confirmation step ingests gets the new shape through the normal path.
- **Embedding provider and size unchanged (FR-INDEX-5)**: `core/config.py:71`, `core/llm.py:22`; vectors stay 768-dim, so the collection is not recreated.

### Story 5: `www.` de-duplication (FR-SRC-1, FR-SRC-2)

- One shared helper `normalize_host(netloc)` (lowercase, strip user-info and port, strip one leading `www.`) is used everywhere a host is compared: `tools/detect_candidate_links.py:94-98`, `source_repo.record_or_bump_candidate_source` (`:572,577-579`), `get_source_by_domain` callers, and `known_domains` built in `official_fetch.py:376` (apply the helper to each registry domain, which keep their `www.`). Stored `candidate_sources.url` stays as seen (the operator sees the real link); only comparison is normalised. After this, a `www.` link is bumped on the second sighting (P4-SR-4's 1, 1, 1 becomes 1, 0, 0 new rows) and a link back to a registered `www.` source (HEC, EACEA) is not proposed as a new candidate.
- **Sub-domain rule (P4-DL-2)**: a link whose normalised host is the page's own host **or a sub-domain of it** (`host.endswith("." + own)`) is not a different site, in `find_candidate_links` (`:143-144`); the denylist already uses the same `endswith` form (`:150`). A link to a *parent* domain or a sibling sub-domain stays a candidate.
- **Existing duplicate candidates**: SQL 3 (2026-12-04): 0 pending `www.` duplicate groups, so a merge command has nothing to do; **`merge_candidates` is dropped** (the manager accepted either; dropped because a CLI, its tests and runbook text would cost more than the data warrants). The helper fix prevents new duplicates.

### Deploy automation (R-3)

`scripts/deploy/vm_deploy.sh` (bash, runs **on the VM**) and `scripts/deploy/deploy.ps1` (PowerShell 7, the owner's machine). The scripts perform runbook §16's procedure (numbered below) and change none of it; a new runbook §18 "Deploy 004" documents the same steps plus the one-command form.

`vm_deploy.sh`: `set -euo pipefail`; a `step N "name"` wrapper prints `[N/10] name ... PASS` or `FAIL (reason class)` and on the first FAIL prints the rollback command (§16 "Rollback": restore `.env.pre-004`, retag `:pre-004` to `:latest`, recreate containers in the §10 step 3 order) and exits non-zero without running a later step. It reads the owner direct URL from stdin once (`read -r`, never an argument, never echoed, never exported to a child that logs) and exposes it as the `MIGRATION_DATABASE_URL` environment variable only for the throwaway migration container (§15 step 3 pattern) and as `PG*` variables (parsed with `python3 -c` from the URL) for the role-script `psql`, so no URL appears in a process list. Steps:

| # | Step | Mirrors |
|---|---|---|
| 1 | Pre-flight: `git fetch`, `git switch main`, `git pull --ff-only`; print `git branch --show-current` (must be `main`) and `git log -1 --oneline` | §16 pre-flight 1 |
| 2 | Back up: `cp .env .env.pre-004`, mode 600; tag the running image `localhost/scholarship-ai-assistant_backend:pre-004` before the build | pre-flight 2 |
| 3 | `alembic current` over the owner URL in a throwaway container of the **old** image must print `b4e7a91c3d52`; anything else stops | pre-flight 3 |
| 4 | Build, do not swap: `sudo /usr/local/bin/podman-compose -f docker-compose.podman.yml build backend` | roll-out 1 |
| 5 | Migrate as the owner: `sudo --preserve-env=MIGRATION_DATABASE_URL podman run --rm --env-file .env -e MIGRATION_DATABASE_URL <new image> uv run alembic upgrade head` | roll-out 2, §15 step 3 |
| 6 | `alembic current` must print the 004 revision `(head)` | roll-out 2 |
| 7 | Re-run `backend/scripts/db/create_app_role.sql` with `-v migration_role=neondb_owner -v skip_password=1`; check the printed flags and `scholarship_app` privileges on the new tables | roll-out 3, §14 |
| 8 | Recreate containers: stop and remove Caddy, then the backend, then `sudo /usr/local/bin/podman-compose -f docker-compose.podman.yml up -d` **without `--build`**; never `down -v` (the script contains no such command and a test asserts it) | roll-out 4, §10 step 3 |
| 9 | Wait for `curl -fsS http://127.0.0.1:8000/health` to return ok (bounded retries) | roll-out 4 |
| 10 | Start-up log check: `sudo podman logs scholarship-ai-assistant_backend_1` contains `scheduler configuration` and does not contain `owner-level rights` | roll-out 5 |

`deploy.ps1` (owner's machine): reads the owner direct URL with `Read-Host -MaskInput` **on its own line** (a script file, so the paste problem of runbook §12 cannot occur), shows only its length, and sends `export` of what the VM script needs followed by `vm_deploy.sh` over `ssh` stdin exactly like the runbook §16 pattern (the secret is in the pipe, never in an argument, never echoed); then reads `OPERATOR_TOKEN`, `CHECK_ACCOUNT_*`, `APP_DATABASE_URL` the same way and runs `post_deploy_check.py` with them as environment variables; at the end prints one PASS/FAIL line per step and the two MANUAL checks. It clears the variables and the PSReadLine entry when done.

**Tests**: (1) `shellcheck` in CI (new step in `.github/workflows/ci.yml`; the script is also run through `bash -n`); (2) `vm_deploy.sh --dry-run` prints the ten steps and their commands (secrets masked) and performs none of them; (3) a pytest in `backend/tests/infra/` runs the script with stub `git`, `podman`, `podman-compose`, `sudo`, `curl`, `psql` and `python3` earlier on `PATH`: all-pass order, each step N failing in turn stops the run with later steps not executed, the rollback command is printed on failure, and the script text contains neither `down -v` nor `--build` after step 4 nor any URL on a command line; (4) a PowerShell parse check (`pwsh -NoProfile -Command "[scriptblock]::Create((Get-Content scripts/deploy/deploy.ps1 -Raw))"`) in CI. A real production run is the acceptance test (SC-015).

### `post_deploy_check.py` additions (numbered after 003's 13)

Checks 14-19, added to `backend/scripts/post_deploy_check.py` behind a `with_004` flag like `with_003` (`run_checks`, `:358-373`): **14** the Alembic head equals the 004 revision; **15** the three new tables are usable by `scholarship_app` inside a rolled-back transaction (SELECT, INSERT, UPDATE; `CREATE TABLE` still refused); **16** read-only owner query: `count(*) FILTER (verification_status='VERIFIED')` = 0 unless `record_confirmation.state='promoted'` accounts for every one of them (no row is verified without a promotion row); **17** `GET /coverage` returns `listed_opportunities_count` and `verified_opportunities_count` as separate integers; **18** as the operator, `GET /scholarships/{id}` for one existing `listed` record returns `verification_status: listed`, and Q&A for it never returns the label `verified` (MANUAL if no `listed` record exists); **19** MANUAL: the start-up log line still shows the interval and budget (the script's step 10 prints it). No new environment variable.

## Migration statement

**Yes. One Alembic revision**, `down_revision = b4e7a91c3d52` (003's head, confirmed by reading `migrations/versions` on 2026-12-04; its test reads `alembic heads` first, as 003's did). Contents:

1. **Create** `record_confirmation`, `scholarship_merges`, `verification_reclassification` (data-model.md).
2. **Add columns (all nullable or defaulted, additive):** `requirements.evidence_snippet TEXT NULL`, `funding_details.evidence_snippet TEXT NULL`, `matches.profile_fingerprint VARCHAR(64) NULL`, `monitoring_runs.alerts_dropped INTEGER NOT NULL DEFAULT 0`.
3. **Non-additive data step (the reclassification, plus the country copy):** copy-then-update of `scholarships.verification_status` `VERIFIED` -> `LISTED` (56 rows on 2026-12-04) and `lifecycle_status` `VERIFIED` -> `UNVERIFIED` (the 44 (VERIFIED, VERIFIED) rows; the 12 (VERIFIED, UPDATED) rows keep `updated`), then the copy of every non-null `scholarships.country` value to `scholarship_fields.country_raw` (R-4; this inserts rows, it does not change `scholarships.country`). This rewrites existing rows (story 1, item 2).

Properties for the person applying it:
- **Additive except the data step (step 3).** No column is altered or dropped, no CHECK is added: SQL 4 (2026-12-04) found VARCHAR(11) and VARCHAR(18) status columns and 0 CHECK constraints, so no column DDL is needed.
- **Backward compatibility**: the code running today reads `verification_status` as a plain enum; a row holding `LISTED` would raise on load in the **old** code (`'LISTED'` is not a member). So the safe order differs from 003's: migrate and deploy in one maintenance window; the deploy script runs steps 5-8 back to back. Rolling back the code after the migration requires `alembic downgrade -1` first (restores the old values from the side table), then the previous image. This is the one rollback constraint, written into the runbook §18 and printed by the script's failure message.
- **Privileges**: the revision grants nothing; the role script's default privileges cover new tables; the role script is re-run after it (step 7).
- **Rollback**: `alembic downgrade -1` restores the two status columns from `verification_reclassification`, drops the three tables and the four columns, and loses only the new state. Records promoted to `verified` after the migration stay `verified` (safe direction, noted above).
- **I write the revision in the implementation phase; I do not apply it.** The owner applies it with the deploy script.
- **Qdrant has no migration**: `reindex_chunks` and replace-on-ingest change payloads and points, not the collection definition; `ensure_collection` adds two payload indexes.

No migration is needed for the confirmation settings (`CONFIRM_BATCH`, `CONFIRM_BACKOFF_*`, all in `core/config.py` with defaults), the country table (code) or the section keyword table (code).

## Quota projection (estimates)

Values from 003: generation allowance 20 a day, user-facing reserve 8, backfill ladder floor at remaining > 8 (backfill stops once 12 are used), backfill share 6 a day, embedding allowance unset (counted, not limited). All numbers are **estimates (E)**.

| Item | Requests | Notes |
|---|---|---|
| One-off confirmation backfill, generation | up to ~57 (E), 1 per record whose page is found; fewer if some pages are not found (SQL/dry-run tells how many) | `extract_requirements` once per record; no second call |
| Confirmation indexing, embedding | up to ~57 (E), 1 per indexed page | `embed_texts` is one request per call (`core/llm.py:85-97`); a page over the provider's per-call input limit would need more (research R-12) |
| `reindex_chunks`, `merge_duplicates` | 0 | payload and row operations only |
| Replace-on-ingest | 0 extra | the same one embed request as today per ingest; the delete is a Qdrant call |
| Days to drain the backfill | about 57 / 6 = ~10 days (E) if confirmation has the whole backfill share; **longer if the classify drain shares it** (003 spends backfill requests on `classify_pending`, ~0 on a quiet day) | the share is configuration (`LLM_BACKFILL_DAILY_SHARE`); raising it to 10 would shorten it to ~6 days (E) but the ladder floor still caps backfill at 12 used a day |
| Steady state after the backfill | k generation + k embed per day, k = new records found that day (E: 0 on a quiet day for HEC; about 1 a week for EACEA) | each new `listed` record is confirmed once |
| Worst day during the backfill | monitoring ~0.3-0.7 + validation ~0.3 + backfill 6 + user-facing up to the reserve 8 = about 15 of 20 (E) | within the allowance; the reserve is never touched by backfill (003 ladder) |

Against the spec: SC-006 (0 requests outside the gate, 0 taken from the reserve) is guaranteed by running only inside `llm_priority(BACKFILL)`; the measurement is read-only SQL 8 (research.md) over `llm_budget_ledger`.

## Project Structure

### Documentation (this feature)

```text
specs/004-trustworthy-scholarship-records/
├── spec.md              # approved; plan-phase edits A1-A3 applied
├── plan.md              # this file
├── research.md          # decisions, evidence, read-only checks for the owner
├── data-model.md        # tables, columns, enum value, state transitions, indexes
└── contracts/
    └── api-delta.md     # changed response shapes
```

No `tasks.md` (next step, `/sp.tasks`). No `quickstart.md`: the deploy procedure lives in the new runbook section and the script. I did not run the agent-context update script (it rewrites `CLAUDE.md`, which was not asked for).

### Source code (additive unless marked)

```text
backend/app/
├── models/
│   ├── scholarship.py                 # modified: VerificationStatus.LISTED
│   ├── requirement.py, funding.py     # modified: evidence_snippet
│   ├── match.py, monitoring.py        # modified: profile_fingerprint, alerts_dropped
│   └── record_confirmation.py, merges.py   # new
├── data/
│   ├── repositories/{scholarship_repo,source_repo,record_confirmation_repo}.py  # modified / new
│   ├── reference/countries.py         # new: ISO table + aliases
│   └── vectors/qdrant_client.py       # modified: generation, delete-old, payload indexes
├── rag/{embed,chunk}.py               # modified: payload metadata, section_type
├── services/
│   ├── record_confirmation.py         # new: scheduler step + operator CLI
│   ├── fact_grounding.py              # new: deterministic grounding + evidence
│   ├── country.py                     # new
│   ├── merge_duplicates.py, reindex_chunks.py   # new operator CLIs (dry-run by default)
│   ├── {normalize,listing_diff,dedup,alerts,matching,readiness,coverage,lifecycle}.py   # modified
│   └── conflict_resolution.py         # unchanged
├── tools/{extract_requirements,detect_candidate_links}.py   # modified
├── sources/connectors/official_fetch.py   # modified: known_domains normalised
├── workflows/{ingestion,source_monitor,url_match}/graph.py  # modified
├── agents/{discovery,research_qa}/agent.py, api/{qa,coverage,scholarships}.py   # modified
├── schemas/{discovery,match,qa,scholarship,alert}.py        # modified
├── scheduling/scheduler.py            # modified: confirmation step after the classify drain
└── core/config.py                     # modified: CONFIRM_* settings
backend/migrations/versions/<rev>_trustworthy_records.py     # new (written in implementation)
backend/scripts/post_deploy_check.py   # modified: checks 14-19
backend/evals/cases/record_trust.py    # new scored case
backend/tests/...                      # new tests; tests/infra/test_vm_deploy_script.py
scripts/deploy/{vm_deploy.sh,deploy.ps1}     # new (R-3)
.github/workflows/ci.yml               # modified: shellcheck, pwsh parse
docs/operations-hardening.md           # modified: new §18 Deploy 004 (manager reviews)
```

**Structure decision**: reuse the modular-monolith layout and 003's patterns (a state table per concern, a backfill-class drain called from the scheduler, `python -m app.services.<cli>` operator commands, reason classes not free text).

## Rollout

1. Merge slices to `main` one at a time, each green in CI. Suggested slices (`/sp.tasks` refines): (1) enum, migration, reclassification, consumers (story 1, 2); (2) fact grounding, evidence, extractor additions; (3) confirmation step, link finder, CLI, scheduler hook; (4) country table, funding, expired/closed, duplicates, conflict policy; (5) index changes and maintenance commands; (6) alert gaps, ingestion retry; (7) `www.` fix and candidate merge; (8) deploy scripts, CI shellcheck, post-deploy checks, runbook §18, eval.
2. **Before deploy, read-only checks** (research.md: SQL 1-7 were run on 2026-12-04, SQL 8 is the post-deploy measurement); run `python -m app.services.record_confirmation dry-run` after deploy and before the first `run`: it reports how many records have a findable page without spending a request.
3. **Deploy with the script** (`deploy.ps1`, one command); it stops at the first failed step (SC-015). Migrate and recreate containers back to back (backward-compatibility note above).
4. Post-deploy checks 1-19.
5. Maintenance commands, each `dry-run` first, the owner reads the report: `merge_duplicates` (a reported no-op today), then `reindex_chunks`.
6. The confirmation step then drains over about 10 days (E); the owner watches `record_confirmation` counts (SQL 8) and the verified count rise from 0.
7. Record the result in the runbook §13 as the "004 deployment record".

## Risks

| Risk | Mitigation |
|---|---|
| Few or no records resolve a detail link (listing anchors absent, ambiguous or off-domain), so almost nothing becomes `verified`; SQL 1: all 57 records need their page found | `dry-run` reports it before any LLM request; records stay `listed`, honestly; OQ-8 (approved) keeps off-domain EACEA links `listed`. No fabricated link is ever stored. |
| The old code cannot read a `LISTED` row | Migrate and deploy in one window; documented rollback is `downgrade -1` then the previous image; the script prints it. |
| A merge re-points the wrong dependents or loses a known value | `dry-run` first; one transaction per group; never replace a known value with an unknown; `scholarship_merges` records every loser; Qdrant re-pointing is idempotent and repairable. |
| Over-strict grounding rejects real facts (the page words the date differently from the model's quote) | The fact stays `unknown`, not wrong; the record stays `listed`; the parser is table-driven and tested against recorded pages (research R-06); loosening is a plan amendment, never a silent change. |
| Qdrant delete-by-filter removes more than intended | Filter is exactly `scholarship_id AND source_url AND generation != new`; unit-tested with a fake client; the maintenance command prints counts in `dry-run` first. |
| Confirmation competes with classify and monitoring for the 6-a-day backfill share | Both are backfill class in the same gate; order is the tick order (classify drain first); drain time is a stated estimate, not a promise; the share is configuration. |
| Alert changes (AL-06/07/11) alter what students are told | Each is a deterministic rule with a test; AL-07 was approved by the manager (OQ-3, 2026-12-04). |
| Deploy script mishandles a secret | Secret only on stdin and in env of one throwaway container; stubbed-PATH test asserts no URL on any command line; `deploy.ps1` never echoes it. |
| The migration or the merge harms user data | **Low in production today** (SQL 6, 2026-12-04): matches 0, alerts 0, applications 0, scholarship_sources 57, scholarship_fields 124, requirements 0, classify_pending 0. No user data depends on any record. The migration and merge code still handle every dependent table, because tests need it. |

## Decisions

1. **`listed` is stored as the existing non-native enum with one new member; the migration changes data, not schema** (confirmed by SQL 4 on 2026-12-04: VARCHAR(11), no CHECK).
2. **The confirmation state lives in its own table** (`record_confirmation`), not as columns on `scholarships` (same reason as 003's `classify_pending`: what a record means stays a 004 matter and the table is droppable). The record's `official_scholarship_url` is replaced only on promotion.
3. **A record's own page is found by listing anchors whose text contains its name, inside the registry domain and path prefixes; never by the LLM and never by guessing.**
4. **Every stored fact needs a verbatim evidence quote re-found in the page by the existing `ground_check` (1.0); the model's own `confidence` is ignored.**
5. **Indexing means indexing the record's own page, done by the confirmation step; a record without a found page is not indexed.** (spec deviation D-2, approved 2026-12-04.)
6. **FR-INDEX-4: no-embedding maintenance command plus replace-on-next-ingest**, not a full re-embed.
7. **Per-record back-off reuses 003's `backoff_minutes`**; in-run ingestion retries get a real sleep only for scheduled callers.
8. **Country is the host / study country (R-4, 2026-12-04)**: list in `scholarship_fields.countries`, single column only when exactly one code results, legacy values copied to `country_raw` unmapped, groups raw and `conditional`, both prompts define it (Story 3). *Why: Blueprint section 14 places `country` beside `university_id`; nationality is a profile field and a `nationality` requirement category; the prompts never defined `country`, so stored values mix both.*
9. **Operator CLIs follow `python -m app.services.<name>` (repo convention); the maintenance commands (`merge_duplicates`, `reindex_chunks`) default to dry-run.** `normalize_countries` and `merge_candidates` are dropped (2026-12-04: R-4 leaves nothing to convert; SQL 3 found 0 duplicate candidates).
10. **Deploy automation performs runbook §16 unchanged** (R-3); no step is added or skipped.

11. **OQ-1 approved as spec deviation D-2 (2026-12-04)**: a record is indexed when the confirmation step finds and fetches its own page, not when discovery finishes. *Why: the listing page is not the record's page; indexing the homepage would put wrong text into Q&A.* A record whose page is never found is not indexed.
12. **OQ-2 approved (2026-12-04)**: `official_scholarship_url` is replaced only on promotion to `verified`. *Why: a record that never resolves keeps its current value, and the column is NOT NULL.*
13. **OQ-3 approved (2026-12-04)**: alert on a new record whose only unknown hard criterion is the deadline, showing its `listed` status. *Why: otherwise no listing-only record ever alerts; FR-VERIFY-6 already requires the status to be shown.*
14. **OQ-4 approved (2026-12-04)**: count dropped alert pairs only (`monitoring_runs.alerts_dropped`); no retry queue in 004. *Why: a queue is a new subsystem and the counter is the smallest honest step.*
15. **OQ-5 approved (2026-12-04)**: `listing_complete` is not set for any source in 004. *Why: it would make absence from a listing close records in production.*
16. **OQ-6 approved (2026-12-04)**: the listing extractor's 20,000-character cut stays as is; folded into 006. *Why: it is a coverage issue, not record trust.*
17. **OQ-7 approved (2026-12-04)**: near-duplicates get a `_possible_duplicate_of` marker only; no similarity merge. *Why: merging by similarity would guess.*
18. **OQ-8 approved (2026-12-04)**: an off-domain detail link leaves the record `listed` (Principle IV); revisit in 006.
19. **OQ-9 approved (2026-12-04)**: scheduler step `drain_record_confirmation`; CLI `python -m app.services.record_confirmation` (`status`, `dry-run`, `run --limit N`); maintenance CLIs as proposed, all dry-run by default (minus the two dropped in Decision 9).
20. **Plan choices approved as written (2026-12-04)**: the R-11 `section_type` keyword set, the 300-character snippet cap, `CONFIRM_BATCH` 10 per tick, the R-13 generation-token replace, the R-14 no-re-embed reindex.
21. **R-4 (2026-12-04), country**: see Decision 8 and Story 3. Recorded in the spec's manager decisions as well.

## Deviations from this plan, found while building Batch 3 (recorded 2026-12-05)

Each is a small difference between the plan or tasks and the code as built; none changes the spec, the data model's tables or a manager decision.

1. **The link finder matches whole words only** (case and whitespace aside), so "Eta" does not match "Theta". *Why: substring matching attributed one record's card to another in the fixtures.* On the committed HEC fixture three cards stay unresolved because HEC prints a category tag ("Learning Opportunities Abroad") that is also a record's name; those records stay `listed` rather than being guessed (Principle IV).
2. **The finder is given every record of the source, not only the due ones.** *Why: a card that holds another record's name must be rejected as a container; with only the due names a wide container was wrongly accepted.* The workflow passes all source record names.
3. **A requirement carrying a model qualifier (`conditional`, `not_applicable`, `conflicting`) keeps it when grounded, but never counts toward `eligibility_grounded_count`**, which needs a `known` requirement (ADR-0017 decision 4).
4. **A `not_qualified` page whose fingerprint has not changed is not extracted again; the record only waits longer** (back-off). *Why: re-extracting an identical page would spend provider quota for the same answer.* Slightly beyond T533's wording.
5. **Ingestion provenance rows: the alias was tried and removed (T587).** Batch 3 first imported `VerificationStatus` as `SourceVerificationStatus` in `ingestion/graph.py` so the single-writer guard could ignore provenance rows by name; since it is the same enum class, any module could have used the same trick. The guard now resolves every alias of the enum from the file's imports and allows a `verified` write only inside `promote_to_verified` or as an argument of a `ScholarshipSource(...)` constructor (the provenance row, whose `verification_status` is not a record's status). The alias is gone and `ingestion/graph.py` is back to its pre-Batch-3 text; stored values are unchanged (`tests/workflows/test_ingestion.py::test_the_provenance_row_stores_verification_status_and_verified_at_from_the_official_flag`). The guard is exact (2026-12-05).
6. **Batch 3 verification route.** The full test suite was **not** run on the developer machine for this batch (free memory was too low; the one attempt was killed at about 43% with no failure seen). The manager ran the full suite independently on Linux with Postgres 16 against commit 975fc5f: 3 failed, 2353 passed, 4 skipped, 5 deselected. All three were caused by Batch 3 and are fixed in the follow-up commit (items 7 to 9).
7. **List-valued requirements now ground.** `fact_grounding._value_in_quote` treated a list value (for example `eligible_nationalities`) as the text of its Python repr, so it could never be found in a quote and such a requirement was always `unknown`. Every item of a list must now be in the quote (an empty list never grounds). Found while fixing the two `test_url_match_flow` fixtures, whose requirement is a list; test `test_a_list_value_is_grounded_when_every_item_is_in_the_quote`.
8. **Old URL-match fixtures updated, not their assertions** (`tests/integration/test_url_match_flow.py`): the mocked page now carries the evidence sentence and each requirement an `evidence` quote on that page, because since T538 the labels come from the grounding check. The asserted verdicts are unchanged.
9. **Rollback rule for the index step**: `record_confirmation._index_page` is in the broad-catch `ALLOW_LIST` (vector-store call only, no Session in the try body; the step's facts and outcome are committed before indexing starts).

## Deviations from this plan, found while building Batch 4 (recorded 2026-12-06)

Each is a difference between the plan or tasks and the code as built, or a consequence the tasks did not spell out. None changes the spec, a manager decision, `conflict_resolution.py` (a hash test pins it) or any matching verdict.

1. **Country (T545-T548).** The confirmation step stores a country only when EVERY recognised country the model returned is named on the fetched page as a whole word (its own text or its official name); a partly grounded list is not stored, and group names are never grounded. A grounded value replaces a legacy column value, even with `NULL` when two or more codes result (the legacy value stays in `country_raw`). The `country_groups` row has one status for the whole list (`conditional` when any part is a group, otherwise `unknown`). `GET /scholarships/{id}` returns `countries`, `country_groups` and `country_raw` (they were in the contract since T517 but nothing filled them) without per-field `value_status` (the contract has none). The listing prompt cannot carry requirements, so it tells the model that nationalities belong to a record's requirements and to leave them out.
2. **Funding (T550).** A listing's `funding_status` of `unknown` (the extractor default) means "not stated": the classifier fills that gap, exactly as the monitor's diff already read it.
3. **Expiry (T553).** `expire_by_deadline` runs after a successful check of a source, including a cheap "unchanged" check (a time rule needs no new page); never after a failure or a deferral. `source_unavailable` is left as it is.
4. **Closed (T554).** The grounded closing sentence sets `closing_status=closed` and the lifecycle `closed` in the repository (the result of `compute_lifecycle_status` for that input) and keeps the sentence as a `closing_evidence` field; a record promoted in the same pass is `verified` with lifecycle `closed`.
5. **One record (T555-T558).** A partly described record (university or intake on one side only) never matches by key; it is compared by similarity as before. `find_by_name` compares the shared key in Python over id and name (no SQL form exists). A vector near-duplicate is only reachable among rows that share the name key (the lookup is by name), so in the live path the `_possible_duplicate_of` marker appears for same-name records with different providers. `merge_duplicates` treats a Qdrant outage as pending, not as a failure of the merge.
6. **Conflict policy (T559-T560).** Ingestion already built a field snapshot from the matched row (`_db_backed_existing`); the real gaps were that listing candidates never matched (fixed by T557), that a stored date compared unequal to the same date as text (a spurious conflict; the snapshot is now normalised), and that `country` (stored as a code) is not comparable to a raw listing string (excluded). The confirmation step feeds the deadline to the unchanged policy; a stored value counts as official only when an earlier confirmation stored it with its quote. Only the deadline is protected on the monitoring path, because it is the only monitored field a confirmation stores.
7. **Back-off (T562).** `record_confirmation.py` has no in-run retry loop (it does not call `run_ingestion`); its back-off is the existing cross-run `cadence.backoff_minutes`, so there was nothing to pass `time.sleep` to there. The monitor passes its run's `sleep`, or `time.sleep`, to ingestion; that includes an operator-started run through `POST /monitoring/runs`.
8. **Alerts (T563-T566).** The alert path calls `match_scholarship(..., persist=False)`: no row and no soft-preference call unless a hard result is a PASS (with no PASS the verdict is a function of the hard results alone, pinned by a test). A `matches` row is written when an alert is sent or when the profile fingerprint changed (a new baseline, AL-06); a pair that sends nothing keeps no row, so an earlier prior is the last match the owner was told about or asked for. Consequences: six existing tests were updated for the intended behaviour (an undated record now alerts; a no-alert re-match leaves no row; the cap log moved to one line per run with the total; the integration alert-flow test seeds its prior with an on-demand match). `process_changes` no longer logs the cap; the monitor logs it once with the run total.
9. **Listing diff (T564, T566).** `ListingExtractionResult` carries the cleaned `page_text`. Funding and degree changes are grounded by a fixed phrase table; `other` and `other_combination` have no phrase, so a change to them is ignored (never guessed). Test pages now state what their scripted candidates say (`tests/alert_helpers.listing_page`). The T564 tests were written after the T566 code in this pass; they were shown red against the old `listing_diff.py` (ImportError and one failing case) before being accepted.
10. **A Batch 3 test made stable.** `test_dry_run_prints_per_source_counts_by_reason_class` checked a two-character slug as a substring of output that holds a random hex tag; it now matches whole words.

## Deviations from this plan, found while building Batch 5 (recorded 2026-12-07)

1. **The embedding per-call limit is not stated anywhere I could read.** `core/llm.py` makes one `embed_content` call for a whole text list and holds no limit constant; the installed `google-genai` 2.8.0 sends the list as one `batchEmbedContents` request and defines no limit; the provider's API reference (the `batchEmbedContents` page and the embeddings guide on aistudio.google.com) states none either. `EMBED_BATCH_MAX` therefore stays at its documented default of 100 (a conservative estimate, not a measured value) and stays a setting, so it can be lowered without a code change. A provider refusal of an over-large call would surface as a provider error and stop the pass like any other (`provider_error`). **The manager should confirm the figure.**
2. **Batching applies to every caller of `ingest_document`**, not only the confirmation step (T575 names only the confirmation step): one code path, and a page of more than 100 chunks behaves the same everywhere. Below 100 chunks nothing changes.
3. **`POST /discovery` writes no chunks.** `ingestion/graph.py::_index_node` only indexes when a caller passes `raw_html`, and no caller does (decision D-2: only the confirmation step indexes a record). T568 and T569 therefore test `POST /discovery` for "no chunks, no embedding request" and test replacement and metadata at `POST /scholarships/match-url` and at the confirmation step (T571). `_index_node` now also logs the exception type.
4. **T576 was already wired in Batch 3** (the confirmation step indexes the fetched page after a successful extraction and skips a record whose page was not found); Batch 5 added the metadata, the batching and the tests (T571).
5. **`record_trust` scores the pure rule** (`fact_grounding.ground_facts` and the new `fact_grounding.qualification`), so the CI eval gate needs no database; `tests/evals/test_record_trust_eval.py` drives the same seven fixtures through the real confirmation step and the database so the eval cannot drift from `promote_to_verified`. The case and its tests were written in one step with the rule, not red first; the lenient-rule and model-label tests prove the gate can fail.
6. **Post-deploy check 9 also accepts the 004 head when the 004 checks run** (the 004 revision descends from 003, so after the migration the old check 9 would fail forever); its default is unchanged. `main()` now runs all nineteen checks; `deploy.ps1` prints that checks 7, 13 and 19 are manual, and 18 when no listed record exists. Check 15 asks the server for the INSERT privilege (`has_table_privilege`) instead of inserting a row, so nothing is ever written.
7. **Audit (T586):** two rows needed a task (T588 the script `main`, T589 the tick and route for the monitoring-path conflict rule). T584 and T586 stay unticked: the full suite was not run here.

## Deviations from this plan, found in production (recorded 2026-12-07)

1. **Orphan chunk points are deleted by `reindex_chunks --apply`** (the plan kept them with null metadata). Why: their scholarship row does not exist, so no query can retrieve them and their metadata can never be filled; keeping them made the index report never clean. Production had 14 (2 pages); origin unknown (no app path deletes scholarship rows except merge_duplicates, which merged 0).
2. **Unknown chunk metadata is stored as an ABSENT key, not a null value.** Why: real Qdrant does not keep None payload values (observed 2026-12-07); no app query filters on these keys, so absent and null are equivalent to the app. The fake now mirrors this.
3. **The deploy script fixes found by the owner's first Windows run:** the explicit `exit` (T590), the Windows ssh prerequisites in runbook section 18, the empty-input refusal (T592), and the shellcheck directive that covers 0.9 to 0.11.

## Open questions for the manager

None open. OQ-1 to OQ-9 and the plan choices were approved on 2026-12-04 (Decisions 11-20); the country design is decided as R-4 (Decision 21).

## Follow-ups for the manager (not 004 items)

- `scholarship_repo.get_by_official_url` (`url_match/graph.py:88`) returns the first row with a given URL; many listing-created rows share a homepage URL (SQL 1, 2026-12-04: 57 rows share 2 URLs), so a URL match on a homepage can return an unrelated record. Not designed here.
- EACEA's fetch failure rate (about 14% against HEC's about 0.5% over 30 days, spec D-1) is a candidate follow-up, not a 004 deliverable.
- The listing extractor's 20,000-character cut (OQ-6) belongs to 006.
- Blueprint and PRD notes due when 004 ships (listed in the spec's "Notes for manager"): the EACEA wording (section 22), `country` = host country (section 14, PRD FR-INTEL-1), and the INDEX step wording (section 31, deviation D-2).

## Architecture decision record

- **ADR-0017** (`adr/0017-official-page-confirmation-and-evidence-policy.md`, Accepted 2026-12-04): the per-record confirmation state, finding a record's page only from listing anchors inside the registry domain and path prefixes, verbatim evidence quotes re-found by `ground_check` at 1.0 as the only way a fact becomes known, the model's own confidence ignored, and `promote_to_verified` as the single writer of `verified`.
- **ADR-0009** carries a dated amendment (appended 2026-12-04, original text unchanged): re-sighting sets `listed`; lifecycle `verified` requires `verification_status = verified`; the consequence "any approved registry source listing a record open verifies it" is superseded by ADR-0013 and ADR-0017.
- **ADR-0013** is implemented as written; the details it delegated to 004 (the meaning of "eligibility present" and of a non-date deadline state) are defined in this plan and recorded in ADR-0017, so ADR-0013 needs no amendment.

## Complexity Tracking

No constitution violations. Two costs worth naming: a second HTTP fetch per record (the detail page) paced by each source's own delay, and two operator maintenance commands (`merge_duplicates`, `reindex_chunks`) that exist only to repair or protect data; each defaults to dry-run and each can be deleted after it has run once in production.
