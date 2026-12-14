# Implementation Plan: Source Coverage at Scale

**Branch**: `006-source-coverage-at-scale` | **Date**: 2026-12-09 | **Spec**: [spec.md](spec.md) (decisions D-2…D-13 recorded at `53b8744`)
**Input**: `/specs/006-source-coverage-at-scale/spec.md`; research in [research.md](research.md); tables in [data-model.md](data-model.md); routes and commands in [contracts/api-delta.md](contracts/api-delta.md). Format model: `specs/004-trustworthy-scholarship-records/plan.md`.

## Summary

Every code reading below was done on 2026-12-09 against `main` as carried by this branch (`5f6b5da`, Alembic head `d7f3a1b8c906`). Lesson of 004 D-1 applied: no fix is designed before the code was read. The research ran real public fetches (no production access) and **did not trigger the stop condition**: HEC sibling pages are plain `<a href>` anchors inside each program's own directory (research R-1).

The plan makes eight groups of changes, built in seven batches (P1 first):

1. **Token measurement and a cost view** (story 3, P1): one `llm_usage` row per provider call, written by the one LLM wrapper; an operator route and CLI report; prices are configuration; embeds are measured in characters and left **unmeasured** in tokens because the Developer-API embed reply carries no token count (research R-3).
2. **Page-set official records** (story 1, P1): the confirmation step builds a page set from deterministic links in the found page's own directory, extracts **once per record**, and grounds each quote in the single page that contains it.
3. **The AZS miss and expiry** (story 2, P1): a no-database `probe` command turns four hypotheses into one measurement; the expiry rule moves into the confirmation step and a daily source-independent sweep.
4. **Throttle and URL identity** (stories 9, 10, P2): ordering of background work, activation limited by measured headroom, and a `match-url` lookup that never returns an unrelated record (and no longer raises).
5. **Jurisdiction, robots and honest coverage** (stories 4, 7, 8, P2): level/country/region/institution/parent on sources, institutions as real `universities` rows, robots.txt actually read and enforced, coverage counting only fetched sources.
6. **Governance** (story 6, P2): a `reviewer` role designed for later country scopes, a queue, an approval cross-check, per-source budgets.
7. **Bulk import and seed packs** (story 5, P2): directory registry, deterministic pre-checks, pack-level review, candidate-only by a static test.
8. **Languages, query dimensions and the 004 follow-ups** (stories 11–13, P3): Unicode-aware grounding and month tables as an activation gate, query dimensions over the registry, off-domain approved hosts, the EACEA failure report, three robots reviews.

**Migration: yes, seven additive Alembic revisions (one per batch that needs one), no destructive step** (data-model.md). **No new Python dependency.** No new agent (A9, the count stays 5). The only new external reads are public robots.txt files and operator-approved directory pages, both through the existing redirect-safe fetch.

**Two findings change what the spec assumed** (details in "New deviations"): `get_by_official_url` raises on a shared URL rather than "returning the first" (N-2), and `GET /sources/candidates` is open to every signed-in user (N-3).

## Technical Context

**Language/Version**: Python 3.12 (existing)
**Primary Dependencies**: FastAPI, SQLAlchemy 2, Alembic, APScheduler 3.x, `google-genai` 2.22.0, `beautifulsoup4`, `httpx` (via `safe_get`), `qdrant-client` (all declared). **No new dependency**: robots parsing uses the standard library `urllib.robotparser`; Unicode handling uses the standard library `unicodedata`; month names and keyword lists are committed tables.
**Storage**: PostgreSQL on Neon (new tables and columns per data-model.md); Qdrant unchanged (the same `scholarship_chunks`; the page set is indexed page by page with the existing replace-by-generation rule, A29). App runs as `scholarship_app` (no DDL); migrations as the owner; the role script re-run after them (010, runbook §14).
**Testing**: pytest with the per-test rollback fixture, fake provider (now returning usage numbers), fake clock, fake fetch, fake Qdrant; **no live provider calls in CI** (constitution Principle V). Saved HTML fixtures under `tests/fixtures/` (HEC AZS and intro-plus-siblings; robots files; a directory page; German, Hungarian, Arabic and Chinese pages). One new scored eval extension (`record_trust`). **Tests are run targeted per batch on the developer machine** (low memory); the manager runs the full suite on a temporary branch as in 004.
**Target Platform**: Linux container (podman) on the Oracle VM behind Caddy; one uvicorn worker; the scheduler in-process.
**Project Type**: Backend-only modular monolith (frontend deferred, 008).
**Performance Goals**: the confirmation step fetches at most `CONFIRM_MAX_PAGES` (5) pages per record, paced by the source's own delay and the robots crawl delay, and makes **one** extraction request per record; the import makes **no** LLM request; one robots read per host per refresh interval.
**Constraints**: free tier (O-1): `LLM_GENERATION_DAILY_ALLOWANCE=20`, reserve 8, backfill share 6, monitoring tick 360 minutes (O-2); no secrets or page content in logs, `llm_usage` or recorded reasons; no fabrication (every stored fact's quote is re-found in a fetched page); registry-approved sources only (imports create candidates, never registry rows); fetches only through `safe_get` and, from B4 on, only after the robots gate.
**Scale/Scope**: production today 5 sources, 69 scholarships, 16 confirmation rows (spec facts of 2026-12-08). The design must hold at hundreds of institutions: candidate list queries are paged and indexed on `host_key` (the ADR-0005 O(n) dedup scan is replaced, see "Complexity Tracking").

## Constitution Check

| Principle | Assessment |
|---|---|
| I. No fabrication | Pass, and strengthened. Quotes are still re-found verbatim at 1.0 and now **per named page** (the evidence records which). The AZS fix may only widen what counts as "the value is in the quote" through the 004 country table; a paraphrase still fails. Unicode grounding compares NFKC-normalised verbatim text, so a quote with one changed word still fails. Unmeasured tokens are stored as NULL, never 0. |
| II. Deterministic hard-constraint matching | Not touched. Matching, ranking and the conflict-resolution rules are unchanged (the hash test pins `conflict_resolution.py`). |
| III. Human approval before live submission | Not touched. |
| IV. Registry-approved sources only | Pass, and enforced harder. Bulk import writes **candidates only**; an AST guardrail test fails if an import module calls a registry write. Sibling pages are fetched only inside the source's host and `allowed_path_prefixes` and the found page's directory. An off-domain link is accepted only from an operator-approved `additional_official_hosts` entry (never by the model). A newly approved source is created with both roles off when a reviewer approves it. robots.txt is read and obeyed before any fetch of a registry source. |
| V. Spec-driven, tests and evals gated in CI | Pass. Spec approved with decisions, this plan, tasks next; entry-point map below; `record_trust` extended with the AZS, sibling and paraphrase fixtures at threshold 1.0. |
| Architecture constraints | Pass. No sixth agent; the page-set step, the import, the robots gate and the planner are deterministic services and workflow steps. No new service in the stack. |

**Post-design re-check**: unchanged. Four items are cross-cutting with lasting consequences and meet the ADR test: the page-set rule (amends ADR-0017), governed bulk import and roles, the robots enforcement policy (amends ADR-0014's outcome list), and expansion by measured headroom (see "Architecture decision record").

## What the real code does today (checked before designing)

| Fact | Where (read 2026-12-09) | Effect |
|---|---|---|
| The confirmation step finds **one** page per record from listing anchors (`find_detail_link`), fetches it, extracts once, grounds against that page, stores grounded facts, indexes, calls `promote_to_verified`. | `services/record_confirmation.py:168-300`, `tools/find_detail_link.py` | Story 1 extends this loop; the single-writer rule is unchanged |
| Grounding is `quote_is_grounded` (substring after case/whitespace normalisation, then `ground_check` at 1.0) plus `_value_in_quote`; only grounded requirements are stored; eligibility = known requirement with a non-`other` category. | `services/fact_grounding.py` | Per-page grounding is a loop over the same function |
| `ground_check` tokenises `[a-z0-9]+` and drops words under 3 letters; non-Latin text yields no tokens, so it **can never ground** (gap M-54). | `tools/ground_check.py:17-22` | Story 12 |
| Deadline expiry runs only inside `expire_by_deadline` in a monitoring check of the source (including the "unchanged" path); the confirmation step stores `deadline` but sets no lifecycle state. HEC `update_frequency` is weekly. | `workflows/source_monitor/graph.py:423-450, 545-553`; `seed_sources.yaml` | Hypothesis E1 (research R-2); story 2 |
| The LLM wrapper is the single choke point; it returns only text (`response.text`) and discards `usage_metadata`. Embeds return `[e.values]`. | `core/llm.py:60-100` | Story 3 changes this file only |
| The gate: reserve ladder; backfill offset 0, monitoring 2, validation 4; embed has no allowance (`LLM_EMBEDDING_DAILY_ALLOWANCE` default `None`); events `allowed`, `deferred`, `denied`, ... | `services/llm_budget.py:88-117`, `core/config.py:72-78` | Ordering by the planner, no ladder change (P-7); research R-5 query |
| No code reads robots.txt; the fetch User-Agent contact URL is `example.invalid`. | `grep` of `app/`; `tools/web_fetch.py:28` | Story 7; P-6; N-5 |
| `get_by_official_url` ends `.scalar_one_or_none()` (raises with 2+ rows); `url_match` does not catch it. | `scholarship_repo.py:33-39`, `workflows/url_match/graph.py:88` | Story 10; N-2 |
| `GET /sources/candidates` depends on `get_current_user`; approve/reject need `require_operator`. | `api/sources.py:48-62` | Story 6; N-3 |
| Source approval validates the domain with the 010 public-host rule; every trust field comes from the request; a duplicate domain's response is documented as 409 (route text) but the mapping was not re-run here. | `schemas/source.py:15-45`, `api/sources.py:66-95` | Cross-check; the 409 mapping gets a test first |
| `universities(id, name, country)` and `programs(...)` exist; `scholarships.university_id` and `programs.university_id` exist; nothing writes them from sources. | `models/scholarship.py:51-80` | Story 4 |
| Candidate de-duplication scans all candidates in Python (ADR-0005 negative consequence, documented). | `source_repo.py` (004 FR-SRC-1 normaliser) | Replaced by an indexed `host_key` (story 5) |
| `users.is_operator` boolean; operator changed only by `app.services.operator`; `audit_log(user_id, action, entity, at)` append-only. | `models/user.py:21`, `services/operator.py`, `models/audit.py` | R-6 design |
| `confirm_model_input_chars = 20000`; `CONFIRM_BATCH = 10`; HEC listing has 37 program cards (public page, 2026-12-09). | `core/config.py:90-94`; research R-1 | Cap and size rules |
| 14 "orphan chunk" and other 004 close-out items are on `main` and run from the next deploy. | Blueprint §50 | Not 006 work; the deploy script runs them as 004's did |

## Design by story

### Story 3 (P1, batch B1): token measurement and the cost view

**Where**: `app/core/llm.py` only, plus a small `app/core/llm_usage.py` (types and the context scope) and `app/services/llm_usage.py` (database writes and the report). `core` keeps importing no database code (ADR-0014 decision 1): the gate registry gets one more hook, `report_usage`, installed at the same places as the gate (application start, scheduler, CLI entry points); with no recorder installed the call still works and nothing is recorded (usage is observation, not admission, FR-TOKEN-3).

**Extraction of usage (P-4)**:
- generate: `usage_metadata.prompt_token_count` → `input_tokens`, `.candidates_token_count` → `output_tokens`, `.thoughts_token_count` → `thinking_tokens`, `.total_token_count` → `total_tokens`; `measured = input and output are both not None`.
- embed: no token fields exist on the Developer API reply (research R-3). Record `input_chars = sum(len(t))`, tokens NULL, `measured = false`. **No `count_tokens` call.**
- A provider error after the request left (the existing `except` branch) writes a row with `outcome = provider_error` and NULL tokens so the count of rows equals the count of calls the ledger saw.
- The `llm_source(source_id)` scope is entered by the monitoring tick, the confirmation step and the import around work bound to one source.

**View**: `GET /monitoring/usage` and `python -m app.services.llm_usage_report` read `llm_usage` and the existing ledger. p50/p95 are computed in SQL (`percentile_cont`) over measured rows. Cost is computed only when `LLM_PRICE_*` settings exist; the output sums `output_tokens + thinking_tokens` as output and says so in a `cost_note`. The `paid_tier_input` block lists measured days, need by class (calls per day and tokens per day), the deferral backlog (sum of ledger `deferred` events for the window), and the monthly cost at the configured prices; it never recommends.

**First-call verification**: post-deploy check 23 expects a `measured = true` row after the first generate call (research R-3 caveat).

### Story 1 (P1, batch B2): the page set

**New module** `app/tools/find_sibling_pages.py` (pure, no network), beside `find_detail_link.py`.

**Rule (P-1)** — input: the found page's URL and HTML, the source's registered host and `allowed_path_prefixes`, and the keyword table; output: an ordered list of `(url, role)` and a list of rejected links with reasons.
1. The **program path** is the directory of the found page's path (`/english/scholarshipsgrants/lao/AZS/Pages/` for the AZS intro). This handles nested programs and non-`default.aspx` intro pages (research R-1 items 6, 7).
2. A link is a candidate only if, after resolving against the found page URL and the shared `www.` normalisation, its host equals the source's registered host (or an operator-approved additional host, D-9), its path starts with the **program path**, it is inside `allowed_path_prefixes` when set, it is not the intro page or the listing page, it has no fragment-only or `javascript:` form, and it is a page (extension `.aspx`, `.html`, `.htm`, or none; never `.pdf`, `.docx`, images).
3. **Role** by the first match of a per-language keyword table applied to the **path slug (last segment, lower-cased, hyphens and underscores as spaces) or the anchor text** (research R-1 item 2): `eligibility` (`eligib`, `criteria`, `requirement`), `apply` (`apply`, `application`, `procedure`, `selection`, `how to`), `funding` (`financial`, `benefit`, `funding`, `stipend`), `documents` (`download`, `document`, `form`, `terms`), else `other`. Roles `other` are not fetched.
4. **Cap and order (P-3)**: at most `CONFIRM_MAX_PAGES` (default **5, counting the intro page**, so up to 4 siblings) in the fixed role order `eligibility`, `apply`, `funding`, `documents`; within a role by document order in the page; ties by URL. Siblings beyond the cap are recorded `skipped_cap`.
5. The language keyword table lives in `app/data/reference/keywords.py` (English now; German, Hungarian, Italian, Arabic added in B7).

**Step changes** in `services/record_confirmation.py::_process_record/_extract`:
- After the intro page is fetched (existing code), build the sibling list from its HTML, fetch each through the same `fetch` callable (so the robots gate of B4 applies automatically), paced by `_delay(source)`. A failed sibling fetch is recorded (`record_page.outcome`, `last_reason`) and never aborts the record: the set is partial.
- Page text for every page comes from the existing `load_html` (entities decoded; research R-2).
- **One extraction call per record (P-2)**: the prompt text is the pages concatenated in `position` order, each introduced by a fixed line `=== PAGE <n> (<role>) <url> ===`; the total is limited by `confirm_model_input_chars`. Pages are added in priority order until the next would exceed the limit; a page that does not fit is recorded `skipped_size` (not truncated, not shown to the model). A single page longer than the limit is cut as today and flagged `truncated`, which blocks promotion (rule unchanged, D-6).
- **Per-page grounding**: `ground_facts_for_set(pages, extracted)` runs the existing `quote_is_grounded` against each page's own text (never against the concatenation, so a quote spanning a marker cannot ground) and records the first page that contains the quote as the fact's `evidence_url`. A requirement is grounded when its quote is grounded in some page and `_value_in_quote` holds against that quote. The deadline and the closing sentence work the same way.
- **Partial-set rule (D-6)**: `qualification` is unchanged; it already needs a grounded deadline and a grounded eligibility. A missing or skipped page cannot supply a fact, so a partial set promotes only if both facts are grounded from pages that were fetched in full.
- **Unchanged set (FR-PAGES-6)**: `page_set_fingerprint` = hash of the ordered page fingerprints; if equal to the stored one and the last state was `not_qualified`, no model request is made (extends the 004 same-page check).
- **Indexing (FR-PAGES-7)**: each fetched page is indexed through the existing `index` callable with the existing replace-by-generation rule; the intro page stays the record's `official_scholarship_url`; the set is in `record_page`.
- **Write path**: `scholarship_repo.store_confirmed_facts` gains an optional `evidence_url` per fact and the page rows; `promote_to_verified` is untouched (single writer, re-checks from stored data).

**`dry-run` extension (SC-004)**: for each record with a found page, fetch the intro page (one HTTP request), build the sibling list and print `{record, siblings, roles, missing facts the roles could supply}`; no model request. The owner runs it after the deploy and before `run`.

### Story 2 (P1, batch B2): the AZS miss and expiry

1. **Probe (P-5)**: `record_confirmation probe --html FILE --url URL` loads the file, builds the prompt exactly as the step does, makes one generate request under `llm_priority(Priority.BACKFILL)` through the gate, prints the raw JSON, then for each requirement `{category, value, quote_in_page, value_in_quote, grounded}` and the first failing reason. It opens no database session. Saved fixtures: `tests/fixtures/hec/azs_intro.html` (the intro page), `azs_eligibility.html`, `azs_how_to_apply.html`, saved from the fetches of 2026-12-09 (research R-1, R-2).
2. **Unit tests per hypothesis** (fake provider replies, no model): H1 `value="Pakistani"`; H1b `value=["Pakistan","Azad Jammu and Kashmir"]`; H2 `category="other"`; H3 `requirements=[]`; H4 the quote with `“`/zero-width/`AJ&amp;K` variants. Each test states the grounding result expected **today**; the fix batch changes exactly the failing ones.
3. **Fix scope** (only what the probe confirms): (a) if H1: a value counts as "in the quote" when `lookup_alias(value)` equals `lookup_alias(a country name found in the quote)` (the 004 table), and for a list every item must satisfy this or be literally in the quote; (b) if H2/H3: the prompt gains one sentence that a quota or nationality statement is a requirement (category `nationality` for nationalities, `eligibility` for degree levels), with a pinned prompt test; (c) if H4: whitespace/zero-width normalisation in `_normalize` (NFKC, drop U+200B/U+200C/U+200D/U+FEFF), applied to both quote and page. **No change lowers the 1.0 threshold or accepts a paraphrase**; a regression test feeds a paraphrase and expects Unknown.
4. **Expiry (P-14)**: in `store_confirmed_facts`, after a grounded `date` is stored, call the existing `compute_lifecycle_status` with the record's real fields and `_write_lifecycle`-equivalent repository write (the lifecycle repository path that `expire_by_deadline` uses), so a past stated deadline expires the record in the same transaction whether or not it is promoted (FR-FACT-2). A new daily scheduler job `deadline_sweep` runs the same rule for **every** non-terminal record with a stored deadline, with no fetch and no model; it is idempotent and logs the count. `closed`/`expired` stay terminal; a failed fetch or provider outcome never calls it (unchanged rule). `verification_status` and lifecycle then agree (FR-FACT-3): a `verified` record may be `expired`.
5. **Eval**: `record_trust` gains three cases (AZS short statement, intro-plus-siblings, paraphrase-must-fail); the gate threshold stays 1.0.

### Stories 9 and 10 (P2, batch B3): throttle, ordering and URL identity

**Background order (P-7)** — no gate change (research R-10). One scheduler cycle runs, in this order, within each tick: (1) the monitoring check of **live** sources that are due, ordered by time overdue; (2) the confirmation step, ordered by (records whose stored or listed deadline is nearest in the future and not past) then (oldest attempt first); (3) the first check of newly activated sources, in `activation_queue.priority` order (a never-checked source is simply sorted after live due sources inside step 1's selection); (4) candidate validation (existing). Because the tick already runs these steps in sequence, the change is a deterministic `ORDER BY` in two selections and one sort key; it adds no new share numbers.

**Activation by measured headroom (P-7, FR-THROTTLE-2)**: `activation_step` runs after monitoring in each tick: `spare = mean over the last 7 budget days of max(0, background_allowance − allowed_generate_background)` from the ledger, and `per_source = mean generate calls per live source per day over the same days` from `llm_usage` rows with a `source_id` (measured, B1). Sources activated this period = `floor(spare / per_source)` when 7 days of measured rows exist; **until then (bootstrap) at most 1 source per 7 days**. The bootstrap number is a safety default chosen by this plan (conservative, because nothing is measured yet); it is a setting (`ACTIVATION_BOOTSTRAP_PER_WEEK`) and listed under "Decisions". An operator `activate` with an acknowledgement overrides (audited).

**Status handling**: a queued source is a registry row with `status = pending` (existing value; connectors already refuse non-`active` sources) plus an `activation_queue` row. Moving to `active` is the only change at activation.

**Yield rule (FR-THROTTLE-3)**: the activation step reads the measured spare capacity; it never reserves calls ahead of live monitoring. Live monitoring and the user-facing reserve are unaffected by construction.

**Tier independence (FR-THROTTLE-4)**: the formulas read the configured allowance and reserve; no branch tests "free" or "paid". A test runs the simulated 12-calls-a-day and 60-a-day worlds with the same code.

**URL identity (story 10, P-13)**: new `scholarship_repo.find_by_page_url(db, url)` replaces the use in `url_match`: (1) normalise the URL (scheme, host without `www.`, path without trailing slash, no fragment; query kept); (2) if the URL's host+path equals a registry source's host root or its `listing_page_url`, return `identity = source_page` and no record; (3) look in `record_page.url` and `scholarships.official_scholarship_url`; exactly one scholarship → `own_page`; more than one → `ambiguous` and no record; none → proceed as today (new URL). The function never raises on a duplicate. `get_by_official_url` is kept for its other callers but its single-row assumption is documented and tested (a test with two rows proves no 500 reaches the route).

### Stories 4, 7 (robots part) and 8 (P2, batch B4): jurisdiction, robots, coverage

**Jurisdiction (P-8)**: columns and migration per data-model.md; Pydantic schemas gain optional fields; approval validates `level` against the four values and `region_code` against a committed ISO 3166-2 table **only for the countries the packs need** (PK, DE, HU, IT, SA first; any other code is accepted as text matching `^[A-Z]{2}-[A-Z0-9]{1,3}$` and flagged `unverified_region` — no invented list). `supranational` sources have `country_code NULL`. Institution sources: approval creates or links a `universities` row by `(name_key, country_code)` (the 004 `core/names.py` key); `POST /discovery` and the confirmation step set `scholarships.university_id` from the source's `institution_id` when the record came through an institution source (never inferred from names).

**Robots gate (P-6)** — new `app/sources/robots_gate.py` (pure parsing in `core/robots.py`):
- Product token `ScholarshipAIAssistant`; a real contact page or address is required (`BOT_CONTACT_URL` setting, owner action; research R-7). Missing → startup warning, and import pre-checks fail with `bot_contact_missing`; existing registry sources keep being fetched (no regression), with the warning.
- `allowed(db, url, now) -> Decision(allowed, reason, crawl_delay)`: loads `source_robots` for the host; if absent or expired, fetches `https://<host>/robots.txt` through `safe_get` (size cap 64 KB, 10 s timeout) and stores the verdict. Mapping (RFC 9309): 2xx with rules → `rules`; 4xx → `none_4xx` (allow); 5xx, timeout, DNS → `unreachable` (disallow temporarily); a challenge page (HTML body with a known bot-challenge marker, or 403/429 on `/robots.txt` with `Server`/body marking a challenge) → `blocked_challenge` (not fetchable automatically; **never bypassed**).
- **Policy (D-5 A)**: a *candidate or newly approved source with no verdict* is **not fetched** until a verdict is read; an *active source* whose refresh fails keeps its last good verdict for `ROBOTS_STALE_MAX_DAYS` (default 7) and is then paused with outcome `robots_unavailable` (not a site failure). A path disallowed for the product token (falling back to `*`) is never requested; the check outcome is `robots_blocked`.
- **Crawl delay**: `max(source min_request_delay_seconds, crawl_delay)`.
- **Where applied**: one function `fetch_allowed_page(db, source, url)` wraps `safe_get` for registry fetches: `official_fetch.py` (listing), the confirmation step's `fetch`, the page-set siblings, the import pre-check, and the directory fetch. A static test lists every `safe_get` call site under `app/` and fails if a registry fetch bypasses the wrapper (the same style as `test_verified_single_writer`).
- The three seed sources with `discovery_role = false` stay off (R-2); FR-PROC-4 forbids enabling them before this gate is live.

**Coverage (P-16)**: `compute_coverage_summary` is rewritten over the same inputs plus the new outcomes. A source is **fetched OK** when its latest `source_fetch_log` row inside `freshness_window_days` (or the default) has `status = ok` and `outcome IS NULL OR outcome IN (unchanged, rules)` and (`outcome` in those two **or** `items_found IS NOT NULL`); rows with `deferred`, `robots_blocked`, `robots_unavailable`, `blocked_challenge` or `provider_*` do not count as fetched. Countries, regions, institutions (distinct `institution_id`) and providers (distinct sources of type `provider`/`foundation`/`ngo`) "covered" are computed from fetched-OK sources only. The old counts are returned in `legacy_counts` (N-4). The text field `measured_note` is fixed.

### Story 6 (P2, batch B5): roles, queue, cross-check, per-source budget

- **Roles (P-10, research R-6)**: `role_assignment`; the server command `python -m app.services.reviewer` (owner connection; audited `role.grant`/`role.revoke`); dependencies `require_reviewer_or_operator` and `reviewer_may_decide(db, user, candidate)` in `app/api/deps.py` / `app/services/reviewer.py`. `users.is_operator` and 010's six operator-only capabilities are untouched.
- **Approval path**: the existing route keeps its path; the body gains the optional fields of api-delta.md. Cross-check implemented once in `app/services/source_approval.py` (a new module; the route stays thin): normalised domain equals `host_key`; country equals the candidate's; ccTLD table flag; the 010 public-host rule; duplicate → 409 `existing_source_id`. Before 006 the route text documents a 409 for a duplicate domain; the first task writes the test that shows whether today's code maps it (the audit's "would be a 500" was read, not run).
- **Reviewer outcome (P-10)**: a reviewer-approved source is created `status = pending`, `discovery_role = false`, `verification_role = false`, `reliability_level = low`; the operator raises them with the existing operator CLI/route. This keeps FR-GOV-2 ("no role other than operator may change trust fields") true. The owner may change this default; it is flagged in "Decisions".
- **Per-source budget (FR-SRCRULE-3)**: the gate's `acquire` reads the active `llm_source(source_id)` scope; if the source has `llm_daily_budget` (or weekly) and `llm_source_ledger.allowed` for the day (or the last 7 days) has reached it, the request is **deferred** (event `deferred_source_budget`), never failed, in the same transaction and advisory lock as the global ledger. A call with no source scope, and a source with no budget, behave as today.
- **Rules**: `source_rules set` gains `--budget/--weekly-budget`; enabling deterministic rules is unchanged (003, parity check, owner approval). `robots_checked` is derived from `source_robots` plus a recorded review, never set by hand (FR-SRCRULE-5).

### Story 5 (P2, batch B6): directories, packs, bulk import

- `import_directory` and `seed_pack` per data-model.md; routes and CLI per api-delta.md.
- **Parsers (P-9)**: `html_list` is declarative: `{item: <css>, name: <css or attr>, link: <css+attr>, region: <css, optional>}` validated by a Pydantic schema and executed with `beautifulsoup4` (the same engine `rule_extract.py` uses; no new dependency, no code in data). `csv` accepts `name,url,country_code,region_code,level` columns; the CSV text is posted, validated, size-capped (e.g. 2 000 rows per import, a setting), and never stored as a file.
- **Pre-checks** (all deterministic, in this order; first failure sets `import_rejection`): scheme `http`/`https`; public host (010 `static_hostname_rule` plus the per-hop DNS check of `safe_get`); denylist; `host_key` not in `source_registry.domain` and not already a candidate; reachability (one GET through the robots gate, redirect hops checked); robots verdict recorded; terms link found by the fixed link-text set (recorded as `found_link`, never as a conclusion).
- **Priority**: `priority = (pack.order_rank * 1_000_000) + (institution-level before national) * 100_000 + row index in the directory`, so the order is the owner's pack order, then document order; no number is invented beyond this encoding, and ties break by `host_key`.
- **Cap and idempotence**: `IMPORT_MAX_ROWS_PER_RUN` (default 500, a setting) and a re-import updates `precheck` for existing candidates and creates none (unique `host_key` among `pending`).
- **Candidate-only guardrail**: `tests/services/test_import_candidate_only.py` parses `app/services/source_import*.py` and `app/sources/import*.py` and fails on any call to `source_repo` registry writes or any import of the approve service.
- **Real directory content (P-9, R-4)**: the first four packs are built from **owner-supplied CSVs**; HEC's page supplies institution **names** and provinces for pack 1, not hosts. The plan does not depend on any directory that research could not read. The owner approves the directory list (and supplies CSVs) before any import task runs (spec D-4).
- **Pack review** (`POST /sources/packs/{id}/review`): approving a pack calls the single-approval service for each included candidate (so the cross-check, decision snapshot, audit row and activation queue are identical to a single approval); exceptions are recorded on the pack.

### Stories 11–13 (P3, batch B7): languages, query dimensions, follow-ups

- **Unicode grounding (P-11)**: new `app/core/text_norm.py` with `normalize_text(s)`: NFKC, remove U+200B/U+200C/U+200D/U+FEFF and soft hyphens, case-fold, collapse whitespace. `fact_grounding._normalize` and `ground_check`'s tokeniser use it. `ground_check._WORD_RE` becomes Unicode-aware `[^\W_]+` and the "3 letters" rule applies only to scripts written with spaces between words and Latin; for Han, Hiragana, Katakana and Thai the check uses overlapping character bigrams. Because `quote_is_grounded` first requires the **whole quote to be a substring** of the page after this normalisation, a quote with one changed word fails whatever the tokeniser does; the tokeniser change only stops non-Latin text from being unfit for the 1.0 overlap test. The 3-letter rule for Latin is kept, so every existing grounding test must pass unchanged (regression gate).
- **Dates (FR-LANG-2)**: `parse_dates` gains per-language month tables in `app/data/reference/months.py` for the packs' languages (German, Hungarian, Italian, Arabic Gregorian month names used in Saudi Arabia) plus the numeric `YYYY年M月D日` form and the Hungarian year-first form `YYYY. <month> D.`; Hijri dates, Arabic-Indic numerals not matched by a table and any ambiguous numeric form stay rejected (ADR-0017). A language is **supported** when its table, its keyword list and its fixture tests exist; `GROUNDING_LANGUAGES` (default `en`) lists them, and the activation route/step refuses a source whose `language` is not in it (FR-LANG-4).
- **Keyword lists**: `app/data/reference/keywords.py` per language; `detect_candidate_links` selects the list by the *page's source language* (the source row's `language`); the 5-per-fetch cap and denylist are unchanged.
- **Query dimensions (P-12, D-8 A)**: `services/discovery_query.py` (new, pure) builds the plan from the request: `country` → ISO code via the 004 table; `level`, `region_code` filter sources; `university` filters through `institution_id` and `universities.name_key`; `funding_type`, `intake`, `deadline_from/to`, `requirement_keys` filter stored records; a dimension with no data returns `not_covered`. **No search channel is built.** The contract of the future channel is written down so that it can be added without redesign: input `(query text, country_code?, level?)`, output **candidates only** (`CandidateSource` rows with `signals.origin = "search"`), at most 5 per run (same as ADR-0005), audited, never a record or a fact, provider chosen by the owner (§47 ⚠️ 6-9); it requires a dated ADR-0005 amendment at that time.
- **Off-domain hosts (D-9, P-18)**: `additional_official_hosts` entries `{host, path_prefixes}`; `find_detail_link` accepts a link on such a host only when the path starts with one of its prefixes; the host must be of the *same organisation* (option A, recorded in `note`) or itself an approved registry source (option B). EACEA's 11 `listed` records are re-run after the owner adds the programme hosts; nothing is added by default.
- **EACEA failure report**: `fetch_failure_report` groups `source_fetch_log` failures for a source and window by cause class derived from `status`, `http_status` and the `error` text prefix (`timeout`, `http_4xx`, `http_5xx`, `connection`, `tls`, `blocked_challenge`, `robots`, `other`), prints counts and rates before and after. No target rate.
- **Three robots reviews (FR-FOLLOW-3)**: the robots gate reads DAAD (`www2.daad.de`), Stipendium Hungaricum (`stipendiumhungaricum.hu`, robots 200, allowed for `*` on 2026-12-09) and KAUST (`www.kaust.edu.sa`) and stores the verdicts; the owner records a decision per source with `source_review record`; none is enabled by this plan.
- **Listing segments (D-10, P-15)**: `source_fetch_log.content_chars` records the offered length from B7 on; segmentation is built only if the first measured run shows a listing over the 20 000-character cut. The design (split at card boundaries found by the existing anchor/`li`/`article` structure, at most `LISTING_MAX_SEGMENTS` calls, a coverage gap `listing_truncated` when the cap is reached) is specified here and implemented in B7 **only if** `content_chars > cut` is observed in the 004-era data the owner can read; otherwise the item closes with the measurement.

## Interface summary

See [contracts/api-delta.md](contracts/api-delta.md). New or changed: `GET /monitoring/usage`, `GET /coverage` (additive + redefinition), `GET /sources/candidates` (narrowed + additive), approve/reject (cross-check, reviewer limits), `GET /sources/activation-queue`, `POST /sources/{id}/activate`, robots/terms routes, directories and import routes, pack review, `POST /scholarships/match-url` (`identity`), `GET /scholarships/{id}` (`official_pages`), `POST /discovery` (dimensions). New commands: `record_confirmation probe`, `llm_usage_report`, `reviewer`, `source_hosts`, `source_review`, `fetch_failure_report`, `source_import`. New scheduler jobs: `deadline_sweep`, `activation_step`.

## Migration statement

Seven additive revisions, chained from `d7f3a1b8c906`: B1 (`llm_usage`), B2 (`record_page`, three `evidence_url` columns, three `record_confirmation` columns), B3 (`activation_queue`), B4 (`source_registry` jurisdiction/terms/language columns, `universities` columns, `source_robots`), B5 (`role_assignment`, `candidate_sources.country_code/decision`, `llm_source_ledger`, two budget columns), B6 (`import_directory`, `seed_pack`, `candidate_sources` import columns, the `host_key` back-fill), B7 (`additional_official_hosts`, `source_fetch_log.content_chars`). **Backward compatible**: every new column is nullable or defaulted; old code ignores them. **Rollback**: the application is rolled back first (the one-command deploy's existing rollback), then `alembic downgrade` of the revisions in reverse (each downgrade only drops new objects; no data is lost because no existing column changes). **Data steps**: B4 fills five registry rows; B6 fills `host_key` for existing candidates (2 pending in production). Both idempotent, tested on a fixture of the 2026-12-08 shape (5 sources, 2 candidates). **Privileges**: the role script grants the app role `SELECT, INSERT` on `llm_usage` (plus `DELETE` for retention), `SELECT, INSERT, UPDATE, DELETE` on `record_page`, `llm_source_ledger`; `SELECT, INSERT, UPDATE` on `activation_queue`, `source_robots`, `import_directory`, `seed_pack`; **`SELECT` only** on `role_assignment`; post-deploy check 21 asserts these with `has_table_privilege`, nothing written.

## Quota projection (estimates; every ingredient is named, nothing is production data)

| Item | Calls | Basis |
|---|---|---|
| One record confirmed, page set | **1 generate + 1 embed per page** | one extraction request per record (P-2); embeds have no allowance (research R-5). The embed calls are counted, not limited |
| 53 records not yet confirmed (69 records − 16 confirmation rows, spec facts) | about 53 generate calls | at the backfill share of 6 a day: about 9 days (estimate; 004 expected about 10 days for 57 records) |
| HEC listing | 37 program cards (public page, 2026-12-09) | the number of HEC records is not stated in the spec facts; the cards give an upper bound on programs |
| Onboarding one source with *k* records | **1 listing call + k confirmation calls** once, then about 1 call per due check | e.g. k = 20 → 21 calls → about 4 days of the backfill share (estimate) |
| Probe | 1 generate | once, on the developer key |
| Import | **0** | deterministic |
| Token measurement | **0** | observes only |

What is **not** claimed: how many sources the free tier can hold. The activation limit is computed from measured spare capacity and measured calls per source (P-7), and starts at 1 source per week until seven days of measurement exist. The first measured week is the real input for the paid-tier decision (spec O-1).

## Project Structure

### Documentation (this feature)

```text
specs/006-source-coverage-at-scale/
├── spec.md           # decisions D-2..D-13 recorded
├── plan.md           # this file
├── research.md       # R-1..R-13
├── data-model.md
├── contracts/api-delta.md
├── checklists/requirements.md
└── tasks.md          # NOT written here (/sp.tasks, next)
```

### Source code (additive unless marked)

```text
backend/app/
├── core/{llm.py (changed), llm_usage.py, robots.py, text_norm.py, config.py (changed)}
├── services/{llm_usage.py, source_approval.py, reviewer.py, source_import.py, discovery_query.py, activation.py,
│            fetch_failure_report.py, source_hosts.py, source_review.py, record_confirmation.py (changed),
│            fact_grounding.py (changed), coverage.py (changed), llm_budget.py (changed: source budget)}
├── sources/{robots_gate.py, import_parsers.py, connectors/official_fetch.py (changed)}
├── tools/{find_sibling_pages.py, find_detail_link.py (changed), ground_check.py (changed), detect_candidate_links.py (changed)}
├── data/{reference/{months.py, keywords.py, regions.py}, repositories/{llm_usage_repo.py, record_page_repo.py,
│        source_repo.py (changed), scholarship_repo.py (changed)}}
├── models/{llm_usage.py, record_page.py, activation_queue.py, source_robots.py, role_assignment.py,
│          import_directory.py, seed_pack.py, source.py (changed), scholarship.py (changed)}
├── api/{sources.py (changed), monitoring.py (changed), coverage.py (changed), scholarships.py (changed), deps.py (changed)}
├── workflows/{url_match/graph.py (changed), source_monitor/graph.py (changed)}
└── scheduling/scheduler.py (changed: deadline_sweep, activation_step)
backend/migrations/versions/  # seven new revisions
backend/scripts/post_deploy_check.py (checks 20-29); scripts/deploy/ (unchanged procedure, new checks only)
backend/tests/{fixtures/hec, fixtures/robots, fixtures/directories, fixtures/lang, tools, services, api, data, core, workflows, scheduling, migrations, infra, evals}
```

## Batches (each fits one worker session on the low-memory machine: targeted tests only; the manager runs the full suite on a temporary branch)

| Batch | Stories | Priority | Contents | Targeted test directories | Why this place |
|---|---|---|---|---|---|
| **B1** | 3 | P1 | `llm_usage` table and revision, wrapper hook, `llm_source` scope, usage route and CLI, prices settings, fake provider with usage, post-deploy checks 22, 23 | `tests/core`, `tests/services/test_llm_usage*`, `tests/api/test_usage*`, `tests/migrations` | Everything later (throttle, per-source budget) reads it; it is the paid-tier input |
| **B2** | 1, 2 | P1 | `find_sibling_pages`, `record_page`, page-set extraction and grounding, `evidence_url`, `probe`, hypothesis tests, expiry in the step and `deadline_sweep`, fixtures, `record_trust` cases, dry-run extension | `tests/tools`, `tests/services/test_record_confirmation*`, `tests/services/test_fact_grounding*`, `tests/scheduling`, `tests/evals` | Unblocks `verified` for HEC |
| **B3** | 9, 10 | P2 | order in the monitoring and confirmation selections, `activation_queue`, `activation_step`, headroom formula, operator routes, `find_by_page_url`, `url_match` fix | `tests/workflows`, `tests/scheduling`, `tests/api/test_url_identity*`, `tests/services/test_activation*` | **Must precede any activation or import** (FR-PROC-4) |
| **B4** | 4, 7 (robots), 8 | P2 | jurisdiction columns and migration, `universities` columns, `core/robots.py`, `robots_gate`, `source_robots`, enforcement wrapper and the static `safe_get` test, new outcomes, coverage rewrite, check 24, 26 | `tests/core`, `tests/sources`, `tests/services/test_coverage*`, `tests/data`, `tests/migrations` | Robots must be live before the three sources or any import; coverage must be honest before numbers grow |
| **B5** | 6, 7 (rest) | P2 | `role_assignment`, reviewer command and dependencies, queue narrowing, approval cross-check service, reviewer outcome rules, per-source budget in the gate, `source_rules --budget`, terms route, check 25 | `tests/api/test_sources*`, `tests/services/test_source_approval*`, `tests/core/test_llm_gate*`, `tests/services/test_reviewer*` | Needed before bulk candidates exist |
| **B6** | 5 | P2 | `import_directory`, `seed_pack`, candidate columns and `host_key` back-fill, parsers, pre-checks, import route and CLI, pack review, the candidate-only guardrail test | `tests/services/test_source_import*`, `tests/api/test_directories*`, `tests/sources`, `tests/migrations` | After B3 (throttle), B4 (robots), B5 (queue) |
| **B7** | 11, 12, 13 | P3 | `text_norm`, Unicode `ground_check`, month tables, keyword lists, language gate, `discovery_query`, `additional_official_hosts`, `source_hosts`, `fetch_failure_report`, `source_review`, `content_chars`, conditional listing segmentation, checks 27–29, deploy and runbook records | `tests/tools`, `tests/services`, `tests/api`, `tests/infra`, `tests/scripts` | Gate for non-English sources; P3 |

**Batch rules** (from 004's lessons): each batch ends with a targeted run on the developer machine, then the manager pushes it to a temporary branch for the full suite, `pip-audit` and the eval gate on Linux/Postgres 16 before it reaches the feature branch; a partial run is never reported as the whole; a test double that hides real behaviour is corrected when production differs (the fake Qdrant lesson).

## Rollout

1. Merge batches to `main` one at a time via the feature branch, each green in CI. B1 and B2 first (P1); the owner may deploy after B2 alone if wanted, because each batch is backward compatible and its revision chains in order.
2. **Before any deploy, owner actions**: (a) run the research R-5 ledger query and the R-5b expiry query (read-only) and send the results; (b) supply a real `BOT_CONTACT_URL` (R-7); (c) approve the directory list and supply the CSVs for pack 1 (spec D-4); (d) decide the three open plan decisions below.
3. **Deploy with `deploy.ps1`** (one command, stops at the first failure); migrate and recreate containers back to back; the role script is re-run; post-deploy checks 1–29.
4. After the first deploy: run `record_confirmation dry-run` (reports siblings per `not_qualified` record), then `probe` once on the AZS fixture with the developer key, then `run`.
5. Seven measured days later the owner reads `GET /monitoring/usage` / `llm_usage_report`: that report is the paid-tier decision input (O-1).
6. Activate sources only through the queue; enable DAAD, Stipendium Hungaricum or KAUST only after the robots gate has stored their verdicts and `source_review record` exists.
7. Record the result in the runbook as the "006 deployment record".

## Risks

| Risk | Blast radius | Mitigation |
|---|---|---|
| The Developer API does not return `usage_metadata` for our key (SDK text is contradictory, R-3) | Token view empty; paid-tier input missing | Rows are stored as unmeasured, never 0; check 23 detects it on the first call; fallback is to read tokens from the provider's dashboard once and note it, not to estimate silently |
| A sibling page carries a *different program's* deadline (a shared "How to Apply" template) | A wrong deadline grounded | The rule keeps siblings inside the program's own directory; the quote must contain the date; a deadline conflict between pages marks the record `conflicting` (existing policy) |
| Robots gate fails closed and stops live monitoring | Coverage drops | Active sources keep the last good verdict for `ROBOTS_STALE_MAX_DAYS`; outcome `robots_unavailable` is not a site failure; a kill switch `ROBOTS_ENFORCEMENT=off` exists for the owner for a stated time and is logged at start-up |
| Bot challenges on official directories (MUR, EQAR) | The import yields fewer entries than hoped | They are classified `blocked_challenge` and never circumvented; owner CSV is the path; the plan does not depend on them |
| Free tier cannot cover onboarding more than one source a week | Slow expansion | By design: the activation limit is measured; the owner sees the queue and the estimated days; the paid-tier decision is theirs |
| Unicode grounding loosens a check by accident | A false fact grounded | Quote must still be a verbatim substring after NFKC; a paraphrase and a one-word change are test cases in every language fixture; the 100% regression of existing grounding tests is a gate |
| Reviewer role abused | A low-trust source enters the registry | Reviewer-approved sources start with roles off, `low` reliability and the activation queue; every decision is audited with a snapshot |
| `GET /sources/candidates` narrowing breaks an existing client | A student-facing call returns 403 | No known client (backend-only, 008 not built); listed as N-3 for the owner; the previous behaviour exposed no student data but did expose operator data |

## Decisions (plan decisions; need the manager or owner to confirm)

| # | Decision | Status |
|---|---|---|
| P-1 | Program path = directory of the found page; role by slug-or-text keyword; PDFs never fetched | Proposed (manager) |
| P-2 | One extraction request per record over the page set, quotes grounded per single page | Follows D-6 |
| P-3 | `CONFIRM_MAX_PAGES = 5` **including** the intro; role order eligibility, apply, funding, documents | Resolves an ambiguity in D-6 (see N-8) |
| P-4 | Embed tokens unmeasured, chars measured; thinking tokens stored separately | Follows R-3; N-1 |
| P-5 | `probe` command: one real request on the developer key to prove the AZS cause | **Needs owner OK to spend one request** — **Decision (2026-12-09):** Approved (manager, delegated, 2026-12-09): spend one free-tier generate request on the AZS probe. |
| P-6 | robots policy (RFC 9309 mapping, stale 7 days, challenge = not fetchable, kill switch) and `BOT_CONTACT_URL` | Follows D-5 A; **contact URL needs the owner** — **Decision (2026-12-09):** `BOT_CONTACT_URL` = https://github.com/shahzaibkhan2625-tech/scholarship-ai-assistant (owner's public repository; the owner may change it later). B4 adds `docs/bot.md` describing the crawler (product token `ScholarshipAIAssistant`, what it fetches, robots.txt obedience, how to ask for exclusion) and the contact URL then points to that file on `main`. |
| P-7 | Ordering only; activation by measured headroom; bootstrap `ACTIVATION_BOOTSTRAP_PER_WEEK = 1` | **The number 1 is the plan's safety default; owner may change** — **Decision (2026-12-09):** Approved: `ACTIVATION_BOOTSTRAP_PER_WEEK` = 1 until 7 measured budget days exist. |
| P-8 | Level values and ISO 3166-2 handling as specified; no invented region list | Follows D-2 A |
| P-9 | Owner CSV is the primary real data path for packs 1–4 | Follows R-4 |
| P-10 | Reviewer-approved sources start with roles off and `low` reliability | **Owner may prefer reviewers set trust fields; flagged** — **Decision (2026-12-09):** Approved: reviewer-approved sources start pending, roles off, reliability low; only the operator turns them on. Owner context: reviewers may be team partners; final trust stays with the operator. |
| P-11 | NFKC + zero-width stripping; script-aware tokens; supported languages are those with tables and fixtures | Follows D-4's languages |
| P-12 | No search channel; contract written | Follows D-8 A |
| P-13 | `identity` outcomes for match-url | Follows D-12 |
| P-14 | Expiry in the confirmation step and a daily source-independent sweep | Follows FR-FACT-2 |
| P-15 | Segment listings only if `content_chars` shows a listing over the cut | Follows D-10 |
| P-16 | "Fetched OK" definition for coverage | Follows FR-COVERAGE-1 |
| P-17 | `BOT_CONTACT_URL` required for third-party directory import | Follows R-7 — **Decision (2026-12-09):** `BOT_CONTACT_URL` set as under P-6 (2026-12-09). |
| P-18 | Off-domain hosts: option A for same-organisation hosts, B otherwise | Follows D-9 |
| P-19 | Sibling pages that state different deadlines: a deterministic phrase scan over every fetched page of a set. The model's extracted deadline (grounded by the ADR-0017 quote check) is the only value that can be promoted; the scan never supplies or picks a date, it can only block promotion. It reads dates (with the existing parser) only from sentences containing "deadline", "last date", "closing date", "apply by" or "applications close" (English now; other languages with B7). Ladder: (1) every scanned date equals the model's date, or no phrase match: no conflict; (2) a scanned date that is past AND at least 9 months before the model's date is an old cycle: ignored and counted `sibling_deadline_old_cycle_ignored`; nothing else is resolved automatically; (3) any other different date: the existing `conflicting` path, no promotion, reason `sibling_deadline_conflict`, both values kept with page URL and quote for a later human review (no new table, no reviewer UI). | **Decision (2026-12-10, manager):** option A. The model picks, the rule only vetoes, deterministic auto-resolution first, a human only for what stays unresolved. Why: no extra model call, no model decides promotion, every error fails toward `listed`. Revisit option B (the model also returns other deadlines) on the paid tier if the measured conflicts are high. **Added 2026-12-10 (manager, after the B2 report):** the veto also applies when the grounded answer is not a date (`rolling` or `not_applicable`) and a page of a multi-page set states a deadline date: no promotion, `sibling_deadline_conflict`, both values kept. With no extracted date there is nothing to measure an old cycle from, so any stated date, past ones included, blocks. A single-page record is unchanged. **Added 2026-12-14 (manager, after the B2 verify run):** `"application closes"` is a deadline phrase too (the singular wording "The application closes on ..." is common; the list is now deadline, last date, closing date, apply by, applications close, application closes). Accepted as is: a `rolling` answer plus an old past date on a sibling page goes to `conflicting` (fails toward `listed`, and is counted in `sibling_deadline_conflict`). |

## New deviations from the Blueprint, PRD and ADRs found during planning (FR-PROC-2: the manager records them when 006 ships)

| # | What the source says | What the research found | Proposed handling |
|---|---|---|---|
| **N-1** | Spec FR-TOKEN-1: embed output tokens recorded as "zero where the provider reports none" | The Gemini Developer API embed reply carries **no** token count; the SDK marks every usage field "Gemini Enterprise Agent Platform only" (R-3) | Embed rows: chars measured, tokens NULL and `measured = false`; FR-TOKEN-2 ("never zero") wins; spec text amended at close-out |
| **N-2** | Blueprint §50 ⚠️ 5 and 004 follow-up: `get_by_official_url` "returns the first record" | The code uses `.scalar_one_or_none()`; with 2+ rows it raises `MultipleResultsFound`, uncaught in `url_match` (R-8) — likely a server error, not a wrong record. Not run against production | Fix in story 10 covers both; Blueprint wording corrected at close-out |
| **N-3** | FR-DISC-8 and A17/A22 list six operator-only capabilities; the candidate **list** is not among them | `GET /sources/candidates` is open to every signed-in user (R-9) | Narrow to operator or reviewer in B5; a contract change recorded in PRD FR-DISC-8 |
| **N-4** | PRD FR-COV-1/KPI-1/KPI-2 and the roadmap row ("counts only sources actually fetched") | The meaning of "checked" and "covered" **changes** (not an ADR contradiction; it is the requirement) | `legacy_counts` returned beside the new counts at the first deploy |
| **N-5** | ADR-0016 / `web_fetch`: a User-Agent is sent | Its contact URL is `https://example.invalid/bot` (R-7); robots matching and site-operator contact need a real token and contact | `BOT_CONTACT_URL` setting; owner supplies it |
| **N-6** | Spec (from the brief): sibling pages are "Eligibility Criteria", "How to Apply", "Related Documents" | The live nav has "Downloads", "Terms & Conditions", "Financial Support", "Scholarship Award Process" and varying texts; link text and slug often disagree (R-1) | Rule matches slug **or** text; `documents` role defined by `download|document|form|terms` |
| **N-7** | ADR-0017 decision 2: "a record's own page" (singular), found only from listing anchors | Two HEC cards point at non-`default.aspx` pages; programs are nested (`lao/AZS`) | Program path = directory of the found page; ADR-0017 gets a dated amendment (not a replacement) |
| **N-8** | Spec D-6: "cap 5 pages per record" | Ambiguous whether the intro counts | Plan: 5 **including** the intro (up to 4 siblings); setting `CONFIRM_MAX_PAGES` |
| **N-9** | Spec D-4 (and the brief): packs from "official directories" | Of six candidate directories only HEC's list was reachable and readable, and it carries **names without URLs**; two sit behind bot challenges; HRK was in maintenance (R-4) | Real pack content = owner CSVs; the importer is built and tested on fixtures; directory approval stays an owner action |
| **N-10** | Spec FR-GOV-2 / D-3: reviewer "limited to deciding queue items" | Approval writes trust fields (`reliability_level`, roles, rules) from the request | Reviewer approvals ignore those fields and create a low-trust, roles-off source (P-10) |
| **N-11** (closed 2026-12-09: the owner's ledger result confirms the explanation, see research R-5) | Spec "Why" and the manager note: the 14 background calls on 12-06 | The code agrees that embeds have no allowance (R-5), but the ledger query has not been run | Owner runs R-5; capacity arithmetic in this plan uses formulas, not the "about 12" shorthand |
| **N-12** | T649(h) and spec.md:302: sibling pages stating two different deadlines mark the record `conflicting` under the existing rules; "no model decides" | One extraction request returns one `deadline` and the system instruction is unchanged (T645), and the existing policy only compares the stored deadline with the new one: nothing could see the second date (found 2026-12-10 during B2) | The phrase scan of P-19. Also decided 2026-12-10: (1) `tests/scheduling/test_scheduler.py` lists the third job `deadline_sweep`; (2) NBS has only four fetchable siblings, so the cap of T633 is tested with a smaller cap and with one added link; (3) `find_sibling_pages` takes an optional `listing_url`, because the `/Pages/FDP.aspx` intro shares its directory with the listing page; (4) the one-page regression of T644 compares every field except `evidence_url`, which is checked separately. **Also accepted (manager, 2026-12-10), choices made while building B2:** (a) the scan runs only when two or more pages were fetched, so a single-page record behaves as in 004; (b) `probe` uses its own one-request gate because the budget gate writes to the database, so that request is not in the ledger or `llm_usage`, and the `--source` option of api-delta.md is not built; (c) ignored old-cycle dates are stored in a `scholarship_fields` row (no new column): in `status` the old-cycle figure counts dates and the conflict figure counts records; (d) off-host or out-of-prefix links that look like sibling pages are stored as `not_included`, never fetched, and so appear in `official_pages` |

## Records to update when 006 ships (the manager; dated notes, original text kept)

- **Blueprint**: §22 both 006 rows (delivered, with the deployment date); **A14, A17, A18** (D-1: paid tier after 006; fuller roles and queue delivered; large-scale expansion started); new assumptions **A31+** for the page set, robots enforcement, reviewer role/scope design, import candidate-only, activation by headroom; §29 (controlled expansion text: bulk import, queue, pack review); §30.4 (coverage counts only fetched sources; `legacy_counts`); §33 table (robots outcomes are not site failures); §14 (new tables and columns); §47 ⚠️ 1 (paid tier measured, decision pending) and §50 ⚠️ 3, 5, 6 (O-2 closes the interval question; the homepage item corrected by N-2; EACEA failures and off-domain links closed by 006); a new revision-notes section after §50.
- **PRD**: C-5 and OD-9 (paid tier after 006), FR-DISC-8 (candidate list narrowed; reviewer role), FR-DISC-9 and FR-DISC-6 (delivered levels and dimensions), FR-VERIFY-8 (page set), FR-COV-1, KPI-1, KPI-2 (fetched-only definition), NFR-REL-4/5 (measured tokens), a new decision row **OD-19** and a new revision section (v1.6).
- **ADRs**: **ADR-0012** dated amendment (D-1); **ADR-0017** dated amendment (page set; decision 2 and 3 wording); **ADR-0014** dated amendment (token rows, per-source budget, new fetch outcomes `robots_blocked`, `robots_unavailable`, `blocked_challenge`); **ADR-0005** dated note only if a search channel is later allowed; **ADR-0010** note that import pre-checks reuse its guard.
- **Docs**: runbook (new settings, the reviewer command, the import procedure, the 006 deployment record), `docs/blueprint-gap-analysis.md` rows M-08…M-16, M-54, and `docs/full-project-audit.md` row P4-SR-2 (closed by FR-GOV-3).

**Dated note (2026-12-09) — directories (D-4 follow-up):** deferred to batch B6. The owner approves the directory list and supplies the CSVs then; **no import task may run before that approval.**

**Dated note (2026-12-09) — P-6 / N-5:** the contact URL is the owner's public repository for now; `docs/bot.md` (written in B4) is the page the product token's contact points to, once it is on `main`.

## Open questions for the manager

*(Status 2026-12-09: questions 1 to 4 and 6 are answered by the decisions above and the results in research R-5 / R-5b; question 5 is deferred to B6.)*

1. **P-5**: approve spending **one** free-tier generate request on the developer machine for the AZS probe?
2. **P-6/P-17/N-5**: the owner supplies the bot contact URL (and a sentence for the product token's page).
3. **P-7**: confirm the bootstrap of **1 activation per week** until seven measured days exist, or give another number.
4. **P-10**: confirm that reviewers do not set trust fields (the plan's default), or change it.
5. **D-4 follow-up**: the owner approves the directory list and supplies the CSVs (R-4 found only HEC's list readable, names only); and the pack order assumed in D-4 (Pakistan, Germany + EU, Hungary + Italy, Gulf).
6. **R-5 and R-5b**: the owner runs the two read-only queries and sends the results (the plan changes if embeds do not explain 12-06, or if the AZS record has no stored deadline).

## Follow-ups for the manager (not 006 items)

- 005 will consume the `identity` outcomes of match-url and the ISO-code query dimension; user-text alias matching remains there.
- A real audited account-recovery path (Blueprint §49) is still unscheduled.

## Architecture decision record

📋 **Architectural decisions detected (suggested, not created; they wait for the owner's consent):**
- **"A record's official page is a same-program page set"** (amends ADR-0017 decisions 2–3): the program path, deterministic sibling selection, one extraction per record, per-page grounding, `evidence_url`.
- **"Bulk candidate import, seed packs and a reviewer role are governed, deterministic and candidate-only"** (extends ADR-0005/0010/0012): `import_directory`, packs, `role_assignment` with an optional scope, the reviewer's low-trust approvals, the static guardrail.
- **"robots.txt is enforced for every registry fetch"** (amends ADR-0014's outcome list; new): the RFC 9309 mapping, stale policy, challenge handling, product token and contact.
- **"Expansion is throttled by measured headroom; the tier is configuration only"** (extends ADR-0012/0014): ordering without ladder change, `activation_queue`, the bootstrap rule, token measurement as the input to the paid-tier decision.
Run `/sp.adr <title>` for each. ADR-0012, ADR-0017 and ADR-0014 also need dated amendments when 006 ships (listed above).

## Complexity Tracking

No constitution violation. Costs worth naming: (1) up to four extra HTTP fetches per record, paced and robots-checked; (2) a second kind of reviewer decision path (pack review) that reuses the single approval service so there is one code path; (3) the ADR-0005 O(n) candidate scan is replaced by an indexed `host_key` (the ADR's own scale assumption no longer holds at hundreds of candidates); (4) `GET /monitoring/budget` is deliberately **not** extended so its 003 contract and tests do not move; (5) robots enforcement can pause a live source (policy P-6) — a kill switch exists and is logged.
