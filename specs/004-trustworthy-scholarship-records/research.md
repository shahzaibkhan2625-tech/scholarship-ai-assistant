# Research: Trustworthy Scholarship Records (004)

Phase 0 output for `specs/004-trustworthy-scholarship-records/plan.md`, written 2026-12-04. Each entry is Decision, Rationale, Alternatives and Evidence. Everything here comes from reading the code on `main` (Alembic head `b4e7a91c3d52`) and the sources named in the spec; **nothing was measured against production or a live website in this phase** and nothing called the LLM. Where a decision depended on production data, the exact read-only SQL is in "Read-only checks for the owner to run" near the end, and the owner's results of 2026-12-04 are in "Results of the read-only checks (2026-12-04)" after it; the plan now states the real outcomes.

## R-01 Where `verified` may be set

**Decision.** One writer: `scholarship_repo.promote_to_verified`, called only by the confirmation step. It re-checks ADR-0013 decision 1 from stored data inside the function (official-page flag, a known date or an explicit non-date deadline state with a grounded quote, `eligibility_grounded_count >= 1`, record not `conflicting`). `mark_confirmed_by_monitoring` keeps its name and call site but sets `listed`.

**Rationale.** Today `verified` is set in two places (`scholarship_repo.py:91-106` and the ingestion provenance rows, `workflows/ingestion/graph.py:476-479,632-634`) and neither checks evidence (audit V-01, SM-03, IG-02). A single guarded writer makes "verified only with evidence" testable by one test and impossible to bypass by a new caller.

**Alternatives.** Check the evidence in each caller (easy to forget). A database trigger (hides logic outside the code and outside CI).

**Evidence.** `source_monitor/graph.py:327-329`; `ingestion/graph.py:557` (`UNVERIFIED` at creation); ADR-0013 decisions 1, 2, 5.

## R-02 `listed` in the database

**Decision.** Add `LISTED` to the Python `VerificationStatus`; the column is `Enum(..., native_enum=False)` (`models/scholarship.py:113-117`), which SQLAlchemy 2 stores as VARCHAR of the longest member name and does not guard with a CHECK constraint unless `create_constraint=True` is given. The creating migration (`603848a52d5b`, line 66) does not pass it. The stored value is the member **name** (`LISTED`). The reclassification is a data step in the 004 revision, with a side table so it can be undone. **SQL 4 on production (2026-12-04) confirmed**: `verification_status` VARCHAR(11), `lifecycle_status` VARCHAR(18), 0 CHECK constraints; the migration changes data only.

**Rationale.** Adding a value to a non-native enum needs no `ALTER TYPE`; the risk is only a length limit or a CHECK, both read by SQL 4. The side table `verification_reclassification` is what makes the one non-additive step reversible: without it a downgrade could not tell a former `VERIFIED` row from a row promoted later.

**Alternatives.** Rename `verified` to `listed` in code only (cannot represent a genuinely verified record). A new boolean column `official_confirmed` (a second source of truth beside `verification_status`, rejected by ADR-0013).

**Evidence.** `models/scholarship.py:43-46,113-117`; migration `603848a52d5b_create_scholarship_matching_tables.py:66`; ADR-0013 decision 4. The separate enum `models/source.py::VerificationStatus` (used by `ScholarshipSource`, `models/source.py:205-210`) is **not** extended: provenance rows are only `verified` for an official confirmation, which now happens in the confirmation step; the schema type that mixed the two (`schemas/discovery.py:21`) is retyped instead.

## R-03 Lifecycle stays consistent with the new status

**Decision.** No rule change in `services/lifecycle.py`. `confirmed` is `verification_status == VERIFIED` (`:113`); with `mark_confirmed_by_monitoring` now setting `listed`, a re-sighted record exits `newly_discovered`/`stale`/`source_unavailable` to lifecycle `unverified` (rules 6 and 6b), and only a promoted record reaches lifecycle `verified`. The migration sets existing lifecycle `verified` rows to `unverified` in the same revision. ADR-0009's text is superseded in three places; **suggested amendment note on ADR-0009** (manager writes it).

**Rationale.** ADR-0013 decision 5 asks that lifecycle and status do not contradict. The existing pure function already encodes the contradiction-free mapping once the status stops being set on re-sighting.

**Evidence.** `services/lifecycle.py:113-117`; ADR-0009 decisions 1, 2 and consequence line 36.

## R-04 `expired` and `closed`

**Decision.** `expired`: a deterministic sweep using `compute_lifecycle_status` (`services/verification.py:41-42`) in the monitor tick. `closed`: only from an explicit signal, either a grounded "closed" sentence found by the confirmation extraction or the existing 002 D2 absence gate. The `listing_complete` flag is **not** set for any source by 004 (OQ-5).

**Rationale.** SM-01 found the flag is read at `source_monitor/graph.py:193` and set nowhere; setting it makes absence from a listing close records in production, a product decision with real blast radius, and a page that fails to load is already handled as "never closes" (`lifecycle.py:96-105`). `expired` can only work on records that have a deadline; production has 0 of 57, so the confirmation step is the prerequisite (V-10), and the sweep is written to be a no-op until deadlines exist.

**Alternatives.** Set `listing_complete` for HEC now (cheap, risky). Treat a past deadline found in the *listing* as expiry (the listing deadline is ungrounded, P4-LD-3).

## R-05 How the confirmation step finds a record's own page

**Decision.** Listing-anchor matching, deterministic and registry-bound: re-fetch the source's listing page once, parse `<a href>` with `bs4`, accept an anchor for a record only when its normalised text equals or contains the record's stored name verbatim, the resolved URL is on the source's registered host (same `www.` normalisation as FR-SRC-1), inside `allowed_path_prefixes` when set, and distinct from the listing URL; exactly one distinct URL is "found", zero or several is "not found" with a reason class.

**Rationale.** What is stored today for listing-created records is the source homepage (V-02; `agents/discovery/agent.py:175`, `source_monitor/graph.py:297,316`, `ingestion/graph.py:549`) and the extracted `detail_url` is dropped (P4-EL-2: `clean_html_to_text` removes every `href`, `tools/extract_listing.py:99-106`; ingestion never stores `detail_url`). The LLM cannot be the source of a link (it never sees one). HEC's deterministic rule set can read hrefs (`tools/rule_extract.py:61-64,114`) but is shipped disabled and needs an owner-approved parity check first (Blueprint §49 open item 3), so 004 cannot depend on it. Reading the anchors from the page the connector already trusts is the smallest design that yields a grounded link: the anchor text containing the verbatim name is the same kind of evidence as the name grounding (`extract_listing.py:141`).

**Per-source outcomes (web pages, not measured in this phase; `dry-run` measures them).** SQL 1 (2026-12-04) shows every one of the 57 records needs its page found. HEC: its listing is a card list with a "read more" anchor per card (`seed_sources.yaml:127-132` names `ul.card-info-container li.card` and `a.read-more-arrow`), so most records are expected to resolve if the anchor text or its card contains the name; the anchor text itself is "read more", so the **card text**, not the anchor text, is where the name appears, which the plain-anchor rule would miss. The design therefore extends the rule to "the anchor, or the nearest enclosing card/list item (parent up to three levels), whose text contains the name" with the uniqueness requirement unchanged. EACEA: a catalogue whose entries may link to programme sites on other domains; those stay `listed` (OQ-8). The `dry-run` subcommand prints, per source, `found / not_found / ambiguous / off_domain` counts with no LLM request, so the owner sees the real numbers before anything is spent.

**Alternatives.** Ask the LLM for the URL (rejected: invented links, the P4-EL-2 failure). Follow every link on the listing (breaks Principle IV and the registry fetch gate). Let the owner paste each URL (not scalable; an operator CLI `set-url` is a possible later addition, not designed here). Enable HEC's rules and use `detail_url` (a 003 owner decision, not 004's).

**Evidence.** Cited above; `resolve_fetch_target` and `safe_get` are the existing fetch seam (003 plan "What changed").

## R-06 Grounding facts and the deadline parser

**Decision.** `services/fact_grounding.py`: for each extracted fact the model returns a verbatim `evidence` quote; the fact is `known` only if `ground_check(quote, [page_text], threshold=1.0)` passes and the fact's value appears in the quote. Dates: the parser accepts ISO date, ISO datetime (first 10 characters), `D Month YYYY`, `Month D, YYYY` and `D/M/YYYY` is **not** accepted (ambiguous between day-first and month-first); anything else is unknown. A non-date deadline state (`rolling`, `not_applicable`) needs its own grounded sentence. Truncation is detected (`len(page_text) > the model input limit`), recorded, and blocks promotion (P4-EL-3).

**Rationale.** T-07: the model labels its own fields `known` and `verified` and nothing checks them (`tools/extract_requirements.py`, `url_match/graph.py:105-115`). The existing grounding check is already trusted for names; reusing it avoids a second notion of "grounded". The ambiguous numeric date form is rejected on purpose: a wrong deadline is worse than an unknown one.

**Alternatives.** Trust `confidence`. Fuzzy grounding below 1.0 (the listing extractor uses 1.0 for the same reason, `extract_listing.py:141`). A larger date grammar (can be added later with tests; not needed for the bar).

## R-07 Evidence snippet storage

**Decision.** Reuse `scholarship_fields.evidence_snippet` (exists, never written: `models/scholarship.py:145`) for scalar facts; add nullable `requirements.evidence_snippet` and `funding_details.evidence_snippet` for the row-shaped facts. Snippets are trimmed to 300 characters from the grounded quote, never composed by the model.

**Rationale.** FR-VERIFY-9 and Blueprint §34 want a snippet with a source reference per fact; a requirement has no field-row today, so a generic `scholarship_fields` row per requirement would duplicate the table. Three nullable columns are additive and need no backfill (old rows show no snippet, honestly).

**Alternatives.** One JSONB `evidence` column on `scholarships` (cannot be queried per fact). A separate `evidence` table (more joins, no reader needs them).

## R-08 Duplicates

**Decision.** Prevent by tightening the shared name key and by a `(name, provider)` key when university and intake are absent; merge existing groups by a dry-run-first operator CLI that re-points every dependent row and records `scholarship_merges`; near-duplicates by vector similarity only get a `_possible_duplicate_of` marker.

**Rationale.** S-04: the deterministic key needs name, university and intake all non-empty (`services/dedup.py:73`), which listing candidates never have; the DB lookup is exact normalised name (`scholarship_repo.py:44-54`); the vector route's `flag_for_review` is read by nothing. Merging by similarity would guess; merging by an equal normalised key does not. The dependent-row list comes from the foreign keys to `scholarships.id`: alerts, applications, classify_pending (cascade), funding_details (unique), matches, requirements, scholarship_fields, scholarship_sources (`models/*.py`, read 2026-12-04). Qdrant points follow by `set_payload` on `scholarship_id`, which needs no embedding.

**Alternatives.** Merge by vector similarity (guessing). Delete losers without re-pointing (loses matches, alerts and applications). Leave existing duplicates (spec FR-DATA-4 requires cleanup).

## R-09 Ingestion back-off

**Decision.** Two places. In-run: `run_ingestion(retry_sleep=...)`; `None` (today's behaviour) on the user-facing discovery path, `time.sleep` from scheduled callers, so `run_with_retry` (`sources/retry_policy.py:14-16`) really waits. Across runs: nothing new for monitoring (a failed record is retried at the source's next due check and unextractable pages already back off in `source_check_state`); the confirmation step reuses `cadence.backoff_minutes` (`services/cadence.py:82-86`) on `record_confirmation.backoff_level`, base 60 minutes, cap 1440.

**Rationale.** W-07 and W-11 say retries are immediate (`ingestion/graph.py:127`); the likely reason is a request thread must not sleep, which the `None` default preserves. B-19's other items were fixed by 010 or are not code.

## R-10 Alert gaps

**Decision.** Per plan: AL-06 profile fingerprint on `matches`; AL-07 alert on a deadline-only unknown (behind OQ-3); AL-11 non-persisting evaluation unless an alert follows; AL-13 a dropped-pair counter; SM-08 a `created` flag from ingestion; P4-LD-2 datetime-shaped deadlines parsed; P4-LD-3 a listing value must be re-found in the page before it makes an event.

**Rationale.** Each row was re-read in the current code and is still true (plan table). AL-13's alternative, a retry queue, is a new subsystem; the change has already been stored and cannot be re-detected, so counting is the smallest honest step and the queue is OQ-4.

## R-11 Section type for chunk payloads

**Decision.** A deterministic keyword table in `rag/chunk.py`, first match wins on the lowercased chunk text: `eligibility` (eligib, requirement, who can apply, criteria), `funding` (tuition, stipend, allowance, fully funded, covers), `dates` (deadline, apply by, closing date, intake), `application` (how to apply, application form, documents required), `about` (about, overview, programme), else `other`. No LLM. The table is data in code and is tested with fixtures.

**Rationale.** R-01 of the audit asks for `section_type` in the payload and the Blueprint names it, but no source defines its values; a small closed set decided by code is reproducible and cheap. The set is a plan decision for the manager to veto; changing it only changes payload strings.

## R-12 Embedding request accounting

**Decision.** Count one embedding request per `embed_texts` call (`core/llm.py:85-97`). A page whose chunk list is larger than the provider's per-call input limit would need several calls; the confirmation step splits the list into batches of at most `EMBED_BATCH_MAX` (default 100) texts, which is a conservative figure, not a measured one (**estimate; the real limit is read from the provider documentation by the implementer and recorded in tasks**), and counts each call.

**Rationale.** The plan's embedding estimate is one request per page; a long page costs a few more. The embedding allowance is unset (counted, not limited, 003 spec assumption), so the cost is visible in the ledger but does not compete with the generation allowance.

## R-13 Replace-on-ingest and payload indexes

**Decision.** `generation` token per ingest; order embed, upsert-all-new, then delete `scholarship_id AND source_url AND generation != new`. Add keyword payload indexes for `source_url` and `generation` with the same self-heal as `scholarship_id` (`data/vectors/qdrant_client.py:55-73`).

**Rationale.** Deterministic point ids alone fail when a page shrinks (old high-index points survive) and a delete-then-write order can leave zero chunks after a failed write. The generation filter handles shrinking and keeps old chunks until the new ones exist. Filter fields need payload indexes on Qdrant Cloud (the existing comment at `qdrant_client.py:57-59` records that a filter on an unindexed field returned 400).

**Alternatives.** Delete first (violates "never zero chunks"). Deterministic ids plus a trailing delete by index range (more code, same result).

## R-14 FR-INDEX-4: maintenance command, not re-embedding

**Decision.** `python -m app.services.reindex_chunks`: keep the newest `retrieved_at` points per `(scholarship_id, source_url)`, delete older ones, then `set_payload` the three metadata fields and a fresh generation on the rest. Zero embedding and zero generation requests.

**Rationale.** The pile-up (BR-04: 4 distinct point ids after 2 ingests) and the missing metadata (R-01) both live in payloads and ids; the vectors are fine. Re-embedding would cost about one embedding request per page for no gain. Pages ingested later take the new shape through the normal path.

## R-15 `www.` normalisation helper

**Decision.** One `normalize_host` helper (lowercase, drop user-info and port, drop one leading `www.`) used by the detector, the candidate repository, `known_domains` and the sub-domain rule; the stored candidate URL is unchanged.

**Rationale.** P4-SR-4 (stored URL keeps `www.`, compared domain does not) and P4-DL-2 (registry domains keep `www.` while the detector compares stripped hosts: `official_fetch.py:376`, `detect_candidate_links.py:94-98,122-123`) are the same inconsistency in three places.

## R-16 Deploy automation (R-3)

**Decision.** `scripts/deploy/vm_deploy.sh` and `scripts/deploy/deploy.ps1` as in the plan; they execute runbook §16 unchanged. The owner URL is passed on stdin and as environment of one throwaway container; for `psql` it is parsed into `PG*` variables so no URL appears on a command line (runbook §14 passes it as an argument today; the script's behaviour is the same procedure with a safer transport, noted for the manager).

**Rationale.** 003's deploy took about 1.5 hours and had paste errors (runbook §12, `Read-Host` row). A script file removes paste, numbers the steps, and stops at the first failure.

**Evidence.** `docs/operations-hardening.md` §10 step 3, §14, §15 step 3, §16, §12.

## R-17 Meaning and storage of country (manager decision R-4, 2026-12-04)

**Decision.** `scholarships.country` is the host / study country; eligible nationalities are `nationality` requirement rows. Both extraction prompts define it. The 57 legacy values are copied verbatim to `scholarship_fields.country_raw` (meaning unknown) by the migration and are not mapped; the legacy column is left as it is and is replaced only by the confirmation step. New values are split on commas, mapped case-insensitively through an ISO 3166-1 alpha-2 table in code, stored as the list `scholarship_fields.countries` (`known` only when grounded by confirmation, else `inferred`), and the single column is set only when exactly one code results. Group or region names stay raw in `country_groups` with `conditional` and are never expanded.

**Rationale.** SQL 5 shows the column mixes host country, eligible nationality ("Pakistan" on 17 records), several countries in one string (8 records) and groups (3 records). Blueprint section 14 places `country` beside `university_id`; nationality is a profile field and a requirement category; the prompts (`extract_listing.py:56`, `extract_requirements.py:18`) never defined `country`. Mapping legacy values would guess their meaning; keeping them verbatim loses nothing. A list plus a single column keeps the existing single-valued consumers (`agents/matching/agent.py:68`, chunk payload) working while allowing several host countries.

**Alternatives.** Map legacy values to ISO codes (a guess about meaning). Null the legacy column (changes current Q&A and matching prompts for no confirmed gain; the manager did not ask for it). Expand groups into member countries (feature 005's alias work).

## Read-only checks for the owner to run

Run each in its own session as the owner or `scholarship_app` (psql 14+). Each block is read-only, returns aggregates only and contains no personal data. Paste the results back; none of the plan's decisions is blocked, each one is designed for both outcomes.

**SQL 1, what `official_scholarship_url` holds (decides the size of the link-finding problem).**

```sql
BEGIN READ ONLY;
SELECT count(*)                                                     AS scholarships,
       count(DISTINCT official_scholarship_url)                     AS distinct_urls,
       count(*) FILTER (WHERE official_scholarship_url ~ '^https?://[^/]+/?$') AS bare_host_urls
FROM scholarships;
ROLLBACK;
```

Result (2026-12-04): `bare_host_urls` equals `scholarships` (57 of 57), so every record needs its page found by R-05.

**SQL 2, duplicate scholarships (decides whether `merge_duplicates` has work).**

```sql
BEGIN READ ONLY;
SELECT count(*) AS duplicate_groups, coalesce(sum(n), 0) AS rows_in_groups, coalesce(max(n), 0) AS largest_group
FROM (
  SELECT regexp_replace(lower(trim(name)), '[^a-z0-9]+', ' ', 'g') AS k, count(*) AS n
  FROM scholarships GROUP BY 1 HAVING count(*) > 1
) g;
ROLLBACK;
```

Result (2026-12-04): 0 groups, so the merge command is a reported no-op today and FR-DATA-4 is prevention plus the command (kept, dry-run default, for future data).

**SQL 3, candidate `www.` duplicates (decided whether a candidate merge command had work).**

```sql
BEGIN READ ONLY;
SELECT count(*) AS duplicate_groups, coalesce(sum(n), 0) AS pending_rows_in_groups
FROM (
  SELECT regexp_replace(lower(split_part(regexp_replace(url, '^https?://', ''), '/', 1)), '^www\.', '') AS host,
         count(*) AS n
  FROM candidate_sources
  WHERE upper(status::text) = 'PENDING'
  GROUP BY 1 HAVING count(*) > 1
) g;
ROLLBACK;
```

**SQL 4, the status columns (decides whether the migration must alter the column).**

```sql
BEGIN READ ONLY;
SELECT column_name, data_type, character_maximum_length
FROM information_schema.columns
WHERE table_name = 'scholarships' AND column_name IN ('verification_status', 'lifecycle_status');

SELECT conname, pg_get_constraintdef(oid) AS definition
FROM pg_constraint
WHERE conrelid = 'scholarships'::regclass AND contype = 'c';

SELECT verification_status, lifecycle_status, count(*) AS n
FROM scholarships GROUP BY 1, 2 ORDER BY n DESC;
ROLLBACK;
```

Result (2026-12-04): VARCHAR(11) and VARCHAR(18), 0 CHECK constraints, pairs as in the results section below.

**SQL 5, what the records hold today.**

```sql
BEGIN READ ONLY;
SELECT count(*)                                              AS scholarships,
       count(*) FILTER (WHERE deadline IS NOT NULL)          AS with_deadline,
       count(*) FILTER (WHERE country IS NULL)               AS country_null,
       count(*) FILTER (WHERE funding_status::text <> 'UNKNOWN') AS funding_known,
       count(*) FILTER (WHERE EXISTS (SELECT 1 FROM requirements r WHERE r.scholarship_id = scholarships.id)) AS with_requirements
FROM scholarships;

SELECT country, count(*) AS n FROM scholarships GROUP BY country ORDER BY n DESC LIMIT 30;
ROLLBACK;
```

The country distribution shows which spellings the normalisation table must cover first.

**SQL 6, what depends on a record (sizes the merge).**

```sql
BEGIN READ ONLY;
SELECT (SELECT count(*) FROM matches)              AS matches,
       (SELECT count(*) FROM alerts)               AS alerts,
       (SELECT count(*) FROM applications)         AS applications,
       (SELECT count(*) FROM scholarship_sources)  AS scholarship_sources,
       (SELECT count(*) FROM scholarship_fields)   AS scholarship_fields,
       (SELECT count(*) FROM requirements)         AS requirements,
       (SELECT count(*) FROM classify_pending)     AS classify_pending;
ROLLBACK;
```

**SQL 7, which sources own the records (decides how many source listing pages the step fetches).**

```sql
BEGIN READ ONLY;
SELECT sr.domain, count(DISTINCT ss.scholarship_id) AS scholarships
FROM scholarship_sources ss JOIN source_registry sr ON sr.id = ss.source_id
GROUP BY sr.domain ORDER BY scholarships DESC;
ROLLBACK;
```

**SQL 8, measurement after deploy (backfill spending per day; read-only, run during the drain).**

```sql
BEGIN READ ONLY;
SELECT budget_day, request_type, priority_class, event, count
FROM llm_budget_ledger
WHERE budget_day >= current_date - 14 AND priority_class IN ('backfill', 'user_facing')
ORDER BY budget_day DESC, request_type, priority_class, event;

SELECT state, count(*) AS n FROM record_confirmation GROUP BY state ORDER BY n DESC;
ROLLBACK;
```

(The second query exists only after the migration.) Qdrant has no SQL: `python -m app.services.reindex_chunks dry-run` prints point counts per page and how many stale generations exist, without changing anything.

## Results of the read-only checks (2026-12-04)

Run by the owner on production with `BEGIN READ ONLY ... ROLLBACK`, aggregates only. SQL 8 is a post-deploy measurement and has not been run.

| Check | Result | What it decides |
|---|---|---|
| SQL 1, `official_scholarship_url` | 57 scholarships, 2 distinct values, **57 of 57 are bare host URLs** | Every record needs its own page found by R-05 |
| SQL 2, duplicate scholarships | **0 groups** by normalised name | `merge_duplicates` is a reported no-op today; FR-DATA-4 is prevention plus the command (kept, dry-run default, for future data) |
| SQL 3, `www.` candidate duplicates | **0 pending groups** | A candidate merge command has nothing to do; **`merge_candidates` is dropped** (the manager accepted either; dropped) |
| SQL 4, status columns | `verification_status` **VARCHAR(11)**, `lifecycle_status` **VARCHAR(18)**, **0 CHECK constraints**. (verification, lifecycle) pairs: **(VERIFIED, VERIFIED) 44, (VERIFIED, UPDATED) 12, (UNVERIFIED, NEWLY_DISCOVERED) 1** | The migration changes data only, no column DDL. The migration test uses exactly these three pair counts as its fixture. The 12 (VERIFIED, UPDATED) rows keep lifecycle `updated` and become `listed` (plan, Story 1 item 2) |
| SQL 5, record contents | country NULL **23**; funding_status known **16**; records with any requirement row **0**. Country values: NULL 23, "Pakistan" 17, "Afghanistan" 2, and one each of "Azerbaijan", "China", "France", "Hungary", "Bangladesh", "usa", "USA", "Pakistan, UK", "Pakistan, Sri Lanka", "China, Pakistan", "Pakistan, Bangladesh", "USA, Pakistan", "OIC Least Developed Countries", "Commonwealth countries", "Central Asia" | Country design: decision R-4 (R-17 below). No record has a requirement row, so eligibility grounding is entirely new and `verified` starts at 0 |
| SQL 6, dependents | matches **0**, alerts **0**, applications **0**, scholarship_sources **57**, scholarship_fields **124**, requirements **0**, classify_pending **0** | No user data depends on any record: migration and merge risk is low in production today. The code and tests still cover every dependent table |
| SQL 7, records per source | `www.hec.gov.pk` **42**, `www.eacea.ec.europa.eu` **15** | The confirmation step fetches two listing pages per pass |

