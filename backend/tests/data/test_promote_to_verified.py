"""004 T527 (FR-VERIFY-1, FR-VERIFY-2, FR-VERIFY-7, SC-002, SC-003; ADR-0013 decision 1, ADR-0017 decision 5):
`promote_to_verified`, the ONE writer of `verified`.

It re-checks ADR-0013 decision 1 from STORED data inside the function, and refuses (changing nothing) unless: the page
was fetched from a registry-approved source; the deadline is a known date or a grounded non-date state; at least one
grounded eligibility requirement is stored; the page was not truncated; and the record is not `conflicting`. On
success it sets `verified`, replaces `official_scholarship_url` with the found page, sets `last_verified_at` and moves
lifecycle `unverified` / `newly_discovered` to `verified`, leaving `updated` as it is (ADR-0009 decision 4).
Real (rolled-back) DB with the Batch 2 revision applied."""

import uuid
from datetime import date, datetime, timezone

import pytest

from app.data.repositories import record_confirmation_repo as confirmation
from app.data.repositories import scholarship_repo, source_repo
from app.models.requirement import Requirement, RequirementCategory
from app.models.scholarship import LifecycleStatus, Scholarship, ScholarshipField, VerificationStatus
from app.models.source import ScholarshipSource, SourceStatus
from app.schemas.source import SourceRegistryCreate

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
DEADLINE = date(2027, 1, 15)


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()


class Case:
    """One record that qualifies for `verified`; each test breaks exactly one condition."""

    def __init__(self, session, **overrides):
        self.session = session
        self.host = f"promo-{uuid.uuid4().hex[:10]}.example.org"
        self.page = f"https://www.{self.host}/p/alpha"
        self.source = source_repo.upsert_source_by_domain(
            session,
            SourceRegistryCreate(
                name="Promotion source", source_type="gov", official_status="official", domain=f"www.{self.host}",
                access_method="web", reliability_level="high", status=overrides.pop("source_status", "active"),
            ),
        )
        self.record = scholarship_repo.create(
            session,
            Scholarship(
                name=f"Promo {uuid.uuid4().hex[:8]}", official_scholarship_url=f"https://www.{self.host}",
                verification_status=overrides.pop("status", VerificationStatus.LISTED),
                lifecycle_status=overrides.pop("lifecycle", LifecycleStatus.UNVERIFIED),
                deadline=overrides.pop("deadline", DEADLINE),
            ),
        )
        link = overrides.pop("link", True)
        if link:
            session.add(ScholarshipSource(scholarship_id=self.record.id, source_id=self.source.id, url=f"https://www.{self.host}"))
        confirmation_kwargs = dict(
            state="extracted", official_page_url=overrides.pop("page", self.page), truncated=overrides.pop("truncated", False),
            deadline_kind=overrides.pop("deadline_kind", "date"), eligibility_grounded_count=1,
        )
        confirmation.record_outcome(session, self.record.id, now=NOW, **confirmation_kwargs)
        if overrides.pop("deadline_field", True):
            self.field("deadline", DEADLINE.isoformat(), "The application closes on 15 January 2027.")
        requirement = overrides.pop("requirement", dict(category=RequirementCategory.GPA, value_status="known", evidence_snippet="minimum GPA of 3.5"))
        if requirement is not None:
            session.add(Requirement(scholarship_id=self.record.id, key="min_gpa", value=3.5, mandatory=True, confidence="verified", **requirement))
        assert not overrides, overrides
        session.commit()

    def field(self, key, value, snippet):
        self.session.add(
            ScholarshipField(scholarship_id=self.record.id, key=key, value=value, value_status="known", confidence="verified", evidence_snippet=snippet)
        )

    def promote(self):
        result = scholarship_repo.promote_to_verified(self.session, self.record.id, now=NOW)
        self.session.expire_all()
        return result

    def snapshot(self):
        self.session.expire_all()
        r = self.session.get(Scholarship, self.record.id)
        c = confirmation.get(self.session, self.record.id)
        return (r.verification_status, r.lifecycle_status, r.official_scholarship_url, r.last_verified_at, r.deadline,
                c.state, c.confirmed_at, c.official_page_url)


def test_a_record_that_meets_every_condition_is_promoted(session):
    case = Case(session)
    result = case.promote()
    record = session.get(Scholarship, case.record.id)
    row = confirmation.get(session, case.record.id)
    assert result.promoted and result.reason is None
    assert record.verification_status == VerificationStatus.VERIFIED
    assert record.official_scholarship_url == case.page  # replaced only on promotion (OQ-2)
    assert record.last_verified_at == NOW
    assert record.lifecycle_status == LifecycleStatus.VERIFIED  # FR-VERIFY-7: lifecycle agrees with the status
    assert row.state == "promoted" and row.confirmed_at == NOW and row.next_attempt_at is None


@pytest.mark.parametrize(
    ("lifecycle", "expected"),
    [
        (LifecycleStatus.UNVERIFIED, LifecycleStatus.VERIFIED),
        (LifecycleStatus.NEWLY_DISCOVERED, LifecycleStatus.VERIFIED),
        (LifecycleStatus.UPDATED, LifecycleStatus.UPDATED),  # ADR-0009 decision 4: `updated` wins, it is left as it is
        (LifecycleStatus.STALE, LifecycleStatus.STALE),
        (LifecycleStatus.SOURCE_UNAVAILABLE, LifecycleStatus.SOURCE_UNAVAILABLE),
    ],
)
def test_lifecycle_moves_to_verified_only_from_unverified_or_newly_discovered(session, lifecycle, expected):
    case = Case(session, lifecycle=lifecycle)
    assert case.promote().promoted
    assert session.get(Scholarship, case.record.id).lifecycle_status == expected


def test_an_unverified_record_can_be_promoted_too(session):
    case = Case(session, status=VerificationStatus.UNVERIFIED)
    assert case.promote().promoted


# -- every condition on its own: refuse and change nothing ------------------------------------------------------------------

REFUSALS = [
    ("no_official_page", dict(page=None)),
    ("source_not_approved", dict(source_status="pending")),
    ("source_not_approved", dict(source_status="disabled")),
    ("source_not_approved", dict(link=False)),  # no registry source is linked to the record
    ("source_not_approved", dict(page="https://www.other-site.example.net/p/alpha")),  # not the source's own host
    ("no_deadline", dict(deadline_kind=None)),
    ("no_deadline", dict(deadline=None)),  # kind says date, no date stored
    ("no_deadline", dict(deadline_field=False)),  # a date without its grounded quote
    ("no_deadline", dict(deadline_kind="rolling")),  # a rolling state without its grounded sentence
    ("no_eligibility", dict(requirement=None)),
    ("no_eligibility", dict(requirement=dict(category=RequirementCategory.OTHER, value_status="known", evidence_snippet="a quote"))),
    ("no_eligibility", dict(requirement=dict(category=RequirementCategory.GPA, value_status="unknown", evidence_snippet="a quote"))),
    ("no_eligibility", dict(requirement=dict(category=RequirementCategory.GPA, value_status="known", evidence_snippet=None))),
    ("page_truncated", dict(truncated=True)),
    ("record_conflicting", dict(status=VerificationStatus.CONFLICTING)),
]


@pytest.mark.parametrize(("reason", "overrides"), REFUSALS, ids=[f"{r}-{list(o)[0]}" for r, o in REFUSALS])
def test_a_missing_condition_refuses_and_changes_nothing(session, reason, overrides):
    case = Case(session, **overrides)
    before = case.snapshot()
    result = case.promote()
    assert not result.promoted and result.reason == reason
    assert case.snapshot() == before  # not the record, not the lifecycle, not last_verified_at, not the confirmation row


def test_a_grounded_non_date_deadline_state_qualifies(session):
    case = Case(session, deadline=None, deadline_kind="rolling", deadline_field=False)
    case.field("deadline_state", "rolling", "Applications are accepted all year round.")
    session.commit()
    assert case.promote().promoted
    assert session.get(Scholarship, case.record.id).deadline is None


def test_not_applicable_with_its_sentence_qualifies_too(session):
    case = Case(session, deadline=None, deadline_kind="not_applicable", deadline_field=False)
    case.field("deadline_state", "not_applicable", "There is no application deadline.")
    session.commit()
    assert case.promote().promoted


def test_an_already_verified_record_is_left_alone(session):
    case = Case(session, status=VerificationStatus.VERIFIED, lifecycle=LifecycleStatus.VERIFIED)
    before = case.snapshot()
    result = case.promote()
    assert not result.promoted and result.reason == "already_verified"
    assert case.snapshot() == before


def test_the_stored_rows_decide_not_the_counter_on_the_confirmation_row(session):
    # the confirmation row says one grounded requirement exists, but none is stored: the function re-checks the rows
    case = Case(session, requirement=None)
    assert confirmation.get(session, case.record.id).eligibility_grounded_count == 1
    assert case.promote().reason == "no_eligibility"


def test_a_record_with_no_confirmation_row_is_refused(session):
    record = scholarship_repo.create(
        session, Scholarship(name="No row", official_scholarship_url="https://www.example.org", verification_status=VerificationStatus.LISTED)
    )
    result = scholarship_repo.promote_to_verified(session, record.id, now=NOW)
    assert not result.promoted and result.reason == "no_official_page"
    assert session.get(Scholarship, record.id).verification_status == VerificationStatus.LISTED


def test_an_unknown_record_is_refused(session):
    result = scholarship_repo.promote_to_verified(session, uuid.uuid4(), now=NOW)
    assert not result.promoted and result.reason == "no_official_page"
