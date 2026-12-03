# API Contract Delta: 004 Trustworthy Scholarship Records

Written 2026-12-04. No route is removed or renamed; **no new HTTP route is added** (the confirmation step, maintenance commands and deploy scripts are scheduler or operator-CLI entry points, listed in the spec's entry-point map). Every change below is a new optional response field or a new value of an existing enum. Field names and types are proposals for the tasks phase; the schema files named are the ones that change.

## Backward-compatibility note

- **Added fields are optional with a default**, so a client written against 003 keeps parsing every response.
- **The one value change is the new enum member `listed`** on `verification_status`. A client that switches exhaustively on `verified | unverified | conflicting` must learn `listed`. There is no frontend yet (feature 008), so the only consumers are the project's own tests and the operator's scripts. After the migration, `listed` replaces `verified` on every pre-existing record (56 of 57 on 2026-12-04), so any client reading `verified` sees fewer records, not different ones.
- **Server code from before 004 cannot read `LISTED`** (plan, "Migration statement"); this is a deploy-order constraint, not a client one.
- Pydantic response models in this project are plain classes with defaults; a new optional field never changes validation of an old payload.

## 1. `verification_status` gains `listed` (all routes that return a record's status)

`GET /scholarships/{id}` (`schemas/scholarship.py`, `ScholarshipLifecycleView.verification_status`) and `POST /discovery` results (`schemas/discovery.py`, `DiscoveryResultItem.verification_status`).

```json
{ "verification_status": "listed" }
```

Meaning (ADR-0013): `listed` = named on an approved registry listing page; details not confirmed. `verified` = confirmed on the scholarship's own official page with a deadline (a date or an explicit non-date state) and at least one grounded eligibility requirement. Order of strength: `verified`, `listed`, `unverified`; `conflicting` is separate.

- `DiscoveryResultItem.verification_status` is retyped from `models.source.VerificationStatus` to the scholarship enum (`models.scholarship.VerificationStatus`). Today the type is the provenance enum while the value comes from the scholarship (`agents/discovery/agent.py:191`); with `listed` that would fail response validation. Cached results (`official_fetch.py:289,357`) report the scholarship's own status instead of the provenance row's.

## 2. `GET /scholarships/{id}` (`api/scholarships.py:20-34`): deadline state and evidence

Today: `id, name, lifecycle_status, verification_status, last_verified_at, deadline` (`schemas/scholarship.py`). New optional fields:

```json
{
  "deadline_state": "date",
  "official_page_url": "https://www.hec.gov.pk/english/scholarshipsgrants/...",
  "confirmed_at": "2026-12-12T09:14:03Z",
  "evidence": [
    { "fact": "deadline", "value_status": "known", "snippet": "Applications close on 15 January 2027.", "source_url": "https://..." },
    { "fact": "funding_status", "value_status": "known", "snippet": "The scholarship covers tuition and a monthly stipend.", "source_url": "https://..." }
  ]
}
```

- `deadline_state` is `date`, `rolling`, `not_applicable` or `unknown` (FR-VERIFY-1). `unknown` never qualifies a record for `verified`.
- `official_page_url` and `confirmed_at` are `null` until the confirmation step has found the page or promoted the record (they come from `record_confirmation`).
- `evidence` lists the facts that carry a grounded snippet (FR-VERIFY-9); a record with no confirmed facts returns `[]`. A snippet is at most 300 characters and is a verbatim quote from the page; it never contains secrets or page text beyond the quote.
- `countries` (list of ISO alpha-2 codes, may be empty), `country_groups` (raw group names, may be empty) and `country_raw` (the verbatim pre-004 value, or `null`) are returned with their `value_status` (decision R-4: `country` is the host / study country; a pre-004 `country` value has an unconfirmed meaning). The single `country` string keeps its place and is `null` unless exactly one code is known.
- Access level unchanged (any signed-in user, 404 on an unknown id).

## 3. `POST /scholarships/{id}/qa` (`api/qa.py:19-26`, `schemas/qa.py`)

New optional field `record_status` (`verified`, `listed`, `unverified`, `conflicting`). The confidence label rule changes (FR-VERIFY-6; ADR-0013 decision 3):

- For a `verified` record: unchanged (`verified` when the answer is grounded in the retrieved chunks at the strict threshold, `inferred` at the weaker threshold, `unknown` otherwise).
- For any other record status: the label is **capped at `inferred`**; it is never `verified`. A record with no indexed page still answers `unknown` (honest: no page, no grounded answer).

Example: `{ "answer_text": "...", "confidence": "inferred", "record_status": "listed", ... }`.

## 4. `MatchVerdict` (`POST /scholarships/{id}/match`, `GET /matches`, `POST /scholarships/match-url`; `schemas/match.py`)

New optional field `record_status`. `unverified_criteria` additionally lists every criterion decided from a stored field of a record whose status is not `verified`. Hard-constraint outcomes and the verdict itself are **unchanged** (constitution Principle II; the deterministic formula and the `ranking` order are untouched).

## 5. `GET /alerts` (`schemas/alert.py`, `AlertRead.change_summary`)

`change_summary` (a free JSON object today) gains the keys `verification_status` and, for the new AL-07 case (behind the manager's OQ-3 decision), `deadline_unknown: true`. No column changes. The `eligibility_changed` alert is no longer produced by a profile edit alone (AL-06).

## 6. `GET /coverage` (`schemas/discovery.py`, `CoverageSummary`)

New field `listed_opportunities_count` (integer, default 0), counted beside the existing `verified_opportunities_count` and never merged with it (ADR-0013 decision 3; FR-VERIFY-6). `verified_opportunities_count` keeps its definition (`verification_status == verified`, excluding closed and expired). After the migration it is 0 until the first record is promoted, and `claims_complete_coverage` stays `Literal[False]`.

## 7. `POST /scholarships/match-url` (`api/url_match.py`)

Response shape unchanged. Behaviour: each requirement's `confidence` is set by the deterministic grounding check, not copied from the model (FR-VERIFY-8; audit T-07). The stored record is `unverified` as today. Re-submitting the same URL replaces that page's index chunks instead of adding to them (FR-INDEX-2); this is invisible in the response.

## 8. `GET /monitoring/runs` and `GET /monitoring/runs/{id}` (`schemas/monitoring.py`, operator rules unchanged)

New integer `alerts_dropped` on `MonitoringRunRead` (default 0): owner x event pairs not alerted because the re-match cap was hit (AL-13). Access levels unchanged (010: list open to any signed-in user, detail operator-only).

## 9. Routes whose response does not change

`POST /discovery` keeps its shape apart from section 1; `GET /sources/candidates` keeps its shape (fewer duplicate pending rows, FR-SRC-1); `POST /monitoring/runs`, `GET /sources/health`, `GET /monitoring/budget` and `GET /metrics` are unchanged. No metric series is removed. **Proposed additions (names for the tasks phase, not committed): gauges `record_confirmation_state{state}` and `records_by_verification_status{status}`, read by the existing scrape-time collector pattern from 003.** `/metrics` stays token-protected and hidden from Caddy (010).

## 10. Operator CLIs (not HTTP; for completeness)

Module names approved 2026-12-04 (plan OQ-9): `python -m app.services.record_confirmation {status|dry-run|run --limit N}`, `merge_duplicates` and `reindex_chunks` (the earlier `normalize_countries` and `merge_candidates` were dropped on 2026-12-04: decision R-4 leaves nothing to convert and SQL 3 found 0 duplicate candidates). Each prints counts and reason classes only (no names, no page text, no secrets); each destructive one defaults to dry-run and needs `--apply`.
