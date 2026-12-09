# Feature Specification: Source Coverage at Scale

**Feature Branch**: `006-source-coverage-at-scale`
**Created**: 2026-12-08
**Status**: Draft - decisions taken 2026-12-09; plan in progress (tasks.md not yet written). Production facts below were read by the owner, read-only, on 2026-12-08 and are the only production numbers used. Code facts were read from `main` at `5f6b5da` on 2026-12-08. Anything not verified is marked "assumption".
**Input**: User description: "Feature 006 source-coverage-at-scale: coverage of national, regional/state and university scholarship sources in any country, built and run on the free LLM tier. Scope is the two 006 rows of Blueprint §22 (v1.7 roadmap and the 2026-10-27 amended table), PRD FR-DISC-9, plus the items 004 handed over (multi-page official records, the AZS-type extraction miss, off-domain detail links, EACEA fetch failures, the robots.txt review of DAAD, Stipendium Hungaricum and KAUST, the homepage URL collision) and per-call token measurement as the input to the paid-tier decision taken after 006."

---

## Why this feature exists

Owner goal (Blueprint §22, ADR-0012, PRD FR-DISC-9): maximum practical, *measured* coverage of national, regional/state and individual-university scholarship sources in any country, for any user's profile. Today the system holds five sources and cannot yet turn the records it already has into `verified` ones. Scaling coverage on top of that would multiply unverifiable records and background LLM load. So this feature first removes the two blockers on the sources we already have (a one-page confirmation rule that can never succeed for some sources, and no token measurement), then expands coverage, throttled so it works on the free tier and simply runs faster on a paid one.

Facts as of 2026-12-08 (owner, read-only):

- **LLM ledger, 2026-11-30 to 2026-12-07**: allowance 20/day, user-facing reserve 8, so background has 12. The most allowed in one day was 15 (12-06: backfill 4, monitoring 10, user_facing 1). Deferrals: 12-04 monitoring 8 deferred (10 allowed); 12-06 backfill 1 deferred; 12-07 backfill 2 deferred (12 allowed). `avoided_unchanged` on 4 days (1 each). *Observation for the plan, not explained here:* the figures as given sum to 14 background calls on 12-06 (4 + 10) against a background share of 12; the plan must reconcile this by reading the ledger and the gate rules (ADR-0014 gives backfill and monitoring different offsets) before any capacity arithmetic is trusted. Manager note (2026-12-09, from code): `app/services/llm_budget.py` limits only GENERATE requests against the allowance; EMBED requests have no allowance (`allowance is None` -> admitted and counted), and the owner's query summed both request types per class. The 14 background calls on 12-06 therefore likely include embedding calls of the confirmation step. The plan confirms this with one read-only query grouped by request_type.
- **`source_registry`**: 5 sources, all ACTIVE; 2 with `discovery_role = true`, 3 `false` (DAAD, Stipendium Hungaricum, KAUST). Countries: PK, EU, DE, HU, SA (one each). **`candidate_sources`**: 2 PENDING.
- **`scholarships`**: 69 = LISTED/UNVERIFIED 32, LISTED/UPDATED 23, LISTED/CLOSED 1, UNVERIFIED/NEWLY_DISCOVERED 13; **VERIFIED 0**.
- **`record_confirmation`** (16 rows): deferred 3 (`gate_deferred`), not_found 5 (all `no_detail_link`), not_qualified 8, **promoted 0**. The 8 `not_qualified`: 7 `no_deadline` (eligibility requirements grounded: 1 on three records, 0 on three, 3 on one) and 1 `no_eligibility` (deadline kind = date). `truncated = false` for all.
- **Dated note (2026-12-09)**: `VERIFIED` 0 (2026-12-08) -> 1 (2026-12-09 check): the first production record was promoted on 2026-12-08 09:19 UTC (deadline 2026-12-14; its own page carried both facts). The one-page rule works where one page carries both facts; the page-set design below is for programs where it does not.
- **HEC pages (manager inspection, 2026-12-08)**: the page found for each HEC record is the program's **introduction** page (`.../scholarshipsgrants/<PROGRAM>/Pages/default.aspx`). It states no deadline and no eligibility; those facts sit on **sibling pages of the same program** ("Eligibility Criteria", "How to Apply", "Related Documents"). **No HEC record can ever be promoted under the current one-page rule.** This is not a code bug; it is a design gap in ADR-0017 decision 2.
- **Exception (the "AZS page")**: `.../scholarshipsgrants/lao/AZS/Pages/default.aspx` states "Deadline for applications on HEC scholarship portal is: 20 March 2026" and "providing three (3) scholarship slots for Pakistan/AJ&K national in bachelor, master and doctoral", yet 0 eligibility requirements were grounded, and the record is not expired although the deadline is past. Treated as an extraction/grounding miss, to be investigated with that page as a test fixture. *Assumption (not verified):* the AZS record is the one `not_qualified / no_eligibility` row above.

Code facts read on 2026-12-08 (from `main` at `5f6b5da`):

- No application code fetches or reads `robots.txt`. The only trace is a `robots_checked: false` flag on seed entries in `backend/app/data/seeds/seed_sources.yaml`. "Robots/source rules enforced" (Blueprint §22) is therefore not built.
- LLM calls pass through the 003 gate, which counts **requests**, not tokens; no token usage is recorded anywhere (A26: "Counting is by request, not tokens").
- `universities` has only `name` and `country`; `programs` has `university_id`, `name`, `field`, `duration`, `intake`. `source_registry.country` and `region` are free text (gap M-09). `users.is_operator` is a single boolean; there is no reviewer role.
- The confirmation step finds a record's own page only from a listing anchor inside the source's registered host and path prefixes, never by the model (`backend/app/tools/find_detail_link.py`, ADR-0017 decision 2).
- Candidate detection uses a fixed English keyword set and caps at 5 per fetch (ADR-0005; gap M-14).

## Resolved items and decisions (not open questions)

### Owner decisions taken 2026-12-08 (recorded as facts)

- **O-1 Free tier first.** 006 is built and run on the **free LLM tier**. The paid tier (starting cap about USD 5 per month) is decided **after** 006, using **measured token counts**. 006 therefore adds per-call token measurement so the cost is known, not estimated.
- **O-2 Monitoring tick stays at 360 minutes** (003 task T326: do not lower it while the background share is already saturated). This closes Blueprint §50 "NOT YET DEFINED" item 3's 60-minute question.

### Dated deviation D-1 (2026-12-08): the paid-tier decision moves from "at the start of 006" to "after 006"

- **What the sources said (original text, kept)**: ADR-0012 decision 1 and 5: "The paid-tier question is decided at the start of feature 006 ... 006's spec must carry ... the paid-tier decision as its first open question." Blueprint §22 (both 006 rows) and A14: the free tier holds "until feature 006, where the paid-tier decision is taken". PRD Constraint C-5 and NFR-REL-4/5 text say the same.
- **Decision (owner, 2026-12-08)**: the decision is taken **after** 006, from measured token counts (O-1). 006 delivers the measurement and a cost view (User Story 3), not the decision itself.
- **Process (FR-PROC-2)**: ADR-0012, Blueprint A14, §22, §47 ⚠️ 1 and PRD C-5 / OD-9 need a dated amendment when 006 ships (the manager records it, original text kept). Nothing in 006 may depend on a paid key.

### Items inherited from 004 (Blueprint §50, 004 plan "Follow-ups")

R-2 (DAAD, Stipendium Hungaricum and KAUST keep `discovery_role = false`, robots review moves to 006), OQ-8 (an off-domain detail link leaves the record `listed` until 006; 11 EACEA records), the EACEA fetch-failure rate (about 14% over 30 days against HEC about 0.5%, 004 D-1), the URL-match homepage collision (57 listing-created rows shared 2 homepage URLs on 2026-12-04), and the listing extractor's 20,000-character cut (OQ-6). Each is specified below.

### Priority reasoning (dependencies that change the brief's P1/P2/P3 guidance)

P1 = multi-page records, the AZS-type miss, token measurement (they unblock `verified` and the paid-tier decision for the sources we already have). P2 = jurisdiction model, bulk import, roles/queue/cross-check, per-source rules and robots, honest coverage counts. Two items the brief put at P3 move to **P2** because expansion cannot safely start without them:

- **Free-tier throttling and prioritization (item 12)**: 5 sources already produce deferrals (12-04: 8 monitoring calls deferred). Activating more sources without a throttle makes freshness worse for the sources already live. The throttle must ship **before the first expansion source is activated**.
- **URL-match homepage collision (part of item 11)**: bulk import creates many more records whose stored URL is a homepage; a URL match on a homepage returns the first record that shares it. This must be fixed before bulk import is enabled. It stays in 006, not 005: it is about record identity, not about match dimensions.

Two P3 items stay P3 as stories but act as **enablement gates**: Unicode-aware grounding and multilingual date parsing (item 10) must exist before any non-Latin-script or non-English source is activated, because today non-Latin text never grounds (gap M-54), so such records could never be promoted; and robots enforcement (item 7) must exist before the DAAD, Stipendium Hungaricum and KAUST review (item 11) can enable them.

## User Scenarios & Testing *(mandatory)*

The "users" are the **student** who needs more sources and records that are checkable, the **owner/operator** who governs sources and decides the paid tier, and (if the owner adds one) a **reviewer** who works the approval queue.

### User Story 1 - A record's official page can be a small set of same-program pages (Priority: P1)

A scholarship program's deadline and eligibility often sit on sibling pages of the program (introduction, eligibility, how to apply), not on the page the listing links to. The confirmation step finds those sibling pages by deterministic rules inside the program's own path, never by the model, extracts over the set, and promotes a record to `verified` only if the deadline and eligibility are each grounded by a verbatim quote re-found in one of those pages.

**Why this priority**: with the one-page rule no HEC record can ever be promoted (production, 2026-12-08), so `verified` stays at 0 for the largest source. Every later feature reads this label.

**Independent Test**: Run the confirmation step on a fixture program: an introduction page with no deadline or eligibility, plus sibling pages "Eligibility Criteria" and "How to Apply" that state them. The record becomes `verified`, with each fact's quote tied to the page it came from. Remove the eligibility sibling: the record stays `listed`.

**Acceptance Scenarios**:

1. **Given** an introduction page found by the ADR-0017 rule and sibling pages linked from it inside the program's own path, **When** the confirmation step runs, **Then** the sibling pages are fetched through the redirect-safe fetch and the page set (introduction plus siblings) is the record's official page set.
2. **Given** a link to a page on another host, outside the source's registered prefixes, outside the program's own path, or to a different program, **When** siblings are selected, **Then** it is never fetched and the reason is recorded.
3. **Given** a deadline quote on the "How to Apply" page and an eligibility quote on the "Eligibility Criteria" page, each re-found at threshold 1.0 in its own page, **When** the step finishes, **Then** the record is `verified` and each fact's evidence names its page.
4. **Given** any page in the set was cut off at the model input limit (truncated), **When** the step finishes, **Then** the record cannot be promoted (ADR-0017 rule unchanged), and the truncated page is recorded.
5. **Given** more sibling pages than the cap, **When** siblings are selected, **Then** a deterministic order picks the cap's worth and the rest are recorded as "not fetched: cap".
6. **Given** the set has not changed since the last run (every page fingerprint equal), **When** the step runs again, **Then** no extraction call is made.
7. **Given** a "Related Documents" page that only links to PDFs, **When** the set is built, **Then** the page is recorded as seen; its linked files are not fetched or read (see Decision D-6).

---

### User Story 2 - Short eligibility statements ground, and a stated past deadline expires the record (Priority: P1)

A page that says "three scholarship slots for Pakistan/AJ&K national in bachelor, master and doctoral" yields a grounded nationality requirement and degree levels. A record whose own page states a past deadline is shown as expired even when it is not promoted.

**Why this priority**: the AZS page shows the grounding rule can reject a plainly eligible statement, and shows a student can see an open-looking record for a programme whose deadline passed. Both are about the trust of what we already store.

**Independent Test**: Use the AZS page text as a fixture (saved test fixture, no live fetch). Expected: a grounded nationality requirement (Pakistan, AJ&K), grounded degree levels (bachelor, master, doctoral), a grounded deadline date of 20 March 2026, and, given today's date after it, an expired lifecycle state. Then a fixture where the same sentence is paraphrased by the model: the fact stays unknown (the quote must still be re-found).

**Acceptance Scenarios**:

1. **Given** the AZS fixture, **When** the confirmation step runs with a fake provider that returns the expected extraction, **Then** nationality and degree-level requirements are `known` with quotes re-found in the page, and the stored eligibility count is greater than 0.
2. **Given** the AZS fixture, **When** the step finishes, **Then** the record's deadline is stored as a grounded date with its evidence, and the record's lifecycle state is expired because that date is past.
3. **Given** a record that was **not** promoted (for example eligibility not grounded), **When** its own page states a past deadline that is grounded, **Then** it is still shown expired (expiry does not wait for promotion).
4. **Given** a page that states a deadline in a format the deterministic date parser rejects as ambiguous, **When** the step runs, **Then** no date is stored and nothing expires (existing ADR-0017 rule).
5. **Given** the investigation finds the cause of the AZS miss, **When** it is fixed, **Then** the cause, the fix and a regression test using the AZS fixture are recorded; no other record is promoted by loosening the quote rule (a paraphrase still fails).

---

### User Story 3 - Every LLM call's tokens are measured and a cost view exists (Priority: P1)

The operator can read, per day, how many input and output tokens were used by request type and priority class (and per source when a call is source-bound), and an estimate of what that would cost on the paid tier, so the paid-tier decision uses measurements.

**Why this priority**: O-1 makes the paid-tier decision depend on it; without measurement the decision is a guess, which the owner has ruled out.

**Independent Test**: Make fixture LLM calls of different request types and classes through the gate with a fake provider that returns usage numbers: the view reports the exact sums per type, class and source. A fake provider that returns no usage numbers produces rows marked "unmeasured", never zero.

**Acceptance Scenarios**:

1. **Given** a successful call, **When** it completes, **Then** its input and output token counts, request type, priority class, source (if any) and budget day are recorded, with no prompt or response text.
2. **Given** a provider that does not return usage, **When** a call completes, **Then** the row is marked unmeasured and the view reports measured and unmeasured calls separately.
3. **Given** a deferred or refused call, **When** it is recorded, **Then** it carries no tokens (nothing was sent).
4. **Given** the operator opens the cost view, **When** unit prices are configured, **Then** it shows tokens and an estimated cost per day and week by type and class, p50 and p95 tokens per call by type, deferral counts, and a projection line for a stated number of sources; **When** unit prices are not configured, **Then** it shows tokens only and says the cost is not computed.
5. **Given** a non-operator, **When** the view is requested, **Then** access is refused (as `GET /monitoring/budget`).
6. **Given** the existing request counting and reserve ladder, **When** token recording is added, **Then** admission decisions are unchanged (measurement observes, it does not gate).

---

### User Story 4 - Sources have a jurisdiction and a level (Priority: P2)

Every source says what it covers: a national body, a regional or state body, or an institution; in which country and region; and which parent source it belongs to. Institutions are real rows in the existing `universities` table, their programs in `programs`, and scholarships link to them.

**Why this priority**: coverage "at every level in any country" (PRD FR-DISC-9) cannot be reported or targeted while `country`/`region` are free text and the university table holds one row (gap M-09).

**Independent Test**: Register fixture sources at three levels in one country (a ministry, a state agency, a university with a parent link). The coverage and query views group them by country, region and level correctly; a university source creates or links exactly one `universities` row.

**Acceptance Scenarios**:

1. **Given** a source being registered, **When** it is stored, **Then** it carries level (national, regional/state, institution), country as an ISO 3166-1 alpha-2 code using the 004 country table, region as a controlled value (Decision D-2), an optional institution link and an optional parent source.
2. **Given** existing sources with free-text country/region, **When** the migration runs, **Then** each existing value is mapped only where unambiguous (PK, EU, DE, HU, SA are already codes) and otherwise kept raw and flagged, never guessed (004 R-4 stance).
3. **Given** a university source, **When** it is approved, **Then** one `universities` row is created or linked (de-duplicated by one normalised name key plus country, as 004 did for scholarships), and scholarships found through it carry the `university_id`.
4. **Given** a child source whose parent is deactivated, **When** monitoring selects sources, **Then** the child is not selected, and the reason is visible to the operator.
5. **Given** the EU level (`EU` is a seeded "country"), **When** the model is applied, **Then** supranational bodies are representable without pretending to be a country (Decision D-2).

---

### User Story 5 - Bulk candidate import from official directories, with pre-checks and governance (Priority: P2)

The operator imports a curated official directory (for example a ministry's list of accredited institutions) as a batch of **candidate** sources. Each candidate passes deterministic pre-checks, has its robots.txt and terms status recorded, and enters the review queue. Country seed packs are reviewed as units under governance. No candidate is ever authoritative until a human approves it (A10, FR-DISC-5).

**Why this priority**: it is the only practical way to reach hundreds of institutions; one-by-one discovery by link (ADR-0005, cap 5 per fetch) cannot.

**Independent Test**: Import a fixture directory of 30 entries: some on non-public hosts, some duplicates (with and without `www.`), some already in the registry, some whose robots.txt disallows the listing path. Result: only valid new entries become pending candidates; each rejected entry has a recorded reason; nothing is fetched beyond the pre-checks; no LLM call is made.

**Acceptance Scenarios**:

1. **Given** a directory import, **When** it runs, **Then** each entry is checked deterministically (public host, allowed scheme, not on the denylist, not already registry or candidate by normalised host, resolves, robots.txt fetched and its verdict for the listing path recorded, terms/licence URL and a reviewer note recorded when found) and kept as a candidate or rejected with a reason class. No model is asked anything.
2. **Given** the directory itself, **When** it is registered as an import source, **Then** it is recorded with who approved it, when, its URL and its terms status, and an import from an unregistered directory is refused.
3. **Given** a country seed pack (a reviewed set of entries), **When** the operator reviews it, **Then** the pack is approved or rejected as a unit with per-entry exceptions, and each resulting source approval is still recorded individually in the audit log (Decision D-4).
4. **Given** the same directory imported twice, **When** the second import runs, **Then** no duplicate candidate is created and changed entries are updated or flagged.
5. **Given** an import larger than the review capacity, **When** it runs, **Then** candidates enter the queue in a deterministic priority order and a per-import cap prevents flooding (Decision D-4).
6. **Given** a candidate whose robots.txt disallows the path we need, **When** it is reviewed, **Then** it can be approved only as "not fetchable" (kept for coverage reporting) or rejected; it is never fetched.

---

### User Story 6 - Roles, a reviewer queue, and a field cross-check at approval (Priority: P2)

Approval is worked from a queue (pending candidates with their pre-check results and a deterministic priority), by the operator or, if the owner decides so, by a reviewer role limited to the queue. At approval, every registry field the caller supplies is checked against the candidate; disagreements block approval until a human confirms them.

**Why this priority**: bulk import is unusable without a queue; and approval still takes every trust field from the caller (audit P4-SR-2, left to 006).

**Independent Test**: Approve a fixture candidate supplying a domain that differs from the candidate's host, a country that contradicts the directory entry, or an internal address: each is refused with a specific reason. A matching approval succeeds and writes one audit row. A duplicate domain returns a clear conflict, not a server error.

**Acceptance Scenarios**:

1. **Given** pending candidates, **When** the operator lists the queue, **Then** it is ordered deterministically and each item shows its pre-check results, robots/terms status, level, country and import origin.
2. **Given** an approval, **When** the supplied domain differs from the candidate's host after `www.` normalisation, **Then** it is refused unless the operator explicitly confirms the difference, which is recorded.
3. **Given** an approval whose country or type contradicts the evidence on the candidate (directory entry, host TLD where the plan defines a deterministic rule), **When** it is submitted, **Then** it is flagged and needs explicit confirmation.
4. **Given** a duplicate registry domain, **When** approval is attempted, **Then** the response is a conflict with the existing source named, never a server error.
5. **Given** a reviewer (if Decision D-3 creates the role), **When** they try to change the registry directly, run monitoring, or read fetch logs, **Then** it is refused; they can only decide queue items. Operator and reviewer status are granted only by a server command and audited (A22).
6. **Given** any approve or reject, **When** it completes, **Then** an audit row records who, what, when and the pre-check snapshot (010's `audit_log`).

---

### User Story 7 - Per-source extraction rules, a per-source cost budget, and robots/source rules actually enforced (Priority: P2)

Each source can carry its own extraction rules and a per-source cost budget inside the 003 gate; fetching a source or a detail page checks the source's recorded robots.txt rules and crawl delay and refuses disallowed paths.

**Why this priority**: robots enforcement is a Blueprint §22 line that is not built (code facts above); a per-source budget is required by ADR-0012; rules-first extraction is the main lever to save free-tier calls.

**Independent Test**: A fixture source whose robots.txt disallows `/private/`: a fetch of a URL under it is refused with a recorded reason, with no request made to that path. A fixture source with a per-source budget of 2 calls/day: the third background call for that source is deferred while another source's call is still admitted.

**Acceptance Scenarios**:

1. **Given** a source, **When** any listing page or detail page is fetched (including the sibling pages of User Story 1), **Then** the recorded robots verdict for that path is honoured: disallowed paths are not fetched, and the crawl delay is respected.
2. **Given** a robots.txt that cannot be fetched, **When** a fetch is due, **Then** the outcome follows the rule fixed in Decision D-5 and is recorded as a distinct outcome that never counts toward source health as a site failure.
3. **Given** a robots.txt change, **When** the refresh interval passes, **Then** the verdict is re-read and a newly disallowed path stops being fetched, with the change recorded.
4. **Given** a per-source budget, **When** the source's background calls reach it, **Then** further calls for that source are deferred (never failed), counted per source, and other sources are unaffected.
5. **Given** a source with deterministic extraction rules enabled by the operator after a parity check (003), **When** it is monitored, **Then** the rules run first and the LLM is the fallback; the enable and disable actions are audited operator actions.
6. **Given** a source's recorded terms status is "scraping not permitted", **When** it is approved, **Then** it cannot have `discovery_role` or `verification_role` turned on.

---

### User Story 8 - Coverage counts only what was actually fetched (Priority: P2)

Coverage reports sources that were successfully fetched within their freshness window, separately from merely configured or active ones, and reports countries, regions, institutions and providers covered from those. It never claims completeness.

**Why this priority**: today 5 sources are ACTIVE and 3 of them have discovery off; a count of "active" overstates what was checked (PRD KPI-1, KPI-2, FR-COV-1, FR-DISC-7). *Assumption, not verified:* the current coverage view counts active sources as checked, as the brief and gap row M-09 imply; the plan confirms it by reading the view.

**Independent Test**: Fixture registry with sources in every state (configured, active, never fetched, robots-disallowed, fetched ok within window, fetched ok but stale, failing, provider-deferred): each count equals the fixture's known answer, and a source never fetched adds nothing to any "covered" count.

**Acceptance Scenarios**:

1. **Given** the registry, **When** coverage is read, **Then** it reports separately: configured, active, fetched OK within the freshness window, failed, never fetched, blocked by robots, deferred by budget; plus gaps per country/region/level.
2. **Given** a source with `discovery_role = false` that is never fetched for discovery, **When** coverage is read, **Then** it is not counted as checked.
3. **Given** institutions and providers, **When** coverage is read, **Then** "institutions covered" and "providers covered" count distinct institutions/providers with at least one source fetched OK in the window.
4. **Given** the coverage text, **When** it is shown, **Then** it states "measured" and never "complete" (PRD FR-DISC-7).
5. **Given** `verified` and `listed` records, **When** coverage is read, **Then** they stay separate numbers (004 KPI-11 unchanged).

---

### User Story 9 - Expansion is throttled and prioritized so it works on 12 background calls a day (Priority: P2)

The operator can add many sources, but they become active at a rate the measured spare capacity supports, and background calls go to the most valuable work first. The same rules run on a paid tier with larger allowance numbers and nothing else changes.

**Why this priority**: with 5 sources there are already deferrals (12-04: 10 monitoring calls allowed and 8 deferred). Expansion without a throttle degrades freshness for sources already live. Needs User Story 3's measurements.

**Independent Test**: Fixture ledger with 12 background calls/day: queue 40 candidate activations and 20 records awaiting confirmation. Over simulated days, background calls never exceed the allowance, the user-facing reserve is untouched, work runs in the documented priority order, nothing is dropped, and with the allowance set to 60 the same inputs complete faster with no code path difference.

**Acceptance Scenarios**:

1. **Given** the background allowance, **When** the day's calls are admitted, **Then** the priority order is deterministic and documented (Decision D-7 gives the recommended order) and no priority is decided by an LLM.
2. **Given** a batch of newly approved sources, **When** they are activated, **Then** at most the number permitted by measured headroom (unused background allowance over a trailing window, from the ledger) become active per period; the rest wait in a visible "waiting for capacity" state with their position.
3. **Given** the operator overrides the activation limit, **When** they do, **Then** an explicit confirmation shows the expected deferral increase, and the override is audited.
4. **Given** the allowance is raised by configuration (paid tier), **When** the same queue is processed, **Then** it completes faster; no behaviour depends on whether the tier is free or paid.
5. **Given** a day with no spare capacity, **When** new sources are waiting, **Then** monitoring of already-live sources and the user-facing reserve are unaffected (expansion yields, it does not preempt).
6. **Given** any throttling, **When** work is deferred, **Then** nothing is skipped to save quota: a record is not verified on less evidence, a lighter model is not used (NFR-REL-6, A14).

---

### User Story 10 - A homepage URL never identifies a record (Priority: P2)

A URL match on a source homepage, or any URL shared by several records, does not return an unrelated record.

**Why this priority**: bulk import will create many more records whose stored URL is a homepage; without this fix a student pasting a homepage URL gets someone else's scholarship (Blueprint §50 ⚠️ 5). It belongs to 006 because it concerns the identity of a record that has no page of its own yet (and the multi-page set of User Story 1 changes what "the record's URL" is).

**Independent Test**: Fixture with 3 records sharing one homepage URL and one record with its own page URL. Matching the homepage returns no single record ("this is a source page, not a scholarship"); matching the own page URL returns that record; matching any page of a record's confirmed set returns that record.

**Acceptance Scenarios**:

1. **Given** a URL equal to a registered source's host or listing page, **When** `POST /scholarships/match-url` runs, **Then** it is not treated as a record's own page and no existing record is returned for it.
2. **Given** a URL stored on more than one record, **When** it is matched, **Then** no record is returned by URL alone (ambiguous), and the ambiguity is reported.
3. **Given** a confirmed record with a page set, **When** any page URL of the set is matched, **Then** that record is returned.
4. **Given** the existing 69 records, **When** the fix ships, **Then** no record's data is changed by it (identity lookup only).

---

### User Story 11 - All query dimensions, and the search channel (Priority: P3)

Discovery builds a query plan across the PRD dimensions (country, university, degree level, field, nationality, funding type, intake, requirements, deadlines), applied to the registry and stored records. Whether an approved search tool may nominate **candidates** is decided and, if yes, ADR-0005 is amended.

**Why this priority**: it widens what a user can ask once coverage exists; it does not unblock verification or expansion. It remains P3 because nothing above depends on it.

**Independent Test**: A fixture query naming a university, funding type and intake narrows the registry's sources and the stored records to the fixture's known answer; a query on a dimension with no data returns "not covered", never an empty "none exist".

**Acceptance Scenarios**:

1. **Given** each dimension in FR-DISC-6, **When** it is supplied, **Then** the plan uses it deterministically; dimensions missing in stored data yield "unknown/not covered", not exclusion by guess.
2. **Given** a country value, **When** the plan selects sources, **Then** it compares ISO codes using the 004 country table; free-text alias matching of user input stays in 005 (boundary in Out of scope; see Decision D-8).
3. **Given** the search-channel decision (Decision D-8), **When** it is "allowed as a candidate signal only", **Then** a search hit can create a pending candidate and nothing else: never a record, never a fact, never authoritative, capped per run, and the amended ADR-0005 states so. **When** it is "not allowed", **Then** nothing is built and the spec says so.

---

### User Story 12 - Multilingual keywords and Unicode-aware grounding (Priority: P3, gate for non-English sources)

Candidate detection keywords exist per language, grounding and date parsing work for non-Latin scripts and accented text, and a quote that is not in the page still fails.

**Why this priority**: it matters only when a non-English source is activated, but it is a **gate**: no non-Latin-script or non-English source may be activated until it passes, because such records can never be promoted today (gap M-54; `ground_check` tokenises on `[a-z0-9]+`).

**Independent Test**: Fixture pages in German, Hungarian, Arabic and Chinese with a deadline and an eligibility sentence each: the true quote grounds at 1.0 and the date parses; a paraphrase or a quote with one changed word does not ground (fail-safe toward false rejection kept, ADR-0003).

**Acceptance Scenarios**:

1. **Given** a quote in a non-Latin script that appears verbatim in the page, **When** grounding runs, **Then** it grounds; **Given** the same quote with one word changed, **Then** it does not.
2. **Given** accented words, **When** tokenised, **Then** they are not split into fragments.
3. **Given** a deadline written with a localized month name or numeral system, **When** the deterministic parser runs, **Then** it yields the date only when unambiguous; ambiguous forms are rejected (ADR-0017 rule kept).
4. **Given** the candidate-link keyword set, **When** a page is in a configured language, **Then** that language's keywords apply; the per-fetch cap and the denylist are unchanged.
5. **Given** a source whose language is not yet supported, **When** it is approved, **Then** it cannot be activated for verification and the operator sees why.

---

### User Story 13 - Off-domain links, EACEA failures, and the robots review of three sources (Priority: P3)

The 004 hand-overs are closed: the 11 EACEA records whose detail links leave the registered domain get a governed way to be verified; EACEA's fetch failures are explained and addressed; DAAD, Stipendium Hungaricum and KAUST get a documented robots/terms review and a decision to enable, keep verification-only, or retire.

**Why this priority**: each is an improvement to existing sources rather than a blocker, except that enabling the three sources depends on User Story 7 (robots enforcement).

**Independent Test**: See the acceptance scenarios; each has a fixture test and, for the review, a recorded decision per source.

**Acceptance Scenarios**:

1. **Given** a source with operator-approved additional official hosts (Decision D-9) and a detail link on one of them, **When** the confirmation step runs, **Then** the link is accepted only if its host and path are on that approved list; an unlisted off-domain link still leaves the record `listed`.
2. **Given** EACEA's fetch log over 30 days, **When** failures are classified read-only, **Then** every failure has a cause class (timeout, status code class, connection, blocked, robots), and the fix addresses the dominant cause; the failure rate before and after is reported, no target number is invented here.
3. **Given** DAAD, Stipendium Hungaricum and KAUST, **When** the review is done, **Then** each has a recorded robots.txt result, terms note, reviewer, date and decision (enable discovery, keep verification-only, or retire), and `robots_checked` is set from the review rather than by hand.
4. **Given** the listing extractor's 20,000-character cut (OQ-6), **When** a listing is longer, **Then** the page is processed in deterministic segments or the truncation is recorded as a coverage gap; a long listing never silently loses its tail (Decision D-10).

---

### Edge Cases

- **Sibling page fetch fails or is disallowed by robots**: the record stays `listed` and unchanged; the failure is recorded as a distinct outcome and never reads as "no scholarship" (004 / 003 rule).
- **Sibling pages disagree** (two different deadlines): the record is not promoted and is marked conflicting under the existing conflict rules; no model decides.
  - *2026-12-10 (N-12, plan P-19)*: the disagreement is found by a deterministic deadline-phrase scan that can only block promotion; a past date at least 9 months before the extracted one is an old cycle and is ignored.
- **A page set changes after `verified`**: the next run re-evaluates it; if the deadline or eligibility is no longer grounded the record drops back to `listed` (004 edge case, unchanged).
- **Past deadline on a verified record**: it is `verified` and expired together; status and lifecycle both shown.
- **Budget exhausted mid-set**: the step records progress per page and resumes later under the backfill class; a record is promoted from a partial set only if both the deadline and the eligibility are already grounded from pages fetched in full (Decision D-6).
- **Directory import with a huge entry count**: capped per run; entries beyond the cap wait; none are silently dropped.
- **Candidate host that redirects to another host**: each hop is checked (010); the final host must pass the same pre-checks; a changed host is flagged.
- **A source that is robots-blocked but the owner wants coverage reporting**: kept as "not fetchable", counted as configured, not as covered.
- **Parent source rejected after children approved**: children are flagged for review, not auto-removed.
- **Token usage missing or wrong from the provider**: recorded as unmeasured; the view never shows a precise cost from unmeasured rows.
- **Paid tier switched on later**: only allowance configuration changes; token measurement continues; no migration is needed.
- **Unicode normalisation differences** (composed and decomposed accents, full-width digits): equal text grounds; text that differs in a letter does not.

## Requirements *(mandatory)*

### Functional Requirements: Multi-page official records (FR-PAGES)

- **FR-PAGES-1**: A record's official page MAY be a set of same-program pages: the page found under ADR-0017 decision 2 plus sibling pages. Siblings MUST be selected only by deterministic rules from links on the found page: same registered host (after the shared `www.` normalisation), inside the source's `allowed_path_prefixes`, inside the program's own path (the directory of the found page, rule fixed in the plan), a link text or path matching a fixed keyword list (eligibility, how to apply, documents, deadline and their configured translations), and not the listing page. The language model MUST NOT choose, propose or rewrite any link. *(ADR-0017 decision 2 amended; PRD FR-VERIFY-8.)*
- **FR-PAGES-2**: The number of pages per record MUST be capped (value in Decision D-6); selection order MUST be deterministic; pages beyond the cap MUST be recorded as skipped with a reason.
- **FR-PAGES-3**: Every page in the set MUST be fetched through the redirect-safe fetch and the robots rules of FR-SRCRULE-1, paced by the source's own delay; each page's fingerprint, truncation flag and fetch outcome MUST be recorded.
- **FR-PAGES-4**: Grounding by verbatim quote stays mandatory (ADR-0017 decision 3 unchanged): a fact becomes `known` only with a quote of at most 300 characters re-found by `ground_check` at 1.0 in **one named page of the set**, whose value appears in the quote. The evidence MUST name the page. The model's confidence and labels MUST remain ignored.
- **FR-PAGES-5**: A page cut off at the model input limit MUST block promotion for the record, as today; an off-domain link MUST NOT enter the set; the single-writer rule for `verified` is unchanged (`promote_to_verified` re-checks everything from stored data).
- **FR-PAGES-6**: The set MUST be extracted in one LLM call per record where it fits the input limit (Decision D-6), so the cost of a multi-page record is one call, not one per page. An unchanged set (all fingerprints equal) MUST make no call.
- **FR-PAGES-7**: The record's stored page URLs MUST be kept as a set (the introduction page stays the record's official URL; sibling URLs are recorded with their role) so Q&A indexing (A29) and URL matching (FR-URLID-3) can use every page of the set. Indexing remains under the backfill class.
- **FR-PAGES-8**: ADR-0017 MUST be amended (dated, original text kept) and the Blueprint (A27, §31, §32) and PRD (FR-VERIFY-8) notes recorded when this feature ships (FR-PROC-2).

### Functional Requirements: Fact grounding and expiry (FR-FACT)

- **FR-FACT-1**: The AZS-type miss MUST be investigated with the AZS page text as a saved test fixture, the cause recorded, and a fix made that grounds short statements of nationality and degree level without weakening the verbatim-quote rule. No paraphrase may ground.
- **FR-FACT-2**: A grounded deadline date from a record's own page MUST be stored and MUST drive the lifecycle state independently of promotion: a stated past deadline expires the record whether or not it was promoted. A non-grounded or ambiguous date MUST NOT expire anything.
- **FR-FACT-3**: The record's displayed status MUST show verification status and lifecycle state together without contradiction (004 FR-VERIFY-7 kept).
- **FR-FACT-4**: A regression fixture set (AZS, an intro-plus-siblings program, a paraphrase that must fail) MUST be added to the `record_trust` eval so the CI gate can fail.

### Functional Requirements: Token measurement and cost view (FR-TOKEN)

- **FR-TOKEN-1**: Every LLM call (generation and embedding) that reaches the provider MUST record input tokens, output tokens (zero for embeddings where the provider reports none), request type, priority class, source (when source-bound) and budget day, with no prompt or response text, no user data and no page text.
- **FR-TOKEN-2**: A call whose provider response carries no usage numbers MUST be recorded as unmeasured, never as zero.
- **FR-TOKEN-3**: Measurement MUST NOT change admission: the reserve ladder, allowances, deferral and the 503 behaviour are unchanged (003 contracts kept).
- **FR-TOKEN-4**: An operator-only read view MUST report tokens by day, request type, priority class and source; p50 and p95 tokens per call by request type; deferral counts; measured versus unmeasured; and, when unit prices are configured, an estimated cost per day, week and month and a projection for a stated source count. Unit prices MUST be configuration, not constants in code. With no prices configured the view MUST say cost is not computed.
- **FR-TOKEN-5**: The view MUST include a "paid-tier decision input" section: the measured daily need by class, the deferral backlog it would clear, and the monthly cost at the configured prices for that need. It MUST NOT make or suggest a decision.
- **FR-TOKEN-6**: Token rows MUST follow the same retention as the budget ledger and MUST be readable by the app role only with least privilege (010).

### Functional Requirements: Jurisdiction and level (FR-JUR)

- **FR-JUR-1**: A source MUST carry a level (national, regional/state, institution), a country (ISO 3166-1 alpha-2 via the 004 country table), a region (controlled values, Decision D-2), an optional institution link and an optional parent source.
- **FR-JUR-2**: Existing values MUST be migrated without guessing: unambiguous codes are kept, anything else is kept raw and flagged (004 R-4 stance); the migration is idempotent.
- **FR-JUR-3**: Institution sources MUST use the existing `universities` table (and `programs` for program-level facts), de-duplicated by one normalised name key plus country; a scholarship found through an institution source MUST carry its `university_id`. The `universities` and `programs` tables MUST gain only the columns the plan shows are needed (e.g. a host/country code, a link to the source).
- **FR-JUR-4**: A child source whose parent is not active MUST NOT be monitored, and the operator MUST see why.
- **FR-JUR-5**: A supranational body (such as the `EU` entry) MUST be representable without being treated as a country in queries or coverage.

### Functional Requirements: Bulk import and seed packs (FR-IMPORT)

- **FR-IMPORT-1**: Bulk import MUST create **candidates only**; no import path may write to `source_registry` (constitution Principle IV; FR-DISC-5; A10). A static test MUST pin this as the guardrail test for ADR-0005 does.
- **FR-IMPORT-2**: An import MUST come from a registered, operator-approved directory (URL, who, when, terms status); an unregistered directory MUST be refused.
- **FR-IMPORT-3**: Each entry MUST pass deterministic pre-checks (public host and allowed scheme using the 010 address check on every hop, denylist, host normalisation and duplicate check against registry and candidates, reachability, robots.txt verdict for the listing path, terms/licence note) with a reason class per rejection. No LLM call and no page-text extraction is made during import.
- **FR-IMPORT-4**: robots.txt result (verdict, fetched-at, crawl delay) and terms status (URL, note, reviewer, date) MUST be stored per candidate and carried to the registry entry on approval.
- **FR-IMPORT-5**: Country seed packs MUST be reviewable as units with per-entry exceptions (Decision D-4); every resulting approval MUST still be audited individually.
- **FR-IMPORT-6**: Import MUST be idempotent, capped per run, and ordered deterministically; nothing is silently dropped.
- **FR-IMPORT-7**: Directory page fetches MUST honour robots and the source's own delay, and MUST NOT consume LLM quota (deterministic parsing; if a directory cannot be parsed deterministically it is refused or handled by an operator-supplied list, Decision D-4).

### Functional Requirements: Governance, roles, queue, cross-check (FR-GOV)

- **FR-GOV-1**: A reviewer queue MUST list pending candidates with pre-check results, robots/terms status, level, country, origin and a deterministic priority, readable by the operator (and a reviewer if D-3 creates the role).
- **FR-GOV-2**: Roles MUST follow Decision D-3. Whatever roles exist, granting and revoking MUST be done only by a server command and audited (A22), and no role other than operator may change the registry's trust fields, run monitoring, read fetch logs or read candidate validations (010's six operator-only capabilities stay operator-only).
- **FR-GOV-3**: Approval MUST cross-check every caller-supplied registry field against the candidate: domain equals the candidate host after normalisation (else explicit confirmation), the host passes the public-address rule, country and type are checked against the candidate's evidence by deterministic rules fixed in the plan, and a duplicate domain returns a conflict naming the existing source. *(Audit P4-SR-2.)*
- **FR-GOV-4**: Every approve and reject MUST write an audit row with actor, time and the pre-check snapshot.
- **FR-GOV-5**: An approved source MUST NOT be able to turn on `discovery_role` or `verification_role` while its recorded terms or robots status forbids fetching (links to FR-SRCRULE-4).

### Functional Requirements: Source rules and cost budget (FR-SRCRULE)

- **FR-SRCRULE-1**: Before any fetch of a registry source's page (listing, detail or sibling), robots.txt rules MUST be applied: a disallowed path MUST NOT be fetched, and the crawl delay MUST be respected. Verdicts MUST be cached with a refresh interval (fixed in the plan) and changes recorded.
- **FR-SRCRULE-2**: An unreachable robots.txt MUST follow the rule decided in D-5 and be recorded with a distinct outcome that does not count as a site failure in source health (003 treatment of provider failures is the model).
- **FR-SRCRULE-3**: A per-source background cost budget (calls per day, and optionally per week) MUST be enforceable inside the 003 gate; the sixth call for a source with a budget of five is **deferred, never failed**, counted per source; other sources are unaffected. The default is "no per-source budget" so existing behaviour is unchanged.
- **FR-SRCRULE-4**: Per-source extraction rules MUST be settable and testable per source; deterministic rules run first with the LLM as fallback; enabling or disabling rules is an audited operator action and requires the existing parity check (003). Rules ship disabled until enabled.
- **FR-SRCRULE-5**: The existing `robots_checked` flag MUST be set only from a recorded review or an automatic robots result, not by hand.

### Functional Requirements: Honest coverage (FR-COVERAGE)

- **FR-COVERAGE-1**: Coverage MUST count a source as "checked" only if it was successfully fetched within its freshness window; configured, active, never-fetched, robots-blocked, failed and budget-deferred counts MUST be reported separately.
- **FR-COVERAGE-2**: Countries, regions, institutions and providers "covered" MUST derive only from sources counted as checked. Gaps MUST be reported per country/region/level.
- **FR-COVERAGE-3**: Coverage output MUST say "measured" and MUST NOT claim completeness (PRD FR-DISC-7); `verified` and `listed` stay separate (KPI-11).
- **FR-COVERAGE-4**: The change MUST be visible at `GET /coverage` and in the post-deploy checks, with the old and new counts reported side by side at the first deploy so the owner sees the correction.

### Functional Requirements: Throttling and prioritization (FR-THROTTLE)

- **FR-THROTTLE-1**: Background calls MUST be admitted in a documented deterministic priority order (recommendation in D-7); no step uses the model to rank.
- **FR-THROTTLE-2**: Activation of newly approved sources MUST be limited by measured headroom from the ledger over a trailing window (window in the plan); sources beyond it wait in a visible state with a queue position; an operator override MUST show the expected deferral increase and be audited.
- **FR-THROTTLE-3**: Expansion MUST yield to monitoring of already-live sources and to the user-facing reserve: it uses only spare background capacity.
- **FR-THROTTLE-4**: No code path MUST depend on the tier. Moving to a paid tier is configuration only (allowance, reserve and offsets); the same queue processed with a larger allowance MUST finish sooner with the same order.
- **FR-THROTTLE-5**: Throttling MUST only defer. It MUST NOT use a lighter model, skip a grounding check, or accept a fact on less evidence (NFR-REL-6, A14).
- **FR-THROTTLE-6**: The operator MUST be able to read the queue (waiting sources, waiting confirmations, deferred counts, estimated days to clear at the current allowance) at an operator-only route.

### Functional Requirements: Record identity by URL (FR-URLID)

- **FR-URLID-1**: A URL equal to a registered source's host, listing page or any URL shared by more than one record MUST NOT identify a record; the match returns no record and says why.
- **FR-URLID-2**: A URL that identifies exactly one record's own page MUST still return that record.
- **FR-URLID-3**: Every page of a record's confirmed page set (FR-PAGES-7) MUST identify that record.
- **FR-URLID-4**: The change MUST not alter any stored record.

### Functional Requirements: Query dimensions and the search channel (FR-QUERY)

- **FR-QUERY-1**: The discovery query plan MUST support the FR-DISC-6 dimensions (country, university, degree level, field, nationality, funding type, intake, requirements, deadlines), deterministically, over the registry and stored records. A dimension with no data MUST return "not covered" or "unknown", never an exclusion by guess.
- **FR-QUERY-2**: Country selection MUST compare ISO codes through the 004 country table; user-text alias matching stays in 005.
- **FR-QUERY-3**: The search channel MUST follow Decision D-8. If allowed, a search result MAY only create a pending candidate (capped, audited, never a record or fact), and ADR-0005 MUST be amended with a dated note.

### Functional Requirements: Languages (FR-LANG)

- **FR-LANG-1**: Grounding MUST work on Unicode text: letters and digits of any script form tokens, accented words are not split, composed and decomposed forms compare equal. A quote that differs by a word MUST still fail (ADR-0003 fail-safe kept).
- **FR-LANG-2**: The deterministic date parser MUST support the month names and numerals of each configured language and reject ambiguous forms (ADR-0017 kept).
- **FR-LANG-3**: Candidate-link keyword lists MUST be per language and configuration, with English as the existing default; the cap (5 per fetch) and denylist are unchanged.
- **FR-LANG-4**: A source in a language without grounding and date support MUST NOT be activated for verification, and the operator MUST see why.

### Functional Requirements: Follow-ups from 004 (FR-FOLLOW)

- **FR-FOLLOW-1**: Off-domain detail links MUST be handled per Decision D-9: only hosts and paths approved by an operator per source, recorded, never chosen by the model.
- **FR-FOLLOW-2**: EACEA's fetch failures MUST be classified from the fetch log (read-only) and the dominant cause addressed; before and after rates MUST be reported. No target rate is set in this spec.
- **FR-FOLLOW-3**: DAAD, Stipendium Hungaricum and KAUST MUST each get a recorded robots/terms review and a recorded decision; none is enabled before FR-SRCRULE-1 is live.
- **FR-FOLLOW-4**: The listing extractor's character cut MUST NOT silently lose a long listing's tail (Decision D-10).

### Process rules (Blueprint §23)

- **FR-PROC-1 (entry-point rule)**: Every capability MUST be reachable from an API route, the scheduler, application start, a migration or an operator CLI command, and MUST have a test that starts from that entry point (map below).
- **FR-PROC-2 (deviation stop rule)**: If implementation finds anything that differs from the Blueprint, the PRD or an ADR, work MUST stop and the owner MUST decide, with the decision recorded in both. Deviation D-1 above is recorded; ADR-0017, ADR-0012, ADR-0005 (if D-8 allows search) and ADR-0014 (per-source budget) need dated amendments.
- **FR-PROC-3**: All LLM calls added or changed by this feature MUST pass the 003 gate with a declared priority class; no call may bypass it. Import pre-checks make none.
- **FR-PROC-4 (free-tier gate)**: No source expansion step MUST be activatable before FR-THROTTLE-2 is live, no non-English or non-Latin source before FR-LANG-1, FR-LANG-2 and FR-LANG-4 are live, and none of the three robots-pending sources before FR-SRCRULE-1 is live.
- **FR-PROC-5**: Implementation runs on a free key; tests and CI use recorded or fake provider responses (constitution Principle V).

#### Entry-point map (FR-PROC-1)

Names marked "plan" are fixed by the plan and approved before tasks are written.

| Capability | Entry point | Test starts at |
|---|---|---|
| Sibling pages found and promoted (FR-PAGES-1..7) | scheduler step `drain_record_confirmation`; operator CLI `python -m app.services.record_confirmation run` | the step and the CLI `main`, fake gate, provider and fetch, intro-plus-siblings fixture |
| AZS fixture grounds; past deadline expires (FR-FACT-1..4) | the same step; scheduler tick; scholarship read route | the step, then the read route; the `record_trust` eval |
| Token rows written (FR-TOKEN-1..3) | any LLM-backed route, scheduler step and CLI (all through the gate) | `POST /scholarships/{id}/qa` and the monitor tick with a fake provider returning usage |
| Cost view and decision input (FR-TOKEN-4..5) | operator route (plan; extends `GET /monitoring/budget`) and an operator CLI report | the route as operator and as non-operator; the CLI |
| Jurisdiction columns and migration (FR-JUR-1..2) | the Alembic migration (owner role) | migration on a fixture of the 2026-12-08 registry shape (5 sources) |
| Institution rows and links (FR-JUR-3..5) | source approval route; `POST /discovery`; scheduler tick | the routes and the tick |
| Directory registration and bulk import (FR-IMPORT-1..7) | operator route and CLI (plan) | the CLI and route with a fixture directory and a fake fetch; the static "import never writes the registry" test |
| Queue, roles, audit (FR-GOV-1..4) | `GET /sources/candidates` (extended), approve/reject routes; the server role command | the routes as operator, reviewer (if any) and ordinary user |
| Approval cross-check (FR-GOV-3) | `POST /sources/candidates/{id}/approve` (existing route; plan confirms path) | the route with each mismatch case |
| robots enforcement (FR-SRCRULE-1..2, 5) | scheduler tick; `POST /monitoring/runs`; the confirmation step; the import | each entry point with a fixture robots.txt |
| Per-source budget (FR-SRCRULE-3) | the 003 gate via the scheduler tick | the tick with two sources and a per-source budget |
| Per-source rules enable/disable (FR-SRCRULE-4) | operator CLI (`source_rules`, existing) | the CLI, then the tick |
| Honest coverage (FR-COVERAGE-1..4) | `GET /coverage`; post-deploy checks | the route with the all-states fixture; the check script |
| Throttle and activation queue (FR-THROTTLE-1..6) | scheduler tick; operator route (plan) | the tick over simulated days with allowance 12 and 60 |
| URL identity (FR-URLID-1..4) | `POST /scholarships/match-url` | the route with the shared-homepage fixture |
| Query dimensions (FR-QUERY-1..2) | `POST /discovery` | the route with a multi-dimension fixture |
| Search candidate signal (FR-QUERY-3) | per D-8 | per D-8 |
| Unicode grounding, dates, keywords (FR-LANG-1..4) | the confirmation step; `POST /discovery`; `POST /scholarships/match-url` | the entry points with German, Hungarian, Arabic and Chinese fixtures |
| Off-domain approved hosts (FR-FOLLOW-1) | operator route/CLI to set hosts; the confirmation step | the step with an approved and an unapproved off-domain link |
| EACEA failure classification (FR-FOLLOW-2) | operator CLI report (plan) | the CLI against a fixture fetch log |
| Source review records (FR-FOLLOW-3) | operator CLI (plan) | the CLI |
| Listing tail not lost (FR-FOLLOW-4) | `POST /discovery`; the monitor tick | the entry points with a listing over the limit |
| Deploy and post-deploy checks | `scripts/deploy/deploy.ps1`, then `post_deploy_check.py` (new checks numbered after 004's 19) | the script's dry-run and the check list |

### Out of scope

- **The paid-tier decision itself** (O-1, D-1): 006 delivers the measurement and view; the owner decides afterwards. No paid key is assumed anywhere.
- **Lowering the monitoring interval** (O-2).
- **Matching dimensions, alias matching of user input, GPA handling, "Possibly" verdicts** (feature 005). 006's query plan compares ISO codes only.
- **Reading PDFs** linked from "Related Documents" (Decision D-6, recommended out).
- **Agent-layer changes** (011), application assistance (007), frontend and the coverage dashboard UI (008; the data is exposed by routes only), evals beyond the `record_trust` additions (009).
- **Live submission, SaaS tenancy, billing** (Phase 6).
- **Per-source agents** (A9: still one Discovery Agent; sources are connectors/rules).
- **Changing the embedding provider or model** (004 R-1) and a lighter model for savings (A14).
- **Any change to matching verdicts or the conflict-resolution rules** (a hash test pins `conflict_resolution.py`).
- **A self-serve in-product account recovery** (Blueprint §49).

### Key Entities

- **Source level / jurisdiction**: level, country code, region, optional institution, optional parent source.
- **Institution**: a `universities` row (name key plus country) with its programs; linked to its source and to scholarships found through it.
- **Directory (import source)**: an operator-approved official list used for bulk candidate import; records URL, approver, date, terms status.
- **Candidate (extended)**: pending source with pre-check results, robots verdict, terms note, level, country, origin, queue priority.
- **Seed pack**: a reviewed set of candidates for one country, approved as a unit with per-entry exceptions.
- **Robots verdict**: per source/host: fetched-at, rules summary for the paths used, crawl delay, change history.
- **Source terms record**: terms URL, note, reviewer, date, decision.
- **Page set (of a record)**: introduction page plus sibling pages, each with role, fingerprint, truncation flag, fetch outcome, and the evidence quotes anchored to it.
- **LLM usage row**: day, request type, priority class, source, input tokens, output tokens, measured/unmeasured; no text.
- **Per-source budget**: calls per day (and week) for background work on one source.
- **Activation queue**: approved sources waiting for capacity with position and reason.
- **Additional official host**: operator-approved extra host/path allowed as a source's detail-page location.

## Assumptions

- The production numbers in "Why this feature exists" are the owner's read-only facts of 2026-12-08; fixtures reproduce their shape (5 sources; 69 records; 16 confirmation rows), not production data.
- The HEC sibling pages are reachable by anchors on the introduction page, inside the program's own path. **Not verified in this session**: the plan must confirm this with a read-only fetch of one HEC program before fixing the rule; if they are reachable only by navigation script, the rule changes (and Decision D-6 may need a revisit).
- The 003 gate, backfill and monitoring classes, pending-classification queue, operator audit mechanism and 010's `audit_log` exist as delivered and are used unchanged except for token recording and a per-source budget (FR-TOKEN-3, FR-SRCRULE-3).
- The provider's responses carry usage numbers for Gemini generation and embedding calls; if not, rows are unmeasured (FR-TOKEN-2) and the plan finds the measurement route (assumption, not verified).
- There is one operator, the owner (A22). Whether a second human reviews is Decision D-3.
- The AZS miss may have a cause in the extraction prompt, the grounding rule or the stored-requirement filter; the spec assumes none and requires the investigation (FR-FACT-1).
- Directory pages that matter to the owner are parseable deterministically (HTML lists or tables); a directory that is not is out of automatic import (FR-IMPORT-7).
- The 360-minute monitoring interval stays (O-2). Capacity arithmetic uses the ledger's real figures after the plan reconciles the 12-06 numbers, not the "about 12" shorthand.
- New or changed tables work as the least-privilege role `scholarship_app`; migrations run as the owner and the role script is re-run after them (010, runbook §14).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On the intro-plus-siblings fixture, the record becomes `verified` with each quote tied to its page; with the eligibility sibling removed, with the deadline sibling removed, with any page truncated, and with a sibling on another host, it stays `listed`, in 100% of fixture cases.
- **SC-002**: A paraphrased quote fails to ground in 100% of fixture cases, including after the AZS fix; the AZS fixture yields grounded nationality (Pakistan, AJ&K), degree levels (bachelor, master, doctoral) and a deadline date of 20 March 2026, and an expired state when evaluated after that date.
- **SC-003**: A grounded past deadline expires a non-promoted record in 100% of fixture cases; an unparseable or ambiguous date expires nothing.
- **SC-004**: After deploy, a read-only **dry-run** over the 8 `not_qualified` records reports for each whether its sibling set supplies the missing fact, before any LLM call is spent. The spec states no promised number of promotions; the report is the measure.
- **SC-005**: 100% of LLM calls that reach the provider after deploy have a usage row (measured or marked unmeasured); a refused or deferred call has none; admission decisions are identical with and without measurement in the regression suite.
- **SC-006**: The cost view reproduces the sums of a fixture set exactly (tokens per type, class and source) and, with prices configured, the cost to the cent of the fixture arithmetic; with none configured it computes no cost.
- **SC-007**: After at least seven budget days of measurement, the paid-tier decision input section can be read without any estimate from the owner or developer: tokens per day by class, p50/p95 per call, deferral backlog and cost at configured prices.
- **SC-008**: The migration on the 2026-12-08 registry shape (5 sources) maps every unambiguous country code, keeps and flags everything else, and a second run changes nothing.
- **SC-009**: A fixture directory import writes 0 rows to the registry, makes 0 LLM calls, creates exactly the expected pending candidates, and records a reason class for every rejected entry in 100% of cases; the static test fails if any import path writes the registry.
- **SC-010**: Every approval mismatch case (domain, internal address, country, duplicate) is refused or flagged with a specific reason, and a duplicate returns a conflict, not a server error, in 100% of fixture cases; every approve/reject writes one audit row.
- **SC-011**: A fixture robots.txt disallowing a path results in 0 requests to that path from the tick, the confirmation step, the import and the run route in 100% of cases; an unreachable robots.txt produces the D-5 outcome and does not move source health.
- **SC-012**: A per-source budget of N defers the (N+1)th background call for that source and admits another source's call in 100% of fixture cases.
- **SC-013**: Coverage on the all-states fixture matches the known counts exactly; a source never fetched adds 0 to every "covered" count; no coverage text claims completeness. At first deploy the old and new counts are shown side by side.
- **SC-014**: In the simulated 12-calls-a-day run, background calls never exceed the allowance, the user-facing reserve is never taken, the documented order is followed, no item is dropped, and the same input with allowance 60 finishes sooner with an identical order and no tier-specific branch.
- **SC-015**: The shared-homepage fixture (3 records, 1 URL) returns no record for the homepage; a record's own page URL and any page of its set return that record; no stored record changes.
- **SC-016**: Each FR-DISC-6 dimension narrows the fixture result to the known answer; a dimension with no data returns "not covered" and not an empty "none".
- **SC-017**: German, Hungarian, Arabic and Chinese fixtures ground a true quote and parse an unambiguous date; a one-word change fails to ground; an ambiguous date is rejected.
- **SC-018**: EACEA failures over the 30-day log are 100% classified by cause; the report shows the rate before and after the fix; the three robots-pending sources each have a recorded review and decision; with D-9 chosen, an approved off-domain link verifies a fixture record and an unapproved one leaves it `listed`.
- **SC-019**: Every capability appears in the entry-point map with a test whose first call is its entry point (FR-PROC-1), and the tasks audit confirms it; no expansion source can be activated before the throttle, and no non-Latin source before Unicode grounding (FR-PROC-4), proven by tests.
- **SC-020**: The deploy script deploys 006 in one command with PASS/FAIL per step and the rollback command at any failure, and new post-deploy checks (numbered after 19) cover: the usage view returns, robots rules applied, coverage counts, the queue route, the homepage fixture (SC-015 style, read-only).

## Notes for manager

- **Process records when 006 ships** (FR-PROC-2): D-1 (paid tier after 006) in ADR-0012, Blueprint A14 / §22 / §47 ⚠️ 1 and PRD C-5 / OD-9; ADR-0017 amendment for the page set; ADR-0014 note for the per-source budget and token rows; ADR-0005 note if D-8 allows a search signal; Blueprint §22 rows, A17/A18, §29, §30.4, §50 ⚠️ 3 (closed by O-2), 5 and 6; PRD FR-DISC-8/9, FR-VERIFY-8, KPI-1/2.
- **Suggested ADRs** (not created; wait for consent): (1) "Official page is a same-program page set" (amends ADR-0017); (2) "Bulk candidate import and seed packs are governed, deterministic and candidate-only"; (3) "Expansion is throttled by measured headroom; tier is configuration only".
- **Ledger reconciliation** (Why section): the plan must explain 14 background calls on 12-06 against a background share of 12 before any capacity figure is quoted.
- The spec was committed on 2026-12-09 after the manager's follow-up prompt.

---

## Decisions (taken 2026-12-09)

(D-1 is the dated deviation recorded above; the open choices start at D-2.) Each decision lists options and a recommendation.

**D-2 Region model.** Controlled values for `region` and the `EU` entry.
- A: ISO 3166-2 subdivision codes for regions/states; supranational bodies as a separate level "supranational" with member lists kept out of 006.
- B: free text with a controlled spelling list per country.
- C: only country and institution; no region level in 006.
- **Recommend A**: codes are the only way to avoid the free-text problem already seen; the `supranational` level answers the `EU` entry honestly.
- **Decision:** A (ISO 3166-2 codes; level "supranational" for EU-type bodies; member lists out of 006). Manager, delegated.

**D-3 Roles.** Will a second human review sources in 006?
- A: keep one operator (the owner); build the queue, the audit and the cross-check; no new role.
- B: add a `reviewer` role limited to deciding queue items, granted only by a server command and audited; operator keeps everything else.
- C: reviewer plus per-country scopes.
- **Recommend B** if any second person is expected within a year (cheap to build now, hard to bolt on later); otherwise A. C is not justified by any stated need.
- **Decision:** B (owner, 2026-12-09): add a `reviewer` role limited to deciding queue items, granted and revoked only by a server command and audited; the operator keeps everything else; any number of people may hold the role. Owner context: the product is intended for market use with many reviewers later, and the owner explicitly wants COUNTRY-WISE reviewers (option C: a reviewer limited to chosen countries) to be possible later. Therefore the role model MUST be designed now so that per-country scopes can be added later without a schema rewrite or a change to existing audit rows (e.g. a role-assignment record that can carry an optional scope); option C itself is NOT built in 006.

**D-4 Bulk import governance.** Which official directories and which country packs go first, and how packs are reviewed.
- Directories: the owner names them (no list is invented here).
- Review: (A) every entry individually; (B) pack-level approval with per-entry exceptions, individual audit rows (recommended); (C) auto-approve entries passing all pre-checks (**rejected**: breaks A10 and FR-DISC-5).
- Directory parsing: deterministic only (recommended), with an operator-supplied CSV for directories that cannot be parsed; no LLM-based parsing.
- Caps: import cap per run and queue priority order (recommend: country in the owner's pack order, then institutions with an existing listing page, then the rest); numbers fixed in the plan from measured review time.
- **Decision:** Review B (pack-level approval with per-entry exceptions, individual audit rows); deterministic parsing only, plus an operator-supplied CSV for directories that cannot be parsed; no LLM parsing. Country pack order (manager assumption, owner did not answer; owner may change it before tasks): 1 Pakistan (HEC and Pakistani universities), 2 Germany + EU (Erasmus Mundus), 3 Hungary + Italy, 4 Gulf (Saudi Arabia). The plan's research proposes the official directories for these countries with their URLs and terms status; the owner approves the directory list before any import task runs. Caps and priority numbers are fixed in the plan.

**D-5 Unreachable robots.txt.**
- A: fail closed for candidates and new sources (not fetched until it is read); for already-active sources use the last good verdict for a bounded time, then pause the source and record it.
- B: fail open with a log.
- C: fail closed everywhere.
- **Recommend A**: never fetch a new source blindly; do not break a live source over one transient failure.
- **Decision:** A. Manager, delegated.

**D-6 Page set size, call shape, partial sets, PDFs.**
- Cap per record: 3, 5 or 8 pages. **Recommend 5** (introduction, eligibility, how to apply, related documents, one spare), configurable.
- One extraction call per record over the whole set with page markers (**recommended**: one call per record, quotes re-found per named page) versus one call per page (more calls on a 12-call day).
- Partial set (budget runs out or a page fails): promote only if both deadline and eligibility are already grounded from pages fetched in full; otherwise stay `listed`. **Recommend this.**
- PDFs on "Related Documents": **recommend out of 006**; record that a document link exists.
- Any truncated page blocks promotion (**recommend keep**: the ADR-0017 rule is unchanged).
- **Decision:** cap 5 pages per record (configurable); one extraction call per record when the set fits the model input limit, with page markers and quotes re-found per named page; partial-set rule as recommended; PDFs out of 006 (record that a document link exists); any truncated page blocks promotion. Manager, delegated.

**D-7 Priority order for the 12 background calls a day.**
- Recommended order: (1) monitoring of already-live sources that are due; (2) confirmation of records whose stated deadline is nearest in the future and not yet expired; (3) confirmation of other records, oldest attempt first; (4) first listing extraction of newly activated sources, in the owner's pack order; (5) candidate validation. Activation limit from trailing-window spare capacity.
- Alternative: new-source onboarding before confirmation (faster coverage, slower trust). **Not recommended** while `verified` is 0.
- Also decide: **enable the shipped deterministic extraction rules for HEC** (disabled since 003, needs the owner-approved parity check). **Recommend yes, after the parity check**: it is the largest single saving of free-tier calls; if declined, expect fewer sources activated per week.
- **Decision:** the recommended order (1)-(5) and the activation limit from trailing-window spare capacity. Enable the shipped deterministic HEC extraction rules ONLY after the 003 parity check passes and the manager reviews its result. Manager, delegated.

**D-8 Search channel and query dimensions.** Is an approved search tool allowed to nominate candidates?
- A: no search channel; query dimensions only over registry and stored records; ADR-0005 stands.
- B: search allowed as a **candidate signal only** (never a record, never a fact), capped, audited; amend ADR-0005; provider chosen by the owner (§47 ⚠️ 6-9 unresolved).
- C: search as an input to extraction. **Rejected**: contradicts FR-DISC-2 and A10.
- **Recommend A for 006, with the contract of B written down** so it can be added when the owner chooses a provider; the priority is P3 and nothing depends on it. Also decide whether 006 applies the 004 country table when selecting sources by country ("Germany" matched no source before); **recommend yes** (ISO normalisation only; alias matching of user text stays in 005).
- **Decision:** A for 006 (no search channel; ADR-0005 stands), with the contract of option B written in the plan so it can be added when the owner chooses a provider. Apply the 004 country table (ISO normalisation only) when selecting sources by country; alias matching of user text stays in 005. (Manager assumption; the owner did not answer.)

**D-9 Off-domain detail links (OQ-8).**
- A: operator-approved `additional official hosts` (host plus path prefixes) per source, shown in the registry and audited; a link is accepted only if it matches (**recommended**).
- B: require each such host to be its own approved registry source first.
- C: keep them `listed` forever.
- **Recommend A for sources the owner trusts (EACEA's programme hosts), B where the host is a different organisation**; both keep the model out of link choice.
- **Decision:** A for hosts of the same organisation (e.g. EACEA programme hosts), B where the host is a different organisation. Manager, delegated.

**D-10 Long listings (OQ-6).** Process the listing in deterministic segments within the budget (**recommended**, costs more calls per long page and must be throttled under D-7), record the cut as a coverage gap and keep the cut (cheapest), or raise the limit (rejected: the input limit is the grounding limit).
- **Decision:** deterministic segments within the budget, throttled under D-7. Manager, delegated.

**D-11 Per-source budget defaults and token prices.** The default is "no per-source budget" (existing behaviour). Recommend the plan proposes values from 7 days of measured token and call data, not guesses; the owner sets unit prices in configuration when the paid-tier decision approaches.
- **Decision:** as recommended (no per-source budget by default; values proposed from 7 days of measured data). Manager, delegated.

**D-12 Homepage collision scope.** Recommend 006 owns it (FR-URLID) as P2 before bulk import, because it concerns record identity and will get worse with scale; 005 only consumes the fixed behaviour. The alternative (leave to 005) leaves a known wrong-record path open during expansion.
- **Decision:** 006 owns it (FR-URLID, P2, before bulk import). Manager, delegated.

**D-13 Order of work inside 006.** Recommend: P1 (pages, AZS, tokens) first; then throttling and URL identity; then jurisdiction, robots enforcement and honest coverage; then roles/queue/cross-check; then bulk import; then languages (before any non-English source); then query dimensions and the follow-ups. The paid-tier decision is the owner's after at least seven budget days of measured data from the deploy of User Story 3.
- **Decision:** the recommended order. Manager, delegated.
