# ADR-0017: Official-Page Confirmation Is a Per-Record Workflow; a Fact Becomes Known Only With a Verbatim Quote Re-Found in the Page; `verified` Has One Writer

> **Scope**: Document decision clusters, not individual technology choices. Group related decisions that work together (e.g., "Frontend Stack" not separate ADRs for framework, styling, deployment).

- **Status:** Accepted
- **Date:** 2026-12-04
- **Feature:** 004 trustworthy scholarship records; implements ADR-0013 and amends nothing in it
- **Context:** ADR-0013 defines `verified` as "confirmed on the scholarship's own official page, with a deadline and eligibility" and leaves to feature 004 how that is checked. The code on 2026-12-04 has no way to do it. Every listing-created record stores the source homepage as its official URL (audit V-02; production check SQL 1: 57 of 57 records hold a bare host URL, 2 distinct values), because the extracted `detail_url` is never stored and the listing text has every `href` removed (audit P4-EL-2, `tools/extract_listing.py:99-106`). `verified` is set on a re-sighting, with no visit to the record's page (audit SM-03, V-01, IG-02). The extraction model labels its own fields `known` and `verified` and nothing checks them against the page (audit T-07). The `evidence_snippet` column exists and is never written (audit B-83). Production has 57 records, none with a deadline or a requirement row (SQL 4, SQL 5). The project rules are constitution Principle I (no fabrication) and Principle IV (registry-approved sources only).

## Decision

1. **Confirmation is a deterministic per-record workflow with its own state table, not an agent and not a column on `scholarships`.** The table `record_confirmation` keeps one row per record: its state (`pending`, `not_found`, `fetch_failed`, `deferred`, `extracted`, `not_qualified`, `promoted`), the page found, back-off, attempts, a reason class (never page or provider text), the page fingerprint, whether the page was truncated, the deadline kind and the count of grounded eligibility requirements. It runs from a scheduler step and an operator CLI, under feature 003's backfill priority class, so it spends only the backfill share of the daily allowance and never the user-facing reserve. A failure leaves the record unchanged; it never closes, expires or empties a record.
2. **A record's own page is found only from listing anchors inside the registry source.** The step re-fetches the source's listing page through the redirect-safe fetch and accepts an anchor (or its enclosing card or list item, at most three levels up) whose text contains the record's stored name verbatim. The resolved link must be on the source's registered host (compared after one shared `www.` normalisation), inside the source's `allowed_path_prefixes` when set, and different from the listing URL. Exactly one distinct accepted URL is "found"; none, several, an off-domain link or a link outside the prefixes is "not found" with a reason class, the record stays `listed`, and nothing is guessed. The language model is never the source of a link.
3. **A fact becomes `known` only with a verbatim evidence quote that the existing `ground_check` re-finds in the fetched page text at threshold 1.0, and whose value appears inside the quote.** The model's own `confidence` and `value_status` labels are ignored. The quote (at most 300 characters) is stored as the fact's evidence snippet: in `scholarship_fields.evidence_snippet` for scalar facts and in new nullable `evidence_snippet` columns for requirements and funding details. A date is accepted only if a date parsed deterministically from the quote equals the model's date; ambiguous numeric forms are rejected. A non-date deadline state (`rolling`, `not_applicable`) needs its own grounded sentence. A page longer than the model input limit is recorded as truncated and cannot promote a record.
4. **"Eligibility present" and "deadline present" (ADR-0013 decision 1) are defined as follows.** Eligibility: at least one requirement in a category other than `other`, `value_status = known`, with a quote grounded as in decision 3. Deadline: a known date, or an explicit non-date state with its own grounded quote and value-status; an unknown deadline does not qualify.
5. **`verified` has one writer.** `scholarship_repo.promote_to_verified` is called only by the confirmation step and re-checks ADR-0013 decision 1 from stored data inside the function (official-page flag, deadline state, grounded eligibility count, not `conflicting`). `mark_confirmed_by_monitoring` keeps its name and sets `listed`. No other code path sets `verified`.
6. **A record is indexed when its own page is found and fetched.** The page fetched by the confirmation step is the one indexed for Q&A, under the backfill class; a record whose page is never found is not indexed, and Q&A answers Unknown for it. (Recorded as deviation D-2 of the 004 spec.)

## Consequences

### Positive

- `verified` is checkable: a record carries the evidence for its deadline and eligibility, and an operator can read why a record is or is not verified from one table.
- The language model cannot launder a label into the data: the check is deterministic and reuses the grounding already trusted for listing names.
- Cost is bounded and visible: one extraction and one embedding request per record with a found page, inside the backfill share (about 57 records, about 10 days at 6 a day, estimate).
- Q&A is no longer fed text from the wrong page, because only a record's own page is indexed.

### Negative

- If few records resolve a link (HEC cards whose anchor text is generic, EACEA entries that link off-domain), few records become `verified`; the rest stay `listed`. This is the honest outcome, and a `dry-run` subcommand reports it before any model request is spent.
- A strict quote check rejects facts the page words differently from the model's quote; such a fact stays unknown and the record stays `listed`. Loosening it is a plan amendment, not a silent change.
- One more per-record table and one more scheduled step to operate; one more HTTP fetch per record, paced by each source's own delay.
- Records that never resolve a page are never indexed, so Q&A cannot answer about them.

## Alternatives Considered

- **Ask the model for the detail URL.** Rejected: it never sees an `href`, so any link is invented or visible text (audit P4-EL-2).
- **Follow every link on the listing page.** Rejected: breaks Principle IV and the registry fetch gate.
- **Enable HEC's deterministic rule set and use its `detail_url` selector.** Rejected for 004: that rule set ships disabled and needs an owner-approved parity check (feature 003); 004 cannot depend on it.
- **Trust the model's `confidence="verified"` label.** Rejected: nothing checks it against the page (audit T-07).
- **Keep confirmation state as columns on `scholarships`.** Rejected: what a record means stays a 004 matter, and the state table is droppable (same reasoning as 003's pending-classification table).
- **Index the listing page under every record.** Rejected: puts other records' text behind every answer.

## References

- `specs/004-trustworthy-scholarship-records/spec.md` (FR-VERIFY-1..11, FR-INDEX-1, deviation D-2), `plan.md` ("How the confirmation step finds each record's own official page", "Story 3: evidence snippet"), `research.md` (R-01, R-05, R-06, R-07, results of the 2026-12-04 read-only checks), `data-model.md` (`record_confirmation`)
- `docs/full-project-audit.md` rows V-01, V-02, SM-03, IG-02, P4-EL-1, P4-EL-2, P4-EL-3, T-07, RD-02, B-79, B-83
- Related ADRs: ADR-0013 (the meaning of `verified` and `listed`), ADR-0009 (amended 2026-12-04), ADR-0014 (the budget gate and priority classes), ADR-0005 and ADR-0010 (link extraction and the fetch guard), ADR-0016 (redirect-safe fetch)
