# Feature Specification: Trustworthy Scholarship Records

**Feature Branch**: `004-trustworthy-scholarship-records`
**Created**: 2026-12-04
**Status**: Draft (spec only; plan.md and tasks.md are not yet written). Facts below were checked against a live read-only production database session on 2026-12-04 (`BEGIN READ ONLY`, `scholarships` and `source_fetch_log` tables).
**Input**: User description: "Make every stored scholarship record trustworthy: `verified` means confirmed on the scholarship's own official page, listing-only records are `listed`, existing rows are reclassified, and the known data-quality and indexing defects that make records wrong, duplicated or unsearchable are closed. Scope is the 004 row of Blueprint §22 (2026-10-27 table) as restated in §49 (v1.10): official-page verification; reclassify existing rows; storage-side country normalisation; funding value dropped by the normalizer; closed/expired status never set; URL extraction mislabels its own output 'verified'; duplicate records; discovered records not indexed for Q&A; Qdrant chunks pile up on re-ingest; evidence snippet; dormant conflict policy; alert gaps; ingestion backoff; `www.` candidate-source duplicates; embeddings decision."

**Source of truth**: `adr/0013-verified-means-confirmed-on-the-official-page-listed-is-weaker.md` (the whole verified/listed decision), `specs/scholarship-ai-assistant-master-blueprint-v1.md` §22 (the "004 trustworthy-scholarship-records" row of the 2026-10-27 amended build-order table, line 785, which says "As in v1.7" and so also carries the v1.7 row at line 771: follow detail pages, deadline, eligibility, requirements, funding, `verified` vs `listed`, reclassify existing rows, storage-side country normalisation) and §49 (v1.10 revision notes: 003 delivered, next is 004), and `docs/full-project-audit.md` rows B-56, B-120 (verified/listed), R-01, R-04, R-05 (Qdrant payload and chunk pile-up; reproduced under mocks as BR-04), P4-DL-2 and P4-SR-4 (`www.` de-duplication), B-182 (EACEA, resolved by deviation D-1), and the supporting rows S-04 (dedup), S-09 (dormant conflict policy), T-07, RD-02 and B-79 (URL-extraction self-labelling). (updated 2026-12-04, plan phase): further supporting rows, each checked against the current code in `plan.md` and each backing an item already in the §22 row, never adding scope: V-01, V-02, SM-03, IG-02, P4-EL-1, P4-EL-2, P4-EL-3 (official-page verification), AL-06, AL-07, AL-11, AL-13, SM-08, P4-LD-2, P4-LD-3 (alert gaps), P4-NZ-1, P4-NZ-2 (funding dropped), SM-01, SM-02, LF-02, V-10 (closed/expired never set), W-07, W-11, B-19 (ingestion backoff), B-83 and the `scholarship_fields` row of the audit's table section (evidence snippet), R-06, J-08 (discovered records not indexed). Audit rows AL-03 and AL-04 are out (SMTP mode was settled in 010; a link in the e-mail needs a frontend, feature 008). Where a requirement says only what the Blueprint §22 row says, the detailed behaviour is fixed in `plan.md` from the audit, without adding scope. This spec layers on `specs/001-scholarship-mvp/`, `specs/002-source-monitoring-hardening/`, `specs/010-security-hardening/` and `specs/003-quota-governance/` without modifying any of them. All LLM work added here runs through 003's budget gate under the backfill class (ADR-0013 consequences; ADR-0014).

**ID note**: requirement IDs in this spec are feature-local. PRD requirement IDs are always written with the prefix "PRD" (for example PRD FR-VERIFY-1) to avoid confusion with the `FR-VERIFY-*` IDs below.

## Why this feature exists

Matching, Q&A, alerts and the later agents are only as good as the stored record (Blueprint §22, 004 row). Today the label `verified` claims more than is known, and several defects around the record make it wrong, duplicated or unsearchable.

Facts as of 2026-12-04:

- **Baseline for ADR-0013 (confirmed live 2026-12-04)**: the production `scholarships` table holds **57 scholarships; 0 have a deadline; 56 are marked `verified`**. This confirms and worsens the gap-analysis snapshot of 2026-10-25 recorded in ADR-0013 (34 of 34 wrongly `verified`). The migration and reclassification requirement is unchanged in substance; only the row count moves, from 34 to 57 (56 of them currently `verified`). Wherever ADR-0013 says 34, this spec means the live count above.
- `VerificationStatus` has only `verified / unverified / conflicting`; the weaker `listed` status does not exist (audit B-56, B-120; `models/scholarship.py:43-46`).
- Features 010 and 003 are delivered and deployed (Blueprint v1.10, §49). The 003 budget gate, backfill priority class and pending-classification queue exist and are the throttle for everything in this feature that calls the LLM.
- Qdrant ingestion writes a payload of only `scholarship_id`, `source_url`, `text`, `retrieved_at` (audit R-01), uses a fresh random UUID for every point and never deletes, so re-ingesting a page piles up chunks and stale text stays retrievable (audit R-05; reproduced as BR-04: 4 distinct point ids after 2 ingests).
- A candidate link containing `www.` creates a new pending candidate row on every sighting, on every fetch including monitoring (audit P4-SR-4: observed 1, 1, 1 created; a link without `www.` was bumped 1, then 0).

## Resolved items and decisions (not open questions)

### Dated deviation D-1 (2026-12-04): EACEA zero-candidate item is already resolved

- **What the sources said**: audit B-182 (open item 4) recorded "EACEA: 136 of 136 recent attempts yielded 0 grounded candidates", marked UNCHECKED pending the database. Blueprint §22 (v1.7 row) says "fix or retire EACEA extraction" and the 2026-10-27 row lists "T140".
- **What production shows (live read-only check, 2026-12-04)**: of EACEA's real listing-extraction fetches (`status = ok AND fetched_url IS NOT NULL`) in the last 30 days, **179 of 179 found at least one candidate** (`zero_candidates = 0`).
- **Root cause of the old figure**: the T140 defect (the discovery agent fetched the domain homepage instead of the configured listing page), fixed in feature 002. Evidence in the repository: EACEA's `listing_page_url` and `extraction_rules.list_page_url` are configured in `backend/app/data/seeds/seed_sources.yaml` (lines 55 and 59), and the T140 regression test is `backend/tests/agents/test_discovery_agent.py` (T161 section, line 262).
- **Decision**: this item is downgraded from "fix or retire EACEA extraction" to **"already resolved by 002; re-verified against production on 2026-12-04; no 004 work needed on EACEA's zero-candidate problem."** There is no requirement in this spec for it, and "T140" is not a 004 deliverable.
- **Process (FR-PROC-2)**: the Blueprint §22 rows still say "fix or retire EACEA extraction" (v1.7 row) and "T140" (2026-10-27 row). The manager amends them when 004 closes, with a dated note and the original text kept, exactly as 003 did for its D-1 and D-2.
- **Minor, non-blocking observation (NOT a requirement)**: EACEA's fetch **failure** rate over the same 30 days was 29 of 208 (about 14%), against HEC's 1 of 214 (about 0.5%). This is flagged as a candidate follow-up item for the manager; it is not a 004 deliverable and nothing below depends on it.

### Dated deviation D-2 (2026-12-04): a record is indexed when its own page is found and fetched

- **What this spec said before (original text, kept)**: US4 scenario 1: "Given a record created by discovery, When discovery finishes, Then its page is indexed and a Q&A question about it can be answered from its chunks." FR-INDEX-1: "A record created by discovery MUST be indexed so Q&A can answer about it." SC-009: "A record created by discovery can be retrieved by Q&A in 100% of fixture cases." Entry-point map row: "Discovered records indexed (FR-INDEX-1) | `POST /discovery` | the route, then a Q&A call".
- **Why it cannot hold**: the page a listing was read from is not the record's page. What is stored today as the record's URL is the source homepage (audit V-02; read-only check SQL 1 on 2026-12-04: 57 of 57 records hold a bare host URL, 2 distinct values). Indexing the listing page or the homepage under each record would put other records' text, or no relevant text, behind every Q&A answer for it.
- **Decision (manager, 2026-12-04, OQ-1)**: a record is indexed **when the confirmation step finds and fetches its own page** (FR-VERIFY-3), under the backfill class, not when discovery finishes. A record whose own page is never found is **not indexed**, and Q&A answers Unknown for it. US4 scenario 1, FR-INDEX-1, SC-009 and the entry-point map row below are amended accordingly.
- **Process (FR-PROC-2)**: the Blueprint section 31 INDEX step ("for every ingested record", audit R-06) differs from this; the manager records it in the Blueprint and PRD when 004 closes (see Notes for manager).

### Decisions already made by the project manager (2026-12-04)

- **R-1 Embeddings provider**: no change. Embeddings stay on the current Gemini embedding model: the default model name is `backend/app/core/config.py:71` (`LLM_EMBEDDING_MODEL = models/gemini-embedding-001`) and the vector size is `backend/app/core/llm.py:22` (`EMBEDDING_DIMENSIONS = 768`); `app/rag/embed.py` is only a pass-through to them. *Why: no cost or quality case was found to switch.* This closes the "embeddings decision" item of the §22 row; the only 004 work that touches embeddings is FR-INDEX-1..4, which do not change the provider or the vector size.
- **R-2 DAAD, Stipendium Hungaricum and KAUST**: `discovery_role` stays `false` in this feature. *Why: enabling them needs a robots.txt compliance review, which belongs to feature 006 (source expansion), not to record trustworthiness.* Recorded under Out of scope as "deferred to 006".
- **R-3 Deploy automation**: 004 ships a one-shot deploy script so a production deploy is one command instead of about 1.5 hours of manual steps. *Why: the owner runs every deploy by hand; 003's deploy took about 1.5 hours and several paste errors (runbook §12, the `Read-Host` row). The script performs the existing runbook procedure; it does not change it.*
- **R-4 Meaning and storage of country (2026-12-04)**: `scholarships.country` means the **host / study-destination country** (where the scholarship is held). *Why: Blueprint section 14 places `country` beside `university_id` and gives `universities` its own country; nationality is a separate profile field (Blueprint section 14 `profiles`, PRD FR-PROFILE-2) and a separate requirement category (`nationality`). The extraction prompts (`extract_listing.py:56`, `extract_requirements.py:18`) never defined `country`, which is why stored values mix host country and eligible nationality.* Consequences:
  - **Eligible nationalities** are stored as `requirements` rows with category `nationality`, never in `country`.
  - **Both extraction prompts** get an explicit definition of `country` (host / study country) and an instruction that eligible nationalities go to requirements; tests pin both.
  - **Legacy values (all 57 pre-004 rows)**: the meaning is unknown. Every non-null value is copied verbatim to a `scholarship_fields` row `country_raw` (`value_status` `unknown`, reason "meaning not confirmed: pre-004 prompt did not define country") **before** any change, and is **not** mapped into the host-country list (that would be a guess). No legacy value is lost.
  - **New values**: split on commas; map each part case-insensitively through an ISO 3166-1 alpha-2 table in code (its first entries cover every value seen in the 2026-12-04 read-only check: Pakistan, Afghanistan, Azerbaijan, China, France, Hungary, Bangladesh, USA/usa, UK, Sri Lanka); store the list as a `scholarship_fields` row `countries` (`value_status` `known` only when grounded by the confirmation step, `inferred` when it comes from a listing); set the single `scholarships.country` column only when exactly one code results, else NULL. Case variants map to one code. **Group or region names** ("Commonwealth countries", "OIC Least Developed Countries", "Central Asia") stay raw text with `value_status` `conditional` and are never expanded into member countries (feature 005's alias work). The table is reusable by 005's alias matching.
  - **Out of scope**: re-deriving the host country of legacy rows other than through the confirmation step.

## User Scenarios & Testing *(mandatory)*

The "users" are the **student** who relies on a record being what it says it is, and the **owner/operator** who runs the system and must be able to trust the counts.

### User Story 1 - `verified` means confirmed on the official page (Priority: P1)

A record is called `verified` only when its own official scholarship page was fetched from a registry-approved source, extraction succeeded, and a deadline and at least one grounded eligibility requirement are present (ADR-0013 decision 1). A record that was only named on a listing page is `listed`. The existing rows are reclassified, then promoted to `verified` one by one as the official-page confirmation step succeeds for them.

**Why this priority**: it is the whole point of the feature and the reason the order puts 004 before matching and agents. Everything that consumes records reads this label.

**Independent Test**: Run the migration on a copy of the 2026-12-04 baseline shape (57 rows, 56 `verified`, 0 deadlines): 0 rows are `verified` afterwards. Run the confirmation step on a fixture official page that has a deadline and eligibility: that one record becomes `verified`. Run it on a fixture page with no deadline: the record stays `listed`.

**Acceptance Scenarios**:

1. **Given** a record seen only on an approved listing page, **When** monitoring re-sights it, **Then** its status is `listed` and never `verified`.
2. **Given** a record whose official page was fetched from a registry-approved source, extraction succeeded, a deadline (a known date, or an explicit non-date state with its own value-status such as rolling or not applicable) is present and at least one known, grounded eligibility requirement is present, **When** the confirmation step finishes, **Then** the record is `verified`.
3. **Given** an official page with no deadline, or with an unknown deadline, **When** the confirmation step finishes, **Then** the record is not `verified` (an unknown deadline does not qualify).
4. **Given** an official page with a deadline but no grounded eligibility requirement, **When** the confirmation step finishes, **Then** the record is not `verified`.
5. **Given** the production baseline (57 rows, 56 `verified`, 0 with a deadline), **When** the migration runs, **Then** no row remains `verified` and the 56 former `verified` rows are `listed`, until promoted by scenario 2.
6. **Given** the confirmation step is run for the whole table, **When** the budget admits only part of it, **Then** the rest waits for later days under the backfill class and never takes the user-facing reserve (003 FR-BUDGET-10).
7. **Given** a record created by `POST /scholarships/match-url`, **When** it is stored, **Then** its status is whatever the rules above give it; the extraction labelling its own output "verified" does not make it `verified`.

---

### User Story 2 - Everything downstream treats `listed` as not verified (Priority: P1)

Q&A, matching, alerts, rankings and coverage counts show the status and never present facts from a `listed` record as verified.

**Why this priority**: relabelling the data is useless if the consumers still present it as confirmed (ADR-0013 decision 3).

**Independent Test**: With one `listed` and one `verified` fixture record, ask Q&A the same question for both: the `listed` record's facts are labelled Inferred or Unknown, never Verified. Read coverage: `verified` and `listed` are separate numbers.

**Acceptance Scenarios**:

1. **Given** a `listed` record, **When** a student asks Q&A or matching about it, **Then** facts from it are labelled Inferred or Unknown and never Verified.
2. **Given** `listed` records, **When** alerts and rankings include them, **Then** the status is shown on each.
3. **Given** the coverage view, **When** it is read, **Then** `verified` and `listed` are reported separately and never merged into "verified opportunities".
4. **Given** a record's lifecycle state and verification status, **When** both are read, **Then** they do not contradict each other (the ADR-0009 lifecycle mapping is revisited in the plan, ADR-0013 decision 5).

---

### User Story 3 - Stored records are clean, current and unique (Priority: P2)

Country is normalised when stored, a funding value the source states is kept, a record whose deadline has passed or whose programme has closed is shown as closed or expired, and one scholarship is one record.

**Why this priority**: these are the record defects named in the §22 row; they follow the verified/listed semantics because a record that cannot be trusted cannot be made trustworthy by status alone.

**Independent Test**: Ingest a fixture page with a country alias, a stated funding amount, an expired deadline, and the same scholarship twice from two sources: the stored record has its host-country codes (list and single column per R-4), the funding value, an expired/closed state, and exists once.

**Acceptance Scenarios**:

1. **Given** a source stating one or more host countries in any case or alias (for example "usa", "UK", "Pakistan, Sri Lanka"), **When** the record is stored, **Then** the codes are stored as the `countries` list and `scholarships.country` holds the single code only when exactly one results (decision R-4).
1a. **Given** a pre-004 record with a country value, **When** the migration runs, **Then** the value is copied verbatim to `country_raw` as meaning-unknown and is not mapped into `countries`; a group name such as "Commonwealth countries" stays raw text marked conditional.
2. **Given** a source stating a funding value, **When** the normalizer runs, **Then** the value is kept on the record, with its value-status and evidence, not dropped.
3. **Given** a record whose deadline has passed or whose source says it is closed, **When** lifecycle is evaluated, **Then** it is set to closed or expired; today these states are never set.
4. **Given** the same scholarship found twice, **When** it is ingested, **Then** one record results, not two.
5. **Given** existing duplicate rows, **When** the feature ships, **Then** they are brought to one record each without losing known values.

---

### User Story 4 - Discovered records are searchable and the index stays clean (Priority: P2)

Records found by discovery are indexed so Q&A can answer about them, and re-ingesting a page replaces that page's chunks instead of piling new ones on top of the old ones. Chunks carry the metadata the Blueprint asks for.

**Why this priority**: Q&A on a record is only as good as the index behind it; stale chunks make wrong text retrievable (audit R-05).

**Independent Test**: Ingest one page twice: the number of stored points for that page equals one ingest's worth, and retrieval returns only the second ingest's text. Discover a new record: Q&A can retrieve a chunk for it.

**Acceptance Scenarios**:

1. **Given** a record created by discovery whose own page the confirmation step finds and fetches, **When** that step finishes for it, **Then** its page is indexed and a Q&A question about it can be answered from its chunks (amended by D-2; original: "When discovery finishes").
1a. **Given** a record whose own page is never found, **When** a student asks Q&A about it, **Then** it is not indexed and the answer is Unknown (D-2).
2. **Given** a page ingested twice, **When** the second ingest completes, **Then** the stored points for that page equal one ingest's worth and no chunk of the first ingest's old text is retrievable (BR-04 turns from 4 distinct point ids after 2 ingests to 2).
3. **Given** a stored chunk, **When** its payload is read, **Then** it carries `section_type`, `degree_level` and `country` in addition to `scholarship_id`, `source_url`, `text`, `retrieved_at` (audit R-01).
4. **Given** `POST /scholarships/match-url` re-ingests a URL on every call, **When** it is called twice for the same URL, **Then** the index holds one set of chunks for it.

---

### User Story 5 - Candidate sources are not duplicated by `www.` (Priority: P2)

A candidate source link is recognised as the same site whether or not its host starts with `www.`, so a monitored page that links to one candidate does not create a new pending row on every fetch.

**Why this priority**: the defect runs on every fetch including monitoring and floods the operator's candidate list (audit P4-SR-4).

**Independent Test**: Feed the same `www.` link on three consecutive fetches: one pending row, bumped on the second and third sighting, matching what a non-`www.` link already does.

**Acceptance Scenarios**:

1. **Given** a link `https://www.example.org/x` seen on three fetches, **When** candidates are recorded, **Then** one pending row exists and its sighting count is bumped (today: 1, 1, 1 rows created).
2. **Given** the same link without `www.`, **When** it is seen, **Then** behaviour is unchanged.
3. **Given** a link to a sub-domain of the page's own domain, **When** candidates are recorded, **Then** it is not treated as a different site where P4-DL-2 says it is (the exact rule is fixed in the plan from that row).

---

### User Story 6 - Alerts, conflicts, evidence and ingestion behave as designed (Priority: P3)

The conflict policy that is meant to decide between disagreeing sources actually runs, a stored fact carries a short evidence snippet from the page it came from, alert gaps are closed, and ingestion backs off after failures.

**Why this priority**: each is named in the §22 row; none changes what a record means, so they follow stories 1 to 5.

**Independent Test**: See the acceptance scenarios; each has its own fixture test that starts at its entry point (map below).

**Acceptance Scenarios**:

1. **Given** two sources that disagree on a field, **When** the record is updated, **Then** the deterministic conflict policy decides (official, then recent, then reliable, else `conflicting`), and an LLM is not asked to decide (Blueprint §32; PRD B2 hard-gated zone).
2. **Given** a fact stored from an official page, **When** the record is read, **Then** the fact carries a short evidence snippet taken from that page and a source reference (Blueprint §34: facts carry evidence and source).
3. **Given** the alert gaps listed in the plan from the audit, **When** the matching event occurs, **Then** the student gets the alert.
4. **Given** ingestion of a page keeps failing, **When** it is retried, **Then** it backs off instead of retrying on every run.

---

### Edge Cases

- **Official page unreachable or extraction fails**: the record stays `listed` and unchanged; the failure is recorded the 003 way (distinct outcome, source health untouched) and never reads as "no scholarships found" or closes the record.
- **No official page known for a record**: it stays `listed`; nothing is guessed (constitution Principle I).
- **Official page changes after `verified`**: the next confirmation run re-evaluates it; if the deadline or eligibility is no longer present it drops back to `listed`.
- **Budget exhausted mid-backfill**: the step stops, records progress, and continues on a later day (003 FR-BUDGET-10); user-facing reserve untouched.
- **Migration on an empty or partly filled table**: runs without error and is idempotent when run twice.
- **Re-index fails half way**: the page keeps its old chunks until the replacement chunks are written; a failure never leaves a page with no chunks.
- **Merging duplicates**: a known value is never overwritten by an unknown one.
- **Conflicting values with equal rank**: the record is marked `conflicting`, not resolved by guess.
- **Country not recognised or a group name**: the raw text is kept (`country_raw`, or `country_groups` with `conditional`), never mapped or expanded by guess; the single column stays NULL.

## Requirements *(mandatory)*

### Functional Requirements: Verification semantics (FR-VERIFY)

- **FR-VERIFY-1**: A record MUST be `verified` only when all of the following hold: its own official scholarship page (not a listing that merely names it) was fetched from a registry-approved source and extraction succeeded; a **deadline** is present, meaning a known date, or an explicit non-date state recorded with its own value-status (for example rolling or not applicable), where an unknown deadline does not qualify; and **eligibility** is present, meaning at least one known eligibility requirement was extracted and grounded. *(ADR-0013 decision 1; audit B-56, B-120.)*
- **FR-VERIFY-2**: The system MUST have a weaker status `listed`, meaning "named on an approved registry listing page; details not confirmed". It is the status monitoring assigns on re-sighting and it MUST NEVER produce `verified`. `mark_confirmed_by_monitoring` MUST set `listed`, not `verified`. *(ADR-0013 decisions 2 and 5; audit B-56.)*
- **FR-VERIFY-3**: The system MUST provide an official-page confirmation step that follows a record to its own official page and extracts deadline, eligibility, requirements and funding, grounded under the same rules as every other extraction (constitution Principle I). *(Blueprint §22, v1.7 row "follow detail pages; deadline, eligibility, requirements, funding"; ADR-0013 consequences.)*
- **FR-VERIFY-4**: The confirmation step MUST run its LLM extractions under 003's backfill priority class, throttled by the budget gate, draining across days; it MUST NOT consume the user-facing reserve. *(ADR-0013 consequences, "004 must throttle this under 003's budget guard"; 003 FR-BUDGET-10.)*
- **FR-VERIFY-5**: A data migration MUST reclassify every existing `verified` row to `listed`. The production baseline on 2026-12-04 is 57 scholarships, 0 with a deadline, 56 `verified`; after the migration 0 rows are `verified`. A row MUST be promoted back to `verified` only after FR-VERIFY-1 holds for it through the confirmation step. The migration MUST be idempotent, and MUST run as the owner role with the app-role script re-run after it (010). *(ADR-0013 decision 4, with the row count updated from 34 to 57; audit B-56.)*
- **FR-VERIFY-6**: Every consumer of records MUST treat `listed` as not verified: Q&A and matching label facts from a `listed` record as Inferred or Unknown and never Verified; alerts and rankings MAY include `listed` records and MUST show the status; coverage counts MUST report `verified` and `listed` separately and never merge them into "verified opportunities". *(ADR-0013 decision 3.)*
- **FR-VERIFY-7**: Lifecycle derivation and verification status MUST NOT contradict each other; the ADR-0009 lifecycle mapping is revisited so that what the lifecycle state `verified` requires agrees with FR-VERIFY-1. *(ADR-0013 decision 5.)*
- **FR-VERIFY-8**: The URL-extraction path (`POST /scholarships/match-url`) MUST NOT mark its own output "verified"; the status of what it stores follows FR-VERIFY-1 and FR-VERIFY-2 only. *(Blueprint §22, 2026-10-27 row, "URL extraction labels its own output 'verified'"; audit T-07: the model labels its own fields `value_status="known"` and `confidence="verified"` and nothing checks them against the page, `app/tools/extract_requirements.py:88-94`, `url_match/graph.py:99-107`; audit RD-02: the readiness gate passes whenever the model labelled itself `confidence="verified"`, `readiness.py:164-165`; audit B-79: extraction labels itself "verified".)*
- **FR-VERIFY-9**: A stored fact MUST carry a short evidence snippet taken from the page it was extracted from, together with its source reference. *(Blueprint §22, 2026-10-27 row, "evidence snippet"; Blueprint §34 facts carry evidence and source.)*
- **FR-VERIFY-10**: Conflicts between sources on a field MUST be decided by the existing deterministic conflict policy (official, then recent, then reliable, else mark `conflicting`) and that policy MUST actually run in the live ingestion and monitoring paths; an LLM MUST NOT decide a conflict. The policy itself is not changed by this feature. *(Blueprint §22, 2026-10-27 row, "dormant conflict policy"; Blueprint §32; PRD B2; audit S-09: the policy function is real and tested, but in the live pipeline it runs only when dedup decides `merge_with_existing` and a field snapshot exists, and the monitoring path skips it; `app/services/conflict_resolution.py`, `ingestion/graph.py:254-261,341-342`.)*
- **FR-VERIFY-11**: A failure of the confirmation step (page unreachable, provider failure, extraction without grounded values) MUST leave the record unchanged and MUST NOT close, expire or empty it; it is recorded the 003 way. *(003 FR-ERR-2, FR-ERR-3; PRD FR-VERIFY-6.)*

### Functional Requirements: Record data (FR-DATA)

- **FR-DATA-1**: Country MUST be normalised when the record is stored (storage side), not only at read or match time, under decision R-4: `country` is the host / study country; eligible nationalities go to `nationality` requirement rows; legacy values are copied to `country_raw` untouched and unmapped; new values are split on commas and mapped through the ISO alpha-2 table to a `countries` list, the single column set only when exactly one code results; group names stay raw and `conditional`; both extraction prompts define `country`. *(Blueprint §22, v1.7 row, "storage-side country normalisation"; manager decision R-4.)*
- **FR-DATA-2**: A funding value that the source states MUST be kept on the record, with its value-status and evidence, and MUST NOT be dropped by the normalizer. *(Blueprint §22, 2026-10-27 row, "funding value dropped by the normalizer".)*
- **FR-DATA-3**: Closed and expired lifecycle states MUST be set when a deadline has passed or the source says the programme is closed; they are never set today. A provider or fetch failure MUST NOT cause either state (FR-VERIFY-11). *(Blueprint §22, 2026-10-27 row, "closed/expired never set".)*
- **FR-DATA-4**: One scholarship MUST be one record: ingestion MUST NOT create a second record for a scholarship it already holds, and existing duplicate rows MUST be reduced to one record each without overwriting any known value with an unknown one. *(Blueprint §22, 2026-10-27 row, "duplicates"; audit S-04: the dedup key applies only when name, university and intake are all non-empty, so it never matches listing candidates; lookup is by exact normalised name only; a vector near-duplicate returns `flag_for_review`, which nothing reads, and the record is inserted as a new row; `app/services/dedup.py:73,97`, `scholarship_repo.py:44-54`.)*
- **FR-DATA-5**: Ingestion MUST back off after repeated failures of the same page instead of retrying on every run. *(Blueprint §22, 2026-10-27 row, "ingestion backoff".)*
- **FR-DATA-6**: The alert gaps named in the §22 row MUST be closed; `plan.md` enumerates each gap from the audit with a test, and adds no scope beyond that list. *(Blueprint §22, 2026-10-27 row, "alert gaps".)*

### Functional Requirements: Search index (FR-INDEX)

- **FR-INDEX-1**: A record created by discovery MUST be indexed so Q&A can answer about it, **when the confirmation step finds and fetches its own page** (deviation D-2); a record whose page is never found is not indexed. *(Blueprint §22, 2026-10-27 row, "discovered records not indexed for Q&A"; D-2. Original wording: "A record created by discovery MUST be indexed so Q&A can answer about it.")*
- **FR-INDEX-2**: Re-ingesting a page MUST replace that page's earlier chunks; the number of stored points for a page after N ingests MUST equal one ingest's worth, and stale page text MUST NOT remain retrievable. This covers the re-ingest on every `POST /scholarships/match-url` call. A failed replacement MUST NOT leave the page with no chunks. *(Audit R-05; reproduced as BR-04: 4 distinct point ids after 2 ingests; `qdrant_client.py:85`, `url_match/graph.py:116-123`.)*
- **FR-INDEX-3**: Each chunk's payload MUST carry `section_type`, `degree_level` and `country` as well as `scholarship_id`, `source_url`, `text` and `retrieved_at`. *(Audit R-01, which records the payload as only the latter four against the Blueprint; `app/rag/embed.py:20-37`.)*
- **FR-INDEX-4**: Chunks already in the collection MUST be brought to the FR-INDEX-2 and FR-INDEX-3 shape by a one-off re-index run under the backfill class, or replaced when their page is next ingested; the plan chooses between them. The collection stays the single `scholarship_chunks` collection (audit R-04). *(Audit R-01, R-04, R-05.)*
- **FR-INDEX-5**: The embedding provider and vector size are unchanged (decision R-1): Gemini embedding model (default `models/gemini-embedding-001`, `backend/app/core/config.py:71`), 768 dimensions (`backend/app/core/llm.py:22`, `EMBEDDING_DIMENSIONS`); `app/rag/embed.py` is only a pass-through. *(Manager decision 2026-12-04; 003 FR-BUDGET-12.)*

### Functional Requirements: Candidate sources (FR-SRC)

- **FR-SRC-1**: Candidate-source de-duplication MUST treat a link with `www.` and the same link without it as the same candidate: the detector's returned `domain` (with `www.` removed) and the stored `url` (which keeps it) MUST be compared on the same normalised host, so a `www.` link is bumped on later sightings and no longer creates a new pending row each time. *(Audit P4-SR-4: `source_repo.py:447-451,490-498`, `detect_candidate_links.py:94-98,159`; P4-DL-2: `detect_candidate_links.py:94-98,144,159`.)*
- **FR-SRC-2**: A sub-domain of the page's own domain MUST NOT be counted as a different site by the detector where P4-DL-2 says it is; the exact rule is fixed in the plan from that row. *(Audit P4-DL-2.)*

### Process rules (Blueprint §23)

- **FR-PROC-1 (entry-point rule)**: Every capability in this feature MUST be reachable from an API route, the scheduler, application start, a migration or an operator CLI command, and MUST have a test that starts from that entry point (map below). No capability may exist only as an internal helper.
- **FR-PROC-2 (deviation stop rule)**: If implementation finds anything that differs from the Blueprint, the PRD or an ADR, work MUST stop and the owner MUST decide, with the decision recorded in both. Deviations D-1 and D-2 above are the ones recorded so far.
- **FR-PROC-3**: All LLM calls added by this feature MUST pass 003's gate with a declared priority class (003 FR-BUDGET-1, FR-BUDGET-3); no call may bypass it.

#### Entry-point map (FR-PROC-1)

Route paths below are the existing ones in `backend/app/api/`; entries marked "plan" are the scheduler or CLI names the plan must fix and the manager must approve before tasks are written.

| Capability | Entry point | Test starts at |
|---|---|---|
| Reclassify existing `verified` rows to `listed` (FR-VERIFY-5) | the Alembic migration (`alembic upgrade head` as owner) | running the migration on a database seeded with the baseline shape |
| `listed` assigned on re-sighting, never `verified` (FR-VERIFY-2) | scheduler tick; `POST /monitoring/runs` (operator) | the tick function; the route as operator |
| Official-page confirmation and promotion to `verified` (FR-VERIFY-1, 3, 4, 11) | scheduler tick, backfill step (name fixed in plan); operator CLI (name fixed in plan) | the tick function and the CLI `main`, with a fake gate and fake provider |
| URL extraction no longer labels itself "verified" (FR-VERIFY-8) | `POST /scholarships/match-url` | the route |
| `listed` treated as not verified in Q&A and matching (FR-VERIFY-6) | `POST /scholarships/{id}/qa`; `POST /scholarships/{id}/match`; `GET /matches` | each route with a `listed` and a `verified` fixture record |
| `listed` shown in alerts and rankings (FR-VERIFY-6) | `GET /alerts`; `POST /discovery` (ranked results) | each route |
| `verified` and `listed` reported separately (FR-VERIFY-6) | `GET /coverage` | the route |
| Lifecycle and status agree (FR-VERIFY-7) | scheduler tick; `POST /monitoring/runs`; scholarship read route (`app/api/scholarships.py`) | the entry points, then a read of the record |
| Evidence snippet stored and returned (FR-VERIFY-9) | scholarship read route (`app/api/scholarships.py`); `POST /scholarships/{id}/qa` | the routes |
| Conflict policy runs in the live path (FR-VERIFY-10) | `POST /discovery` (ingestion); `POST /monitoring/runs` | the routes with two disagreeing fixture sources |
| Country stored by the R-4 rules (FR-DATA-1) | `POST /discovery`; `POST /scholarships/match-url`; the monitoring run | the entry points, then a read of the stored row and its `countries` / `country_raw` rows |
| Legacy country values copied to `country_raw` (R-4) | the Alembic migration | running it on a fixture holding the 2026-12-04 country values |
| Both extraction prompts define `country` as host country (R-4) | `POST /scholarships/match-url`; `POST /discovery` (listing extraction) | the entry points with a fake provider that records the prompt text |
| Funding kept (FR-DATA-2) | `POST /discovery`; `POST /scholarships/match-url` | the entry points, then a read of the stored row |
| Closed and expired set (FR-DATA-3) | scheduler tick; `POST /monitoring/runs` | the tick function; the route |
| One scholarship, one record; duplicate cleanup (FR-DATA-4) | `POST /discovery`; the operator CLI `python -m app.services.merge_duplicates` (revised 2026-12-04: the earlier "duplicate-cleanup migration" is a dry-run-first CLI, because production has 0 duplicate groups and no migration merges rows) | the route twice with the same scholarship; the migration on a database with duplicate rows |
| Ingestion back-off (FR-DATA-5) | scheduler tick; `POST /discovery` | the tick function; the route, with a persistently failing fixture page |
| Alert gaps (FR-DATA-6) | `GET /alerts` after the triggering event (events listed in plan) | the route |
| Discovered records indexed when their own page is found (FR-INDEX-1, D-2; original row: `POST /discovery`, "the route, then a Q&A call") | the scheduler step `drain_record_confirmation`; operator CLI `python -m app.services.record_confirmation run` | the step function with a fake gate, provider, fetch and Qdrant, then `POST /scholarships/{id}/qa`; and a record whose page is never found stays unindexed and Q&A answers Unknown |
| Re-ingest replaces chunks (FR-INDEX-2) | `POST /scholarships/match-url` called twice; `POST /discovery` called twice | the routes, then a count of points in a fake or test Qdrant |
| Chunk payload metadata (FR-INDEX-3) | `POST /discovery`; `POST /scholarships/match-url` | the routes, then a read of a stored payload |
| Existing chunks brought to the new shape (FR-INDEX-4) | operator CLI or scheduler backfill step (fixed in plan) | the CLI `main` or the tick function |
| `www.` candidate de-duplication (FR-SRC-1, 2) | `POST /discovery`; `POST /monitoring/runs`; `GET /sources/candidates` | the routes with the same `www.` link on three fetches |
| Deploy of 004 and its post-deploy checks (R-3) | the one-shot deploy script (`scripts/deploy/vm_deploy.sh` on the VM, run from the owner's machine by `scripts/deploy/deploy.ps1`), then `post_deploy_check.py`; the runbook section for 004 documents the same procedure | the script's dry-run mode and stop-on-first-failure behaviour; the post-deploy check list |

### Out of scope

- **EACEA zero-candidate extraction problem**: resolved by feature 002 and re-verified 2026-12-04 (D-1). EACEA's roughly 14% fetch failure rate is a follow-up candidate for the manager, not a 004 item.
- **Enabling DAAD, Stipendium Hungaricum and KAUST discovery** (`discovery_role` stays `false`): **deferred to 006**, because it needs a robots.txt compliance review, which belongs to source expansion (decision R-2).
- **Changing the embedding provider or model** (decision R-1; the free-tier model choice also stays a 006 matter per ADR-0012).
- Adding or enabling more sources, universities, providers or countries (feature 006).
- Matching verdict logic, hard-constraint dimensions and GPA handling (feature 005).
- Agent-layer changes (feature 011) and application assistance (feature 007).
- Further vector collections (program descriptions, user-document chunks) described in audit R-04: this feature keeps the single `scholarship_chunks` collection.
- Operator restriction on source approval (delivered by 010; Blueprint §22 notes it moved).
- A frontend or dashboard (feature 008).
- Anything in the audit or Blueprint not listed in the §22 004 row, B-56, B-120, R-01, R-04, R-05, P4-DL-2, P4-SR-4, S-04, S-09, T-07, RD-02, B-79 and the supporting rows named in the header (updated 2026-12-04, plan phase). Supporting rows only back items already in the §22 row. AL-03 and AL-04 (e-mail transport and link) are out.

### Key Entities

- **Verification Status**: `verified`, `listed`, `unverified`, `conflicting`; `listed` is new. `verified` is defined only by FR-VERIFY-1.
- **Official Page Confirmation**: the outcome of fetching a record's own official page: when it was done, whether extraction succeeded, whether a deadline and eligibility were found, and the evidence snippet for each.
- **Deadline State**: a known date, or an explicit non-date state (for example rolling, not applicable) with its own value-status, or unknown (which does not qualify for `verified`).
- **Evidence Snippet**: a short text excerpt from the source page, with a source reference, stored with the fact it supports.
- **Scholarship Chunk**: an indexed piece of a page with payload `scholarship_id`, `source_url`, `text`, `retrieved_at`, `section_type`, `degree_level`, `country`; replaced, not accumulated, when its page is re-ingested.
- **Candidate Source**: a pending link to a possible new source, identified by its normalised host so `www.` and non-`www.` forms are one candidate.

## Assumptions

- The production baseline is the 2026-12-04 read-only check: 57 scholarships, 0 with a deadline, 56 `verified`. The migration's expected results are tested against a fixture of that shape, not against production.
- The 003 budget gate, backfill class, pending-classification queue and operator audit mechanism exist as delivered; this feature uses them and does not change them.
- The default daily allowance of 20 requests is unchanged. Whether it is enough for the one-off official-page backfill of about 57 records plus new records is measured after deploy, not assumed; the backfill drains across days (003 FR-BUDGET-10).
- New or changed tables work as the least-privilege role `scholarship_app`: migrations run as the owner and the role script is re-run after them (010, runbook section 14).
- Tests and CI use recorded or fake provider responses and make no live provider calls (constitution Principle V).
- The monitored set stays the current sources; HEC and EACEA are the two web discovery sources in production.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: After the migration on a fixture of the 2026-12-04 baseline shape (57 rows, 56 `verified`, 0 deadlines), 0 rows are `verified` and the 56 former `verified` rows are `listed`; running it a second time changes nothing.
- **SC-002**: A record is `verified` if and only if FR-VERIFY-1 holds, in 100% of fixture cases covering: official page with deadline and eligibility; no deadline; unknown deadline; non-date deadline state; no eligibility; listing-only sighting.
- **SC-003**: 0 records become `verified` through monitoring re-sighting or through `POST /scholarships/match-url` alone.
- **SC-004**: In 100% of fixture cases a `listed` record's facts are never labelled Verified in Q&A or matching, and coverage reports `verified` and `listed` as two separate numbers.
- **SC-005**: After the confirmation backfill has run, the number of `verified` records equals the number of records that pass FR-VERIFY-1, which can be re-derived with one read-only query on `scholarships`; no `verified` record lacks a deadline state or a grounded eligibility requirement.
- **SC-006**: The confirmation backfill makes 0 LLM requests outside 003's gate and takes 0 requests from the user-facing reserve on a day when the allowance is fully used.
- **SC-007**: After N ingests of the same page, the stored points for that page equal one ingest's worth (BR-04 case: 2 ingests leaves 2 point ids' worth, not 4), and 0 chunks of superseded text are retrievable.
- **SC-008**: 100% of chunks written after this feature carry `section_type`, `degree_level` and `country`.
- **SC-009** (amended by D-2; original: "A record created by discovery can be retrieved by Q&A in 100% of fixture cases."): A record whose own page the confirmation step finds and fetches can be retrieved by Q&A in 100% of fixture cases, and a record whose page is never found is not indexed and gets an Unknown answer in 100% of fixture cases.
- **SC-010**: The same `www.` link seen on three consecutive fetches creates 1 pending candidate row, not 3, in 100% of fixture cases; the non-`www.` case is unchanged.
- **SC-011**: A stated country alias, a stated funding value, a past deadline, and a duplicate sighting each produce the specified stored result (host-country codes per R-4, funding kept, closed/expired set, one record) in 100% of fixture cases.
- **SC-012**: A provider or fetch failure during confirmation changes 0 existing records (none closed, expired, emptied or downgraded by the failure itself) in 100% of fixture cases.
- **SC-013**: Every capability of this feature appears in the entry-point map with a test whose first call is its entry point (FR-PROC-1), and the tasks audit confirms it.
- **SC-014**: The EACEA item is closed by D-1 with no 004 task attached to it, and the Blueprint §22 amendment note is on the manager's close-out list.
- **SC-015** (R-3): The 004 production deploy is run with the deploy script, in one command from the owner's machine, and the script stops at the first failed step without continuing to the next, printing PASS or FAIL for each step it ran and the rollback command at the failure.

## Notes for manager

- Blueprint §22 still carries the wording "fix or retire EACEA extraction" (v1.7 row, line 771) and "T140" (2026-10-27 row, line 785); §49 (v1.10) does not repeat either. That wording is stale (resolved by feature 002, re-verified 2026-12-04, deviation D-1) and needs updating when 004 ships.
- Blueprint section 14 (`scholarships.country`) and PRD FR-INTEL-1 need a dated note defining `country` as the host / study-destination country (decision R-4) when 004 ships; eligible nationalities are `nationality` requirement rows.
- Blueprint section 31 (INDEX step "for every ingested record") needs a dated note that a record is indexed when the confirmation step finds and fetches its own page (deviation D-2).
