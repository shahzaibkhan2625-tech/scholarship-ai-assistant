# Research: Source Coverage at Scale (006)

Written 2026-12-09 on branch `006-source-coverage-at-scale` (head `53b8744` + this plan). **Read-only.** No production access, no ssh. Public web fetches were made from the developer machine on 2026-12-09 (HTTP GET with a research User-Agent string, one request per URL, no crawling). Code facts were read from `main` at `5f6b5da` (as carried on this branch). Every finding below says whether it was **observed** (a fetch or a code read made now) or is a **hypothesis** (to be proven by a test named in the plan).

The six research items required by the task are R-1 to R-6. R-7 to R-13 are further findings made while reading, each with its effect on the plan.

---

## R-1. HEC sibling pages are real `<a href>` anchors inside the program's own path (observed) — STOP CONDITION NOT TRIGGERED

**Method**: fetched `https://www.hec.gov.pk/english/scholarshipsgrants/Pages/default.aspx` (HTTP 200, 127 207 bytes) and seven program introduction pages (all HTTP 200), then parsed the raw HTML for `<a>` elements with either quote style (the listing cards use single-quoted `href='...'`; a double-quote-only parse finds none, which is why the first attempt looked empty).

**Listing page**: 37 distinct program cards, each `<a class='read-more-arrow' href='/english/scholarshipsgrants/<PROGRAM>/Pages/default.aspx'>` (examples: `NBS`, `IPFP`, `LGSP`, `tfp`, `HAG`, `USP-GB`, `lao/AZS`, `lao/iutoic`, `ARL-FS/OIC`). Two cards point at a non-default page (`/Pages/FDP.aspx`, `/ASA/Pages/Approved-PhD-Supervisors.aspx`): the "program intro page" is not always `default.aspx`, so the sibling rule must not assume that file name.

**Sibling anchors found on the introduction pages** (the side navigation; the intro entry is marked `Currently selected`). Every sibling path starts with the intro page's own directory (`/english/scholarshipsgrants/<PROGRAM>/Pages/`):

| Program (intro page, all under `https://www.hec.gov.pk`) | Sibling anchors: text → path |
|---|---|
| `/english/scholarshipsgrants/NBS/Pages/default.aspx` | "Eligibility Criteria" → `/english/scholarshipsgrants/NBS/Pages/Eligibility-Criteria.aspx`; "Scholarship Award Process" → `.../NBS/Pages/Scholarship-Award-Process.aspx`; "How To Apply" → `.../NBS/Pages/How-To-Apply.aspx`; "Financial Support" → `.../NBS/Pages/Financial-Support.aspx`; "Downloads" → `.../NBS/Pages/Downloads.aspx`; "Freqently Asked Question" → `.../Freqently-Asked-Question.aspx`; "Contact Us" → `.../Contact-Us.aspx` |
| `/english/scholarshipsgrants/IPFP/Pages/default.aspx` | "Eligibility Criteria" → `.../IPFP/Pages/Eligibility-Criteria.aspx`; **"Application and Selection Procedure"** → `.../IPFP/Pages/How-to-Apply.aspx`; "Financial Support" → `.../Financial-Support.aspx`; also Objectives, Capacity Building, Current Updates, IPFP Placement, Responsibilities of Host Institutions / IPFP Fellows, Contact us |
| `/english/scholarshipsgrants/LGSP/Pages/default.aspx` | **"Criteria"** → `.../LGSP/Pages/Eligibility-Criteria.aspx`; "Terms & Conditions" → `.../Terms-Conditions.aspx`; "How to Apply" → `.../How-to-Apply.aspx`; "Financial Support"; "FAQs"; "Contact Us"; plus a one-off "Provisional Merit List ..." → `.../PML-LGS.aspx` |
| `/english/scholarshipsgrants/tfp/Pages/default.aspx` | "Eligibility Criteria" → `.../tfp/Pages/Eligibility-Criteria.aspx`; "Approved Regions and Universities" → `.../Approved-Regions.aspx`; "How To Apply" → `.../How-To-Apply.aspx`; "Student Service Portal" |
| `/english/scholarshipsgrants/lao/AZS/Pages/default.aspx` (the AZS page; **nested** program path `lao/AZS`) | "Eligibility Criteria" → `/english/scholarshipsgrants/lao/AZS/Pages/Eligibility-Criteria.aspx`; "How to Apply" → `.../lao/AZS/Pages/How-to-Apply.aspx`; "FAQs"; "Contact us" |
| `/english/scholarshipsgrants/HAG/Pages/default.aspx` | "Benefits" → `.../HAG/Pages/Benefits.aspx`; **"Criteria"** → `.../HAG/Pages/Criteria.aspx` (no How-to-Apply page exists); Objective; Success Stories; Gallery; Contact Us |
| `/english/scholarshipsgrants/USP-GB/Pages/default.aspx` | "Eligibility Criteria"; "Selection Procedure"; "How to Apply"; "Contact Us" (the intro entry carries no `Currently selected` marker on this page) |

**Conclusions that shape the design (observed)**:
1. The multi-page rule holds: 7 of 7 programs expose their sibling pages as ordinary anchors in the intro page's HTML, inside the intro page's own directory. The rule needs no script execution and no model.
2. **Link text and path disagree often** ("Criteria" → `Eligibility-Criteria.aspx`; "Application and Selection Procedure" → `How-to-Apply.aspx`; "Criteria" → `Criteria.aspx` with no apply page). A keyword rule must therefore match the **path slug or the anchor text**, not the text alone.
3. Some programs have no deadline-bearing page at all beyond the intro (HAG: Benefits, Criteria, Objective). The rule can find the page set; whether a deadline exists is still decided by grounding. Such a record stays `listed`. This is the honest outcome.
4. Programs have 4 to 11 siblings; many are irrelevant (Gallery, Success Stories, Contact Us, FAQs). The cap and a role-priority order are needed (decision P-3).
5. "Related Documents" (the brief's wording) is **not** a nav entry on these 7 pages; the nearest are "Downloads" (NBS) and "Terms & Conditions" (LGSP). Treat `documents` as a role matched by `download|document|form|terms` and recorded, not read.
6. Nested program paths (`lao/AZS`) mean "the program's own path" must be defined as the **directory of the found intro page**, not "the first path segment after `/scholarshipsgrants/`". Using the directory of the found page also keeps `lao/AZS` siblings apart from the parent `lao/Pages/default.aspx` (the "LEARNING OPPORTUNITIES ABROAD" parent page appears in the AZS page's breadcrumb links and must not be taken as a sibling; it is in `/lao/Pages/`, a different directory).

**robots.txt for `www.hec.gov.pk`**: `GET /robots.txt` returned **HTTP 404** (observed 2026-12-09). Under RFC 9309 a 4xx robots.txt means no restriction; the policy of decision P-6 records this as verdict `none_404`. No terms-of-use link was found on the pages fetched (the regex found none); the terms status stays "not reviewed" until the owner reviews it.

---

## R-2. The AZS page: the quote grounds; the cause of the 0-eligibility result is a hypothesis, not a fact

**Observed**: fetched `https://www.hec.gov.pk/english/scholarshipsgrants/lao/AZS/Pages/default.aspx` (HTTP 200). Its visible text after the confirmation step's own text conversion (`app.rag.loaders.load_html`, which decodes `&amp;` to `&`) is **1 115 characters**. The relevant paragraph, verbatim:

> `The Government Republic of Azerbaijan is providing three (3) scholarship slots for Pakistan/AJ&K national in bachelor, master and doctoral under “ Heydar Aliyev – International Educational Grant Program 2026/27" . As Azerbaijan Government require only three (3) nominations therefore one bachelor, one master and one doctoral candidate will be considered against available nominations. Deadline for applications on HEC scholarship portal is: 20 March 2026, (4:00 pm Pakistan Standard Time)`

(plus a zero-width space U+200B before "The" and after "Time"). The page has no other eligibility text; eligibility details are on the sibling `.../AZS/Pages/Eligibility-Criteria.aspx` page (R-1).

**Code path read**: `tools/extract_requirements.py` (prompt, `ExtractedRequirement`), `services/fact_grounding.py` (`quote_is_grounded`, `_value_in_quote`, `_ground_requirement`, `ground_facts`, `qualification`), `tools/ground_check.py` (`[a-z0-9]+` tokens, words of 3+ letters), `services/record_confirmation.py::_extract`, `scholarship_repo.store_confirmed_facts` (only `grounded` requirements are stored; `eligibility_grounded_count` counts `known` requirements whose category is not `other`).

**Experiments run now (no model, no database)**: with the real page text, the sentence "providing three (3) scholarship slots for Pakistan/AJ&K national in bachelor, master and doctoral" passes `quote_is_grounded` (substring found, `ground_check` overlap 1.0), and so does the longer quote ending "...Program 2026/27\" .". **So the quote check itself does not reject this page** when the model quotes it faithfully.

**Hypotheses for 0 grounded eligibility requirements (ranked; none proven)**:

| # | Hypothesis | Why plausible | What would prove it |
|---|---|---|---|
| H1 | **The requirement's `value` is not a substring of its quote.** `_value_in_quote` needs the value text (or every item of a list value) inside the quote. A model that answers `nationality = "Pakistani"` or `["Pakistan", "Azad Jammu and Kashmir"]` or `"Pakistan nationals"` fails: the quote has "Pakistan/AJ&K national" only | Ground check is strict by design (ADR-0017 decision 3); the prompt asks for a requirement "value" without saying it must be copied from the quote | A probe run (below) that prints the raw model reply and the per-requirement grounding result |
| H2 | **The model gave the statement the category `other`** (it describes "scholarship slots"), which `ELIGIBILITY_CATEGORIES` excludes, so the count stays 0 although the requirement is stored | The sentence is about slot counts, not "eligibility" in the model's reading | same probe |
| H3 | **The model returned no requirement at all** for a one-paragraph page whose only requirement-like sentence is a quota statement | The prompt is built for requirement lists; the page is 1 115 characters of mostly navigation | same probe |
| H4 | **The quote contains characters the page does not**: curly quotes `“`, the zero-width space, or `AJ&K` returned as `AJ&amp;K` or `AJ & K` | The page text has `“ Heydar` with a space and a straight `"` at the end; a model "cleaning" the quote breaks the substring test | same probe, plus a unit test of each variant |

H1 and H2 are the most likely. The existing 004 evidence is consistent with them: production shows `eligibility grounded` counts of 1, 0 and 3 on the other `not_qualified` records, so the grounder works on other pages.

**Proof method (decision P-5)**: a no-database `probe` subcommand of the confirmation CLI that takes a saved HTML file, makes **one** generate request under the backfill class through the 003 gate (the owner's free key, run on the developer machine, so it spends one request of the day's allowance), prints the raw model JSON, then the per-fact grounding verdict and the first failing reason. It makes the cause a measured fact before any rule is changed. Unit tests meanwhile pin each hypothesis with a fake provider reply (H1: `Pakistani`; H2: category `other`; H3: empty list; H4: altered quote), so the fix is tested whichever turns out true.

**Candidate fix, only if H1 is confirmed, without weakening the quote rule**: accept a requirement value when the *quote* contains a country alias that maps to the same ISO code as the value (the 004 country table: `lookup_alias`), and for a degree-level list when every level word appears in the quote. The quote must still be re-found verbatim at 1.0; a paraphrased quote still fails (FR-FACT-1). Values the table does not know (here "AJ&K") are accepted only if their text is in the quote.

**Expiry — what the code does today (observed)**: `store_confirmed_facts` stores a grounded date in `scholarships.deadline` but does not set the lifecycle state. The deadline sweep `expire_by_deadline` (`workflows/source_monitor/graph.py:423-450`) runs only inside a monitoring check of that source, including the cheap "unchanged" path (line 545-553) but not otherwise. HEC's `update_frequency` is `weekly` (seed), and 003 derives per-source cadence from it, so a deadline stored by the confirmation step can sit unexpired until HEC is next due (hypothesis **E1**: up to the cadence, about a week). **E2**: the sweep skips a record with no stored `deadline`; if the AZS deadline was not stored the sweep can never expire it. The owner's fact ("deadline_kind=date" on the one `no_eligibility` row, assumed to be AZS) supports E1, not E2. Proof: one read-only query in section R-5b. Design (plan story 2): expire in the confirmation step itself, and add a source-independent daily sweep (no fetch, no model).

---

## R-3. Token usage fields in the installed `google-genai` SDK (observed in `.venv`)

Package **`google-genai` 2.22.0** (`backend/.venv/Lib/site-packages/google_genai-2.22.0.dist-info`; `pyproject.toml` requires `>=2.22.0`). The repository wraps it in `app/core/llm.py` (`generate_text` → `client.models.generate_content`; `embed_texts` → `client.models.embed_content`; one choke point `_call`).

**Generate**: `GenerateContentResponse.usage_metadata` is a `GenerateContentResponseUsageMetadata` (`google/genai/types.py:8445`) with these fields (all `Optional`):
`prompt_token_count`, `candidates_token_count`, `thoughts_token_count`, `total_token_count`, `cached_content_token_count`, `tool_use_prompt_token_count`, plus per-modality `prompt_tokens_details`, `candidates_tokens_details`, `cache_tokens_details`, `tool_use_prompt_tokens_details`, and `traffic_type`.
Field descriptions quoted from the SDK: `candidates_token_count` — "The total number of tokens in the generated candidates"; `prompt_token_count` — "The total number of tokens in the prompt"; `thoughts_token_count` — "The number of tokens that were part of the model's generated 'thoughts' output, if applicable"; `total_token_count` — "The total number of tokens for the entire request".

**Caveat (observed, contradictory text in the SDK)**: the class docstring says "This data type is not supported in Gemini API." That sentence is boilerplate that conflicts with the converters: `models.py` lines 1717-1718 and 1756-1757 copy `usageMetadata` from the Gemini Developer API reply into `usage_metadata` (the `_from_mldev` converter), so the Gemini API **is expected** to fill it. This is not proven for our key until one real reply is read. Decision P-4: the first measured reply is a post-deploy check (a `measured = true` row exists), and the code treats any missing field as unmeasured.

**Output tokens must include thinking tokens**: `gemini-2.5-flash` (the configured generation model, `LLM_GENERATION_MODEL`) can spend `thoughts_token_count`, separate from `candidates_token_count`. If prices are applied only to `candidates_token_count` the cost is understated. The plan stores the three numbers separately and the cost view sums `candidates + thoughts` as output by default. *Whether the provider bills thinking tokens at the output rate must be read from the provider's price page when prices are configured; this research did not fetch it.*

**Embed**: `EmbedContentResponse` has `embeddings`, `metadata: EmbedContentMetadata` and `sdk_http_response`. Every usage-like field is documented **"Gemini Enterprise Agent Platform only"**: `EmbedContentMetadata.billable_character_count`, `ContentEmbeddingStatistics.token_count`, `.truncated`, `.tokens_details` (`types.py:9096-9181`, converter `_EmbedContentResponse_from_vertex` lines 1100-1114 fill them only on the Vertex path; `_EmbedContentResponse_from_mldev` lines 1055-1076 copies only `embeddings` and `metadata`). Our client uses `genai.Client(api_key=...)`, i.e. the Developer API. **Conclusion: an embed reply carries no token count on our path.**

**Effect on the spec (a deviation, recorded in plan "New deviations", N-1)**: spec FR-TOKEN-1 says output tokens are "zero for embeddings where the provider reports none". That contradicts FR-TOKEN-2 ("never as zero"). The plan records an embed row with `input_chars` measured (the sum of the texts' lengths, known locally) and tokens **unmeasured (NULL)**; it does not call `count_tokens` (an extra provider request on every embed, rejected as cost and quota against C-5).

---

## R-4. Official directories proposed for the D-4 country packs (all "needs owner approval")

**Method**: web search for each country's official institution list, then for each candidate URL: one GET (content type, size), one GET of `/robots.txt`, parse with Python's `robotparser` for the generic agent `*`, and a regex for terms/legal/privacy links on the page. Two clients were used (Python `urllib`, then `curl`) because three hosts failed TLS or bot checks in one of them; the table shows what was actually observed. **Every verdict below is a snapshot of 2026-12-09; the importer re-reads robots.txt itself (FR-IMPORT-3); nothing here is an approval.**

| Pack (order) | Directory (URL) | Owner organisation | Format observed | robots.txt observed | Terms / notes | Verdict for the plan |
|---|---|---|---|---|---|---|
| 1 Pakistan | `https://www.hec.gov.pk/english/universities/Pages/recognised.aspx` | Higher Education Commission (HEC), Pakistan | HTML, 647 206 bytes. **Not a table** (0 `<table>`, 0 `<tr>`): cards listing each institution's name and province/region. **Only 1 external anchor (a browser-upgrade link): no institution website URLs on the page** | `https://www.hec.gov.pk/robots.txt` → **404** (no robots.txt; RFC 9309: no restriction) | No terms link found by the regex; **owner review needed** | Usable for institution **names, sector and province** (deterministic card parse). **It cannot create candidate sources alone**, because a candidate needs a website host. The pack needs the owner-supplied CSV of institution website URLs (decision P-9), or a second directory that carries URLs. Needs owner approval |
| 1 Pakistan | `https://www.hec.gov.pk/english/universities/Pages/DAIs/HEC-recognized-Campuses.aspx` | HEC | HTML, 137 253 bytes (campuses of recognised institutions) | as above (404) | as above | Same limitation; useful only for campuses. Optional |
| 2 Germany | `https://www.hochschulkompass.de/en/higher-education-institutions/downloads.html` ("Download university lists") and `.../en/higher-education-institutions.html` | Hochschulrektorenkonferenz (HRK), "Higher Education Compass" | Not read: at fetch time the site answered **HTTP 503 "Wartungsarbeiten" (maintenance)** for every URL including robots.txt (curl); Python `urllib` failed TLS verification on this host. Per the search results the site offers downloadable lists; the criteria page says it covers state and state-recognised institutions | **Not read** (503) | **Not read** | **Unverified: cannot be proposed as importable yet.** Retry on another day before the owner approves. Fallback: the owner-supplied CSV. Needs owner approval |
| 2 EU | Erasmus Mundus catalogue `https://www.eacea.ec.europa.eu/scholarships/emjmd-catalogue_en` (redirects to `.../erasmus-mundus-catalogue_en`) | EACEA, European Commission | HTML 180 523 bytes | `https://www.eacea.ec.europa.eu/robots.txt` → 200, generic agent **allowed**, no crawl-delay | Links found: `/about-eacea/document-register/legal-background_en`, `legal-remedies_en`, a Commission vulnerability-disclosure policy | **Already a registered source** (EACEA). It is the monitored listing, not a new directory. For the EU pack, a second directory is needed: `https://www.deqar.eu/institutions` (EQAR/DEQAR) answers **403 behind a "bunny-shield" bot challenge** for scripted clients; it cannot be fetched automatically without circumventing the challenge, which we do not do. **EU pack institutions = owner CSV only**, or none. Needs owner approval |
| 3 Hungary | Stipendium Hungaricum host-institution list: path guessed `https://stipendiumhungaricum.hu/universities/` → **404** | Tempus Public Foundation | not found | `https://stipendiumhungaricum.hu/robots.txt` → 200, generic agent allowed | — | **No verified URL.** The Stipendium Hungaricum site is already a registered source (discovery off, R-2 review pending); its institution list lives at an unverified path. Also `https://www.oktatas.hu/felsooktatas` (Oktatási Hivatal) timed out from this network (connection error), robots not read. Hungary's legal list of higher-education institutions is Annex 1 of the Higher Education Act (Eurydice, via search), not a web directory. **Unverified; owner CSV or a later retry.** Needs owner approval |
| 3 Italy | MUR universities `https://www.mur.gov.it/it/aree-tematiche/universita`; portal `https://www.universitaly.it/` | Ministero dell'Università e della Ricerca (MUR) | MUR: **HTTP 403 "Just a moment..." (Cloudflare challenge)** for `/` pages and `robots.txt` (observed with `curl`); universitaly.it: HTTP 202 empty body, robots 202 empty | not readable (challenge) | not readable | **Not fetchable automatically** (bot challenge; we do not bypass it). Italy pack = owner CSV only, or retry later. Needs owner approval |
| 4 Gulf (Saudi Arabia) | Ministry of Education higher-education pages: `https://moe.gov.sa/en/education/ResidentsAndvisitors/pages/publicuniversitiesscholarships.aspx` → redirects to `https://moe.gov.sa/en/education/admission-and-registration` (200, 229 205 bytes) | Ministry of Education, Saudi Arabia | HTML page about admission and registration; a university list was **not** verified on it. The "Study in Saudi" platform host `studyinsaudi.moe.gov.sa` did not resolve/connect from this network (curl status 000) | `https://moe.gov.sa/robots.txt` → 200: `User-agent: *` / `Allow: /` (sitemap line points at a `portal-new.moe.gov.sa` host) | No terms link found | **Page exists and robots allows it, but no importable list verified.** Owner CSV, or a later check of the Study in Saudi list. KAUST is already a registered source (discovery off). Needs owner approval |

**Findings from R-4 that matter to the plan**:
1. **Only one of the six candidate directories (HEC) was both reachable and readable, and it carries names without URLs.** The honest reading of "bulk import from curated official directories" for the first four packs is: the importer ships and is tested on fixtures; the real directory content comes largely from **owner-supplied CSV files** (decision P-9) until a directory is verified reachable and parseable. The spec already allows this (D-4: "an operator-supplied CSV for directories that cannot be parsed").
2. **Two directories are behind bot challenges (MUR Cloudflare, DEQAR bunny-shield) and one was in maintenance (HRK).** Challenge responses must be classified as `blocked_challenge` (not `ok`, not a site failure) and never circumvented.
3. **Python `urllib` failed TLS verification for two hosts that `curl` reached (or reached further)**; the app's fetch goes through `safe_get` (httpx), so the importer's pre-check must record the exact failure class, not assume the site is down.
4. No terms-of-use link was detected on any readable page by regex; **terms status is a human field** (reviewer note, URL, date), not an automatic conclusion (FR-IMPORT-4).

---

## R-5. Read-only ledger query to test the "EMBED requests explain the 14 background calls on 2026-12-06" claim

**Code facts (observed)**: `app/services/llm_budget.py:105-113` returns "counted, not limited" when `allowance is None`; `Settings.llm_embedding_daily_allowance` defaults to `None` (`config.py:74`) and `llm_generation_daily_allowance` to 20 (`config.py:72`). The ladder offsets are `LLM_LADDER_OFFSET_BACKFILL=0`, `..._MONITORING=2`, `..._VALIDATION=4`. The ledger table is `llm_budget_ledger(budget_day, request_type, priority_class, event, count)` (`models/llm_budget.py`), with events `allowed`, `deferred`, `denied`, `provider_exhausted`, `discrepancy`, `avoided_unchanged`, `avoided_rules`. The confirmation step embeds each fetched page under the backfill class (004 D-2), so embed rows with class `backfill` are expected.

**Query the owner runs read-only (psql with the owner or the app role; `BEGIN READ ONLY`)**:

```sql
BEGIN READ ONLY;

-- 5a. The whole window, one row per key the gate writes
SELECT budget_day, request_type, priority_class, event, count
FROM llm_budget_ledger
WHERE budget_day BETWEEN DATE '2026-11-30' AND DATE '2026-12-07'
ORDER BY budget_day, request_type, priority_class, event;

-- 5b. The 2026-12-06 explanation: allowed calls by type and class
SELECT request_type, priority_class, count AS allowed
FROM llm_budget_ledger
WHERE budget_day = DATE '2026-12-06' AND event = 'allowed'
ORDER BY request_type, priority_class;

-- 5c. Background-only totals per day and type, to compare with the allowance of 12
SELECT budget_day, request_type, SUM(count) AS allowed_background
FROM llm_budget_ledger
WHERE event = 'allowed' AND priority_class <> 'user_facing'
  AND budget_day BETWEEN DATE '2026-11-30' AND DATE '2026-12-07'
GROUP BY budget_day, request_type
ORDER BY budget_day, request_type;

ROLLBACK;
```

**What the answer will show** (a prediction, not a result): if the explanation holds, on 2026-12-06 the `generate` rows sum to at most 12 background calls and the remainder of the 14 appears as `embed` rows with class `backfill`; the `embed` request type carries no allowance, so it is outside the 12. If `generate` background alone exceeds 12, the explanation is wrong and the ladder needs reading again (this is why the spec says the plan must not trust the "about 12" shorthand before this query is run).

**Result (owner, read-only, 2026-12-09)** — background `allowed` per budget day and request type:

| budget_day | generate | embed |
|---|---|---|
| 2026-11-30 | 6 | — |
| 2026-12-04 | 12 | — |
| 2026-12-06 | 12 | 2 |
| 2026-12-07 | 8 | 6 |
| 2026-12-08 | 6 | 6 |

On 2026-12-06 by class: generate monitoring 10, generate backfill 2, embed backfill 2, embed user_facing 1. **Conclusion: background GENERATE never exceeded 12; the calls above 12 on 2026-12-06 are EMBED, which has no allowance. The explanation holds; N-11 is closed.** (The owner's earlier "backfill 4" counted the 2 generate and 2 embed backfill calls together.)

### R-5b. Read-only query for the expiry hypothesis (E1/E2)

```sql
BEGIN READ ONLY;
SELECT s.id, s.name, s.deadline, s.lifecycle_status, s.verification_status, s.closing_status,
       rc.state, rc.deadline_kind, rc.eligibility_grounded_count, rc.last_reason, rc.updated_at AS confirmed_at,
       sr.last_checked_at, sr.update_frequency
FROM scholarships s
JOIN record_confirmation rc ON rc.scholarship_id = s.id
LEFT JOIN source_registry sr ON sr.id = (SELECT source_id FROM scholarship_sources ss WHERE ss.scholarship_id = s.id LIMIT 1)
WHERE rc.deadline_kind = 'date' AND rc.state = 'not_qualified';
ROLLBACK;
```

E1 is supported if `deadline` is set (past), `lifecycle_status` is not `expired`, and the source's `last_checked_at` is earlier than `confirmed_at`. E2 is supported if `deadline` is NULL. *(Column and table names used here were read from the models; `scholarship_sources` is the provenance link table named in the model. The query is a proposal: check the names against `\d` before running.)*

---

**Result (owner, read-only, 2026-12-09)** — the AZS-type record (deadline 2026-03-20, state `not_qualified`, last attempt 2026-12-07 09:19 UTC) is now lifecycle `EXPIRED` / verification `LISTED`: it was expired **later by the monitoring deadline sweep, not by the confirmation step**. Hypothesis **E1 is supported** (expiry waits for the source's next check); E2 (no stored deadline) is not. The plan's P-14 (expire inside the confirmation step, plus a daily source-independent sweep) **stays, as a timeliness fix, not a missing-behaviour fix.**

Also recorded: the **first production record became `VERIFIED` on 2026-12-08 09:19 UTC** (deadline 2026-12-14; its own page carried both facts), so the one-page rule works where one page carries both facts.

## R-6. Reviewer role: a design that lets a per-country scope be added later (decision D-3, owner 2026-12-09)

**What exists (observed)**: `users.is_operator` boolean (`models/user.py:21`), changed only by `python -m app.services.operator grant|revoke` (`services/operator.py`), audited with `audit_repo.record(db, user.id, "operator.grant", f"user:{user.id}")`. `require_operator` in `api/deps.py:39`. `audit_log(id, user_id, action, entity, at)` is append-only; the app role cannot update it.

**Design**: keep `users.is_operator` untouched (010's six operator-only capabilities and all their tests stay as they are) and add one table of **role assignments** that can carry an optional scope:

`role_assignment(id, user_id → users, role, scope_type NULL, scope_value NULL, granted_by, granted_at, revoked_at NULL, revoked_by NULL)`, with `role` ∈ {`reviewer`} in 006 (the operator stays on the boolean).

- In 006 only rows with `scope_type IS NULL AND scope_value IS NULL` can be created: "reviewer for every candidate". The CLI has no `--scope` option yet.
- The authorisation check is written **once** as `reviewer_may_decide(db, user, candidate)`: it passes when the user is an operator, or has an active reviewer assignment whose scope is NULL, or whose scope matches the candidate. In 006 the "scope matches" branch exists and is tested with a hand-inserted scoped row, but nothing creates one; it is dead-by-design code covered by a test so that the later change cannot bypass it.
- The decision record is written on the candidate (`candidate_sources.decision` JSONB: `{decided_by, role_used, scope_at_decision, snapshot}`) and an `audit_log` row (`source.approve` / `source.reject`, entity `candidate:<id>`). The scope in force at the time is inside `scope_at_decision`, so a later scope change never rewrites history.

**Exactly what a later "country-wise reviewer" change would add** (and nothing else):
1. A CLI option `--country PK` (and a refusal of unknown codes via the 004 country table) on `grant`/`revoke`, which writes `scope_type='country'`, `scope_value='PK'`.
2. A one-line widening of the queue query: `candidates WHERE reviewer_may_decide` (the function already evaluates scope; the queue today filters nothing for a NULL-scope reviewer).
3. A new audit text for the grant (e.g. `role.grant` with entity `user:<id>#reviewer[country=PK]`); existing audit rows stay as they are.
4. Tests for a scoped reviewer on out-of-scope candidates (403) and on an in-scope one (200).
No migration, no change to existing rows, no change to `users`. `candidate_sources.country_code` (data-model) is the attribute the scope compares against; it is added in 006 because jurisdiction (story 4) needs it anyway.

---

## R-7. Nothing reads robots.txt, and the fetch User-Agent is a placeholder (observed)

`grep -ri robot backend/app` finds no code that fetches or parses `robots.txt`; the only trace is the seed flag `robots_checked: false` in `backend/app/data/seeds/seed_sources.yaml` (on every seed entry, five of five). The fetch layer sends `User-Agent: ScholarshipAIAssistant/0.1 (+https://example.invalid/bot)` (`app/tools/web_fetch.py:28`): the contact URL is a reserved `.invalid` address. Robots rules are matched on the user-agent token, and a site operator cannot reach us from that URL. **Plan effect**: the robots module uses a configurable product token (`ScholarshipAIAssistant`) and the owner supplies a real contact page or address (decision P-6, owner action; no secret). Until set, importing from third-party directories is refused (a startup warning, and a pre-check failure `bot_contact_missing`).

## R-8. `get_by_official_url` can raise, not "return the first" (observed in code, not run)

`scholarship_repo.get_by_official_url` ends in `.scalar_one_or_none()` (`scholarship_repo.py:33-39`). With more than one row sharing the URL, SQLAlchemy raises `MultipleResultsFound`; the caller `url_match/graph.py:88` does not catch it. The Blueprint §50 ⚠️ 5 and the 004 follow-up say the function "returns the first record". **The code says otherwise**: a URL match on one of the 2 shared homepages (57 rows on 2026-12-04) most likely ends in a server error rather than an unrelated record. *Not run against production; proven by a test on the test database with two rows sharing one URL.* Plan effect: the fix (story 10) covers both outcomes (no unrelated record, no 500), and Blueprint §50 ⚠️ 5 is corrected when 006 ships (deviation N-2).

## R-9. `GET /sources/candidates` is open to every signed-in user (observed)

`api/sources.py:48-55`: the candidate list depends on `get_current_user`, not `require_operator`. 010's six operator-only capabilities (approve, reject, manual monitoring runs, fetch-log reads, run detail, candidate-validation reads) do not include the list itself. Once candidates carry pre-check results, robots verdicts and reviewer notes, the list must be restricted to operator and reviewer. This **narrows** an existing route (a student who could read candidates before gets 403): a contract change, listed in `contracts/api-delta.md` and recorded as deviation N-3 against FR-DISC-8's wording ("approving or rejecting").

## R-10. The gate's ladder favours backfill over monitoring (observed)

`llm_budget.py:105-117` and the offsets (backfill 0, monitoring 2, validation 4): a background class is admitted while the remaining allowance stays above reserve + offset. Backfill therefore keeps being admitted down to the reserve, two calls longer than monitoring (subject to the backfill daily share, `backfill_share`). The spec's priority order (D-7) puts monitoring of live sources first. Changing the ladder is a 003/ADR-0014 change and is **not** needed: the order is enforced by the order in which one background cycle selects work, and by an explicit per-day reservation for monitoring of due live sources (decision P-7). Recorded so the manager can see why the gate is not touched.

## R-11. The deterministic HEC extraction rules ship disabled; this is the largest lever on the free tier (observed)

`seed_sources.yaml` HEC `extraction_rules.deterministic` is present and disabled; `python -m app.services.source_rules set` enables it after the 003 parity check and owner approval (D-7 decision: only after the manager reviews the parity result). 006 does not enable it. The plan measures the call saving with the token measurement of story 3 and reports it before the owner decides.

## R-12. Listing extractor cuts at 20 000 characters (observed)

`extract_requirements_from_page` truncates to `page_text[:20000]`; the listing extractor has the same cut (004 OQ-6). The HEC listing page's visible text is far longer than the 1 115 characters of the AZS page, but the cut only matters for listings; the number of the HEC listing's characters was not measured. The design (D-10, story 13) segments deterministically at card boundaries; it is built only when a source's listing exceeds the cut, found by recording `listing_chars` in the fetch outcome first.

## R-13. Facts that were NOT verified in this research

- Whether the Gemini Developer API fills `usage_metadata` for our key (the SDK text is contradictory; R-3). The first real call settles it.
- Whether the provider bills thinking tokens at the output rate (price page not fetched).
- The terms of use of every directory in R-4 (no human review has been done).
- The contents of the HRK downloads (site in maintenance), any Hungarian or Italian official list reachable by script, and whether `studyinsaudi.moe.gov.sa` lists institutions.
- Any production number beyond the owner's 2026-12-08 facts in the spec.
