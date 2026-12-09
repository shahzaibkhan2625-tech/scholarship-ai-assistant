"""The official-page confirmation step (004 FR-VERIFY-1, 3, 4, 11; ADR-0013, ADR-0017; research R-05, R-06, R-09).

For each `listed` record: find its OWN page from the registry listing's anchors (never from the model), fetch it and the
few sibling pages of the same programme that it links to (006), extract ONCE over that page set, ground every fact
against one page's own text with a deterministic check, store the grounded facts with their evidence and page, index the
fetched pages, and promote the record to `verified` ONLY when ADR-0013 decision 1 holds (in
`scholarship_repo.promote_to_verified`, the single writer). Anything else stays `listed` with a recorded reason class.
When the pages of a set state different deadlines the record is marked `conflicting` instead (plan P-19).

It is a deterministic workflow, not an agent. Every provider request (the extraction and the embedding of the page) is
made inside `llm_priority(Priority.BACKFILL)`, so the budget gate keeps the user-facing reserve intact and the daily
backfill share bounds the work. Failure rules (spec FR-VERIFY-11, tasks T530):

- a gate refusal  -> `deferred`, `gate_deferred`, retried at the gate's own retry time, the pass stops, no attempt counted;
- quota or outage -> `deferred`, `provider_quota` / `provider_error`, the pass stops; an unparseable reply -> `provider_parse`,
  the pass continues; a missing key counts no attempt (the provider was never reached);
- a fetch failure -> `fetch_failed` with back-off, and source health is never touched (the step does not log fetches);
- a truncated page, a missing deadline or no grounded eligibility -> `not_qualified`, the record stays `listed` and the
  facts that did ground are kept;
- any other exception rolls back and leaves the record, `last_verified_at` and the lifecycle as they were.

`official_scholarship_url` is replaced only on promotion. Nothing here logs a name, a URL path, page text or a secret.

Operator CLI: `python -m app.services.record_confirmation {status | dry-run | run --limit N | probe --html FILE --url URL}`.
`probe` is a one-off diagnosis of one saved page: one provider request, no database."""

import argparse
import hashlib
import json
import logging
import sys
import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.hosts import normalize_host
from app.core.llm_gate import (
    LlmBudgetDeferred,
    LlmError,
    LlmGateNotInstalled,
    LlmPriorityMissing,
    LlmQuotaExhausted,
    LlmResponseUnparseable,
    LlmTemporarilyUnavailable,
    Priority,
    RequestType,
    llm_priority,
)
from app.core.llm_usage import llm_source
from app.data.repositories import record_confirmation_repo, record_page_repo, scholarship_repo
from app.data.repositories.db import safe_rollback
from app.models.scholarship import Scholarship, VerificationStatus
from app.models.source import AccessMethod, ScholarshipSource, SourceRegistry, SourceStatus
from app.rag.embed import ingest_html_page
from app.rag.loaders import load_html
from app.services import content_fingerprint, field_authority
from app.services.conflict_resolution import SourceValue, resolve_conflict
from app.services.fact_grounding import (
    DeadlineScan,
    explain_requirement,
    ground_facts,
    ground_facts_for_set,
    scan_sibling_deadlines,
)
from app.sources.connectors.official_fetch import resolve_fetch_target
from app.tools.extract_requirements import (
    SetPage,
    build_page_prompt,
    extract_requirements_from_page,
    extract_requirements_from_pages,
    parse_reply,
    request_reply,
    select_pages_for_prompt,
)
from app.tools.find_detail_link import DetailLinkResult, find_detail_links
from app.tools.find_sibling_pages import SiblingPages, find_sibling_pages
from app.tools.web_fetch import fetch_url

logger = logging.getLogger(__name__)

__all__ = ["DrainResult", "SourceReport", "drain_record_confirmation", "dry_run", "main", "status_report"]

_APPROVED = (SourceStatus.ACTIVE, SourceStatus.FAILING)  # `failing` is approved-but-degraded (ADR-0008)
_DRY_RUN_LIMIT = 100000


def _sleep(seconds: float) -> None:
    """The one place the step waits (the source's own pacing): a test seam."""
    time.sleep(seconds)


@dataclass
class DrainResult:
    considered: int = 0  # due `listed` records the pass looked at
    promoted: int = 0
    not_qualified: int = 0
    not_found: int = 0
    fetch_failed: int = 0
    deferred: int = 0  # a gate refusal
    provider_failed: int = 0  # quota, outage, unparseable reply, missing key
    errors: int = 0  # an unexpected exception: rolled back, nothing changed
    stopped: str | None = None  # the reason class that ended the pass early

    def line(self) -> str:
        return " ".join(f"{k}={v}" for k, v in self.__dict__.items() if v not in (None, 0) or k == "considered")


@dataclass
class SourceReport:
    domain: str
    counts: Counter = field(default_factory=Counter)


# -- selection -------------------------------------------------------------------------------------------------------------


def _approved_source(db: Session, scholarship_id) -> SourceRegistry | None:
    stmt = (
        select(SourceRegistry)
        .join(ScholarshipSource, ScholarshipSource.source_id == SourceRegistry.id)
        .where(
            ScholarshipSource.scholarship_id == scholarship_id,
            SourceRegistry.status.in_(_APPROVED),
            SourceRegistry.access_method == AccessMethod.WEB,
        )
        .order_by(ScholarshipSource.retrieved_at.asc(), SourceRegistry.id.asc())
    )
    return db.execute(stmt).scalars().first()


def _group_by_source(db: Session, ids: Sequence) -> list[tuple[SourceRegistry | None, list[Scholarship]]]:
    """The due records grouped by their approved source, in the order each source first appears, so a source's listing
    page is fetched once per pass. Records with no approved source are grouped under `None`."""
    groups: dict[object, tuple[SourceRegistry | None, list[Scholarship]]] = {}
    for scholarship_id in ids:
        scholarship = db.get(Scholarship, scholarship_id)
        if scholarship is None or scholarship.verification_status != VerificationStatus.LISTED:
            continue
        source = _approved_source(db, scholarship_id)
        key = source.id if source is not None else None
        groups.setdefault(key, (source, []))[1].append(scholarship)
    return list(groups.values())


def _prefixes(source: SourceRegistry) -> tuple[str, ...]:
    return tuple((source.extraction_rules or {}).get("allowed_path_prefixes") or ())


def _delay(source: SourceRegistry) -> float:
    value = (source.constraints or {}).get("min_request_delay_seconds")
    return float(value) if isinstance(value, (int, float)) and value > 0 else 0.0


def _source_names(db: Session, source: SourceRegistry) -> list[str]:
    """The names of EVERY record linked to the source, not only the due ones: the finder must know the other records of
    the listing so that a container holding a neighbour's card is never taken for this record's card."""
    stmt = (
        select(Scholarship.name)
        .join(ScholarshipSource, ScholarshipSource.scholarship_id == Scholarship.id)
        .where(ScholarshipSource.source_id == source.id)
        .distinct()
    )
    return list(db.execute(stmt).scalars().all())


def _find_links(
    db: Session, source: SourceRegistry, listing_url: str, html: str, records: list[Scholarship]
) -> dict[str, DetailLinkResult]:
    names = _source_names(db, source)
    for record in records:  # a due record is always among the names
        if record.name not in names:
            names.append(record.name)
    found = find_detail_links(
        html, listing_url=listing_url, source_domain=source.domain, names=names, allowed_path_prefixes=_prefixes(source)
    )
    return {record.name: found[record.name] for record in records}


# -- one record ------------------------------------------------------------------------------------------------------------


def _outcome(db: Session, scholarship_id, now: datetime, **kwargs) -> None:
    record_confirmation_repo.record_outcome(db, scholarship_id, now=now, **kwargs)
    db.commit()


@dataclass(frozen=True)
class _Fetched:
    """One page of a record's set that was fetched."""

    page: SetPage
    html: str
    fingerprint: str


@dataclass(frozen=True)
class _PageSet:
    fetched: list[_Fetched]  # the intro first, then the siblings in their fetch order
    failed: list[tuple[str, str]]  # (url, role) of siblings that could not be fetched
    siblings: SiblingPages

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256("\n".join(f.fingerprint for f in self.fetched).encode("utf-8")).hexdigest()


def _page_text(html: str, url: str) -> str:
    return load_html(html, source_url=url, scholarship_id="").text


def _find_siblings(source: SourceRegistry, intro_url: str, html: str, listing_url: str) -> SiblingPages:
    if settings.confirm_max_pages <= 1:  # the intro page only
        return SiblingPages(pages=[], rejected=[])
    return find_sibling_pages(intro_url, html, source.domain, _prefixes(source), listing_url=listing_url)


def _build_page_set(source, intro_url: str, html: str, listing_url: str, fetch, sleep) -> _PageSet:
    """Fetch the siblings of an already fetched intro page, paced like every fetch of the source. A sibling that cannot be
    fetched, or that redirects to another host, is recorded and left out: it never aborts the record."""
    siblings = _find_siblings(source, intro_url, html, listing_url)
    intro = _Fetched(SetPage(intro_url, "intro", _page_text(html, intro_url)), html, content_fingerprint.fingerprint_html(html))
    fetched, failed = [intro], []
    delay = _delay(source)
    for url, role in siblings.pages:
        if delay > 0:
            sleep(delay)
        page = fetch(url)
        landed = normalize_host(urlparse(page.final_url or url).netloc)
        if not page.success or not page.html or landed != normalize_host(urlparse(url).netloc):
            failed.append((url, role))
            continue
        fetched.append(
            _Fetched(SetPage(url, role, _page_text(page.html, url)), page.html, content_fingerprint.fingerprint_html(page.html))
        )
    return _PageSet(fetched, failed, siblings)


def _page_rows(pages: _PageSet, left_out: Sequence[SetPage], now: datetime) -> list[record_page_repo.PageRow]:
    """The record's page set as it is stored: the pages in fetch order, then those over the cap or not allowed."""
    by_url = {f.page.url: f for f in pages.fetched}
    too_big = {p.url for p in left_out}
    ordered = [(pages.fetched[0].page.url, "intro")] + pages.siblings.pages
    rows = []
    for url, role in ordered:
        found = by_url.get(url)
        if found is None:
            rows.append(record_page_repo.PageRow(url=url, role=role, position=len(rows), outcome="fetch_failed"))
            continue
        skipped = url in too_big
        rows.append(
            record_page_repo.PageRow(
                url=url, role=role, position=len(rows), outcome="skipped_size" if skipped else "fetched",
                fingerprint=found.fingerprint, fetched_at=now,
                truncated=not skipped and len(found.page.text) > settings.confirm_model_input_chars,
            )
        )
    for outcome, links in (("skipped_cap", pages.siblings.capped), ("not_included", pages.siblings.excluded)):
        for url, role in links:
            rows.append(record_page_repo.PageRow(url=url, role=role, position=len(rows), outcome=outcome))
    return rows


def _not_qualified_reason(promotion_reason: str, scan: DeadlineScan, rows) -> str:
    """The recorded reason: a deadline conflict first; otherwise, when a fact is missing, what kept a page from being read."""
    if scan.conflicts:
        return "sibling_deadline_conflict"
    if promotion_reason in ("no_deadline", "no_eligibility"):
        outcomes = {r.outcome for r in rows}
        for outcome, reason in (
            ("fetch_failed", "sibling_fetch_failed"),
            ("skipped_size", "page_set_size"),
            ("skipped_cap", "page_set_partial"),
            ("not_included", "page_set_partial"),
        ):
            if outcome in outcomes:
                return reason
    return promotion_reason


def _sibling_conflict(grounded, scan: DeadlineScan, source, now):
    """The conflict between the extracted answer (a date, or "rolling" / no deadline) and the dates the pages state,
    through the UNCHANGED policy: all come from the same official source at the same time, so it cannot pick one.
    Returns it with each value's evidence."""
    answer = grounded.deadline.isoformat() if grounded.deadline is not None else grounded.deadline_kind
    stated = [(answer, grounded.deadline_evidence_url, grounded.deadline_snippet)]
    stated += [(c.deadline.isoformat(), c.url, c.quote) for c in scan.conflicts]
    resolution = resolve_conflict(
        [SourceValue(source_id=str(source.id), value=value, is_official=True, retrieved_at=now, reliability="high")
         for value, _, _ in stated]
    )
    evidence = {value: {"evidence_url": url, "evidence_snippet": quote} for value, url, quote in stated}
    return resolution, evidence


def _extract(db, record, source, pages: _PageSet, now, extract, extract_pages, index, result: DrainResult) -> bool:
    """Extract (ONE request), ground, store, index and promote one record whose pages were fetched. Returns True when the
    pass must stop (the gate refused or the provider is out)."""
    link_url = pages.fetched[0].page.url
    included, left_out = select_pages_for_prompt([f.page for f in pages.fetched])
    try:
        if len(included) == 1:
            extracted = extract(included[0].text, source_url=link_url)
        else:
            extracted = extract_pages(included, source_url=link_url)
    except LlmPriorityMissing:
        raise
    except (LlmBudgetDeferred, LlmTemporarilyUnavailable, LlmGateNotInstalled) as exc:
        retry_at = getattr(exc, "retry_at", None) or now + timedelta(seconds=settings.llm_unavailable_retry_seconds)
        _outcome(db, record.id, now, state="deferred", last_reason="gate_deferred", retry_at=retry_at, official_page_url=link_url)
        result.deferred += 1
        result.stopped = "gate_deferred"
        return True
    except LlmQuotaExhausted as exc:
        _outcome(db, record.id, now, state="deferred", last_reason="provider_quota", attempted=True,
                 retry_at=exc.retry_at, official_page_url=link_url)
        result.provider_failed += 1
        result.stopped = "provider_quota"
        return True
    except LlmResponseUnparseable:
        _outcome(db, record.id, now, state="deferred", last_reason="provider_parse", attempted=True, official_page_url=link_url)
        result.provider_failed += 1
        return False  # an unparseable reply is per record: the next record may be fine
    except LlmError as exc:
        reached = type(exc).__name__ != "LlmNotConfiguredError"  # a missing key never reached the provider
        _outcome(db, record.id, now, state="deferred", last_reason="provider_error", attempted=reached, official_page_url=link_url)
        result.provider_failed += 1
        result.stopped = "provider_error"
        return True

    grounded = ground_facts_for_set(included, extracted)
    scan = DeadlineScan()
    if len(pages.fetched) > 1 and grounded.deadline_kind is not None:  # a single page behaves as in 004
        scan = scan_sibling_deadlines([f.page for f in pages.fetched], grounded.deadline, today=now.date())
    if scan.conflicts:
        resolution, conflict_evidence = _sibling_conflict(grounded, scan, source, now)
    else:
        resolution, conflict_evidence = _deadline_resolution(db, record, grounded, source, now), None
    rows = _page_rows(pages, left_out, now)
    scholarship_repo.store_confirmed_facts(
        db, record.id, grounded, source_id=source.id, now=now, deadline_resolution=resolution,
        conflict_evidence=conflict_evidence, pages=rows,
        old_cycle=[
            {"value": d.deadline.isoformat(), "evidence_url": d.url, "evidence_snippet": d.quote} for d in scan.old_cycle
        ],
    )
    _outcome(
        db, record.id, now, state="extracted", attempted=True, official_page_url=link_url,
        page_fingerprint=pages.fetched[0].fingerprint, page_set_fingerprint=pages.fingerprint,
        pages_fetched=sum(1 for r in rows if r.outcome == "fetched"),
        pages_skipped=sum(1 for r in rows if r.outcome in ("skipped_cap", "skipped_size", "robots_blocked")),
        truncated=grounded.truncated, deadline_kind=grounded.deadline_kind,
        eligibility_grounded_count=grounded.eligibility_grounded_count,
    )

    stop = False
    for found in pages.fetched:  # D-2 and FR-PAGES-7: the record's own pages are what is indexed
        stop = _index_page(index, found.html, found.page.url, record, result)
        if stop:
            break
    promotion = scholarship_repo.promote_to_verified(db, record.id, now=now)
    if promotion.promoted:
        result.promoted += 1
    elif promotion.reason != "already_verified":
        _outcome(db, record.id, now, state="not_qualified", last_reason=_not_qualified_reason(promotion.reason, scan, rows))
        result.not_qualified += 1
    return stop


def _index_page(index, html: str, link_url: str, record, result: DrainResult) -> bool:
    """Best effort: a failure to index never undoes the extraction. A refusal or an outage of the embedding provider ends
    the pass (the next record would be refused too)."""
    try:
        # the store step has just updated the row: its degree level and its single country code are the stored ones
        index(
            html, source_url=link_url, scholarship_id=str(record.id),
            degree_level=record.degree_level.value if record.degree_level else None, country=record.country,
        )
    except LlmPriorityMissing:
        raise
    except LlmError as exc:
        logger.info("confirmation index refused: %s", type(exc).__name__)
        result.stopped = result.stopped or "index_refused"
        return True
    except Exception as exc:  # noqa: BLE001 - e.g. the vector store is not configured: indexing is best effort
        logger.info("confirmation index failed: %s", type(exc).__name__)
    return False


def _deadline_resolution(db, record, grounded, source, now):
    """The UNCHANGED conflict policy decides a disagreement between the stored deadline and the confirmed one (004 FR-VERIFY-10).
    A stored value counts as official only when an earlier confirmation stored it with its evidence."""
    if grounded.deadline_kind != "date" or grounded.deadline is None or record.deadline is None:
        return None
    stored_field = scholarship_repo.field_row(db, record.id, "deadline")
    official = field_authority.came_from_confirmation(stored_field)
    stored_at = (stored_field.last_verified_at if official and stored_field.last_verified_at else None) or record.retrieved_at
    return field_authority.resolve_confirmed_vs_stored(
        stored_value=record.deadline, stored_official=official, stored_at=stored_at,
        new_value=grounded.deadline, new_at=now, source_id=str(source.id),
    )


def _process_record(
    db, record, source, listing_url, links, fetch, sleep, extract, extract_pages, index, now, result: DrainResult
) -> bool:
    link = links[record.name]
    if not link.found:
        _outcome(db, record.id, now, state="not_found", link_reason=link.reason)
        result.not_found += 1
        return False

    delay = _delay(source)
    if delay > 0:
        sleep(delay)
    page = fetch(link.url)
    if not page.success or not page.html:
        _outcome(db, record.id, now, state="fetch_failed", last_reason="fetch_error")
        result.fetch_failed += 1
        return False

    pages = _build_page_set(source, link.url, page.html, listing_url, fetch, sleep)
    row = record_confirmation_repo.get(db, record.id)
    if row is not None and row.state == "not_qualified" and row.official_page_url == link.url and _same_pages(row, pages):
        # the same pages that did not qualify last time: no provider request, only a longer wait
        _outcome(db, record.id, now, state="not_qualified", last_reason=row.last_reason)
        result.not_qualified += 1
        return False

    return _extract(db, record, source, pages, now, extract, extract_pages, index, result)


def _same_pages(row, pages: _PageSet) -> bool:
    if row.page_set_fingerprint:
        return row.page_set_fingerprint == pages.fingerprint
    # a row written before page sets knows the intro page only
    return len(pages.fetched) == 1 and row.page_fingerprint == pages.fetched[0].fingerprint


def _process_source(db, source, records, fetch, sleep, extract, extract_pages, index, now, result: DrainResult) -> bool:
    """One source's due records. Returns True when the whole pass must stop."""
    if source is None:
        for record in records:
            _outcome(db, record.id, now, state="not_found", last_reason="source_not_approved")
            result.not_found += 1
        return False

    listing_url = resolve_fetch_target(source).url
    listing = fetch(listing_url)  # ONCE per source per pass
    if not listing.success or not listing.html:
        for record in records:
            _outcome(db, record.id, now, state="fetch_failed", last_reason="fetch_error")
            result.fetch_failed += 1
        return False
    links = _find_links(db, source, listing_url, listing.html, records)

    for record in records:
        try:
            with llm_source(source.id):  # 006 FR-TOKEN-1: the extraction and the indexing serve this source
                stop = _process_record(
                    db, record, source, listing_url, links, fetch, sleep, extract, extract_pages, index, now, result
                )
            if stop:
                return True
        except LlmPriorityMissing:
            raise  # a programming error, never an outage
        except Exception as exc:  # noqa: BLE001 - nothing of this record was committed: roll back and go on
            safe_rollback(db)
            result.errors += 1
            logger.warning("record confirmation failed: %s", type(exc).__name__)
    return False


def drain_record_confirmation(
    db: Session,
    *,
    now: datetime | None = None,
    limit: int | None = None,
    fetch: Callable | None = None,
    extract: Callable | None = None,
    sleep: Callable[[float], None] | None = None,
    index: Callable | None = None,
    extract_pages: Callable | None = None,
) -> DrainResult:
    """One pass: look at up to `limit` due `listed` records (default `CONFIRM_BATCH`), oldest first. The seams default
    to the real fetch, extraction, pacing and indexing."""
    now = now or datetime.now(timezone.utc)
    limit = settings.confirm_batch if limit is None else limit
    fetch = fetch if fetch is not None else fetch_url
    extract = extract if extract is not None else extract_requirements_from_page  # a set of one page
    extract_pages = extract_pages if extract_pages is not None else extract_requirements_from_pages
    sleep = sleep if sleep is not None else _sleep
    index = index if index is not None else ingest_html_page

    ids = record_confirmation_repo.list_due(db, now, limit)
    db.commit()  # end the read transaction before any network or provider call
    result = DrainResult(considered=len(ids))
    if not ids:
        return result
    groups = _group_by_source(db, ids)
    db.commit()
    result.considered = sum(len(records) for _, records in groups)
    with llm_priority(Priority.BACKFILL):
        for source, records in groups:
            if _process_source(db, source, records, fetch, sleep, extract, extract_pages, index, now, result):
                break
    return result


# -- read-only views for the operator ---------------------------------------------------------------------------------------


def dry_run(db: Session, *, limit: int | None = None, fetch: Callable | None = None) -> list[SourceReport]:
    """HTTP only: fetch each source's listing page once and report, per source, how many due records have a findable page
    and how many do not (by reason class). NO provider request and NO write: the transaction is rolled back at the end."""
    fetch = fetch if fetch is not None else fetch_url
    now = datetime.now(timezone.utc)
    reports: list[SourceReport] = []
    ids = record_confirmation_repo.list_due(db, now, _DRY_RUN_LIMIT if limit is None else limit)
    for source, records in _group_by_source(db, ids):
        if source is None:
            report = SourceReport("(no approved source)")
            report.counts["source_not_approved"] = len(records)
            reports.append(report)
            continue
        report = SourceReport(source.domain)
        listing_url = resolve_fetch_target(source).url
        listing = fetch(listing_url)
        if not listing.success or not listing.html:
            report.counts["listing_unreachable"] = len(records)
        else:
            for link in _find_links(db, source, listing_url, listing.html, records).values():
                report.counts["found" if link.found else link.reason] += 1
        reports.append(report)
    db.rollback()
    return reports


def sibling_preview(
    db: Session, *, limit: int | None = None, fetch: Callable | None = None, sleep: Callable[[float], None] | None = None
) -> list[str]:
    """006 SC-004: for each `listed` record whose own page did not qualify it, fetch that page ONLY and say which sibling
    pages a run would read and which missing fact they might supply. NO provider request and NO write. The lines name a
    record by its id and pages by their role: no name, URL or page text."""
    fetch = fetch if fetch is not None else fetch_url
    sleep = sleep if sleep is not None else _sleep
    lines: list[str] = []
    for row in record_confirmation_repo.list_not_qualified_with_page(db, _DRY_RUN_LIMIT if limit is None else limit):
        source = _approved_source(db, row.scholarship_id)
        if source is None:
            continue
        if _delay(source) > 0:
            sleep(_delay(source))
        page = fetch(row.official_page_url)
        if not page.success or not page.html:
            lines.append(f"record {row.scholarship_id}: page_unreachable")
            continue
        found = _find_siblings(source, row.official_page_url, page.html, resolve_fetch_target(source).url)
        roles = [role for _, role in found.pages]
        missing = (("eligibility", "eligibility", row.eligibility_grounded_count == 0), ("deadline", "apply", row.deadline_kind is None))
        could = [fact for fact, role, is_missing in missing if is_missing and role in roles]
        lines.append(
            f"record {row.scholarship_id}: siblings={','.join(roles) or 'none'} could_supply={','.join(could) or 'none'}"
        )
    db.rollback()
    return lines


def status_report(db: Session) -> dict:
    listed = db.execute(
        select(func.count()).select_from(Scholarship).where(Scholarship.verification_status == VerificationStatus.LISTED)
    ).scalar_one()
    reasons = record_confirmation_repo.count_by_reason(db)
    return {
        "listed": listed,
        "states": record_confirmation_repo.count_by_state(db),
        "reasons": reasons,
        # plan P-19: how often the deadline scan resolved a difference itself, and how often a human would be needed
        "sibling_deadline_old_cycle_ignored": scholarship_repo.count_old_cycle_deadlines_ignored(db),
        "sibling_deadline_conflict": reasons.get("sibling_deadline_conflict", 0),
    }


# -- operator CLI ----------------------------------------------------------------------------------------------------------


def _install_gate() -> None:
    from app.services.llm_budget import BudgetConfig, DbLlmGate
    from app.services.llm_usage import install_db_usage_recorder
    from app.core.llm_gate import install_gate

    install_gate(DbLlmGate(BudgetConfig.from_settings(settings)))
    install_db_usage_recorder()  # 006: the CLI measures its provider calls too


def _cmd_status(args: argparse.Namespace) -> int:
    from app.data.repositories.db import SessionLocal

    with SessionLocal() as session:
        report = status_report(session)
    print(f"listed records: {report['listed']}")
    for state in record_confirmation_repo.STATES:
        print(f"state {state}: {report['states'].get(state, 0)}")
    for reason, count in sorted(report["reasons"].items()):
        print(f"reason {reason}: {count}")
    for name in ("sibling_deadline_old_cycle_ignored", "sibling_deadline_conflict"):
        print(f"{name}: {report[name]}")
    return 0


def _cmd_dry_run(args: argparse.Namespace) -> int:
    from app.data.repositories.db import SessionLocal

    with SessionLocal() as session:
        reports = dry_run(session, limit=args.limit)
        preview = sibling_preview(session, limit=args.limit)
    print("dry run: HTTP only, no provider request, nothing written")
    for report in reports:
        counts = ", ".join(f"{name}={count}" for name, count in sorted(report.counts.items())) or "nothing due"
        print(f"source {report.domain}: {counts}")
    for line in preview:
        print(line)
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    from app.data.repositories.db import SessionLocal

    _install_gate()
    with SessionLocal() as session:
        result = drain_record_confirmation(session, limit=args.limit)
    print(f"run: {result.line()}")
    return 0


class _OneRequestGate:
    """The gate of the `probe` command: it admits exactly ONE generate request and refuses everything else. The budget
    gate keeps its count in the database, which the probe must not open."""

    def __init__(self) -> None:
        self._used = False

    def acquire(self, request_type: RequestType, priority: Priority) -> None:
        if self._used or request_type != RequestType.GENERATE:
            raise LlmBudgetDeferred(datetime.now(timezone.utc))
        self._used = True

    def report_provider_error(self, request_type: RequestType, error: LlmError) -> None:
        pass


def _install_probe_gate() -> None:
    from app.core.llm_gate import install_gate, install_usage_recorder

    install_gate(_OneRequestGate())
    install_usage_recorder(None)  # no database, so this one request is not measured


def _cmd_probe(args: argparse.Namespace) -> int:
    path = Path(args.html)
    if not path.is_file():
        print("probe: no such file")
        return 2
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")  # a console that cannot show a character shows its code
    page_text = _page_text(path.read_text(encoding="utf-8"), args.url)
    _install_probe_gate()
    try:
        with llm_priority(Priority.BACKFILL):
            raw = request_reply(build_page_prompt(page_text, source_url=args.url))  # the prompt of the step
        print("raw reply:")
        print(raw)
        extracted = parse_reply(raw)
    except LlmError as exc:
        print(f"probe failed: {type(exc).__name__}")
        return 1
    print("verdicts:")
    if not extracted.requirements:
        print("the reply has no requirement")
    for number, requirement in enumerate(extracted.requirements, start=1):
        print(f"requirement {number}: {json.dumps(explain_requirement(page_text, requirement), default=str)}")
    grounded = ground_facts(page_text, extracted)
    print(f"eligibility requirements grounded: {grounded.eligibility_grounded_count}")
    print(f"deadline: {grounded.deadline_kind or 'not grounded'} {grounded.deadline.isoformat() if grounded.deadline else ''}".rstrip())
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Official-page confirmation of listed scholarship records (004).")
    commands = parser.add_subparsers(dest="command", required=True)
    status_cmd = commands.add_parser("status", help="counts per state and reason class (read-only)")
    status_cmd.set_defaults(run=_cmd_status)
    dry_cmd = commands.add_parser("dry-run", help="HTTP only: how many due records have a findable page (no provider request)")
    dry_cmd.add_argument("--limit", type=int, help="look at no more than this many due records")
    dry_cmd.set_defaults(run=_cmd_dry_run)
    run_cmd = commands.add_parser("run", help="one pass, the same as the scheduler step, under the backfill class")
    run_cmd.add_argument("--limit", type=int, help="look at no more than this many due records (default CONFIRM_BATCH)")
    run_cmd.set_defaults(run=_cmd_run)
    probe_cmd = commands.add_parser("probe", help="ONE provider request on a saved page, with a verdict per fact; no database")
    probe_cmd.add_argument("--html", required=True, help="the saved page")
    probe_cmd.add_argument("--url", required=True, help="the URL the page was saved from")
    probe_cmd.set_defaults(run=_cmd_probe)
    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    raise SystemExit(main())
