"""006 T607 (FR-TOKEN-4, FR-TOKEN-6, SC-006): `llm_usage_repo`, SQL only, on the rolled-back test database."""

import uuid
from datetime import date, timedelta

import pytest

from app.data.repositories import llm_usage_repo as repo
from app.data.repositories import source_repo
from app.models.llm_usage import LlmUsage
from app.schemas.source import SourceRegistryCreate

D1 = date(2031, 1, 10)
D2 = D1 + timedelta(days=1)
D3 = D1 + timedelta(days=2)


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()


def _add(session, day, rt="generate", cls="monitoring", *, source=None, i=None, o=None, t=None, total=None, chars=None,
         measured=None, outcome="ok"):
    return repo.add(
        session, budget_day=day, request_type=rt, priority_class=cls, source_id=source, model="models/test",
        input_tokens=i, output_tokens=o, thinking_tokens=t, total_tokens=total, input_chars=chars,
        measured=(i is not None and o is not None) if measured is None else measured, outcome=outcome,
    )


def _source(session):
    return source_repo.upsert_source_by_domain(
        session,
        SourceRegistryCreate(
            name="Usage Repo Source", source_type="gov", official_status="official",
            domain=f"usage-{uuid.uuid4().hex[:8]}.example.com", access_method="web", discovery_role=True,
            reliability_level="high", status="active", update_frequency="weekly",
        ),
    )


def test_add_stores_a_measured_an_unmeasured_and_a_provider_error_row(session):
    a = _add(session, D1, i=100, o=20, t=5, total=125, chars=300)
    b = _add(session, D1, "embed", "backfill", chars=900, measured=False)
    c = _add(session, D1, outcome="provider_error", measured=False)
    session.commit()
    rows = {r.id: r for r in session.query(LlmUsage).filter(LlmUsage.budget_day == D1)}
    assert rows[a.id].measured is True and rows[a.id].thinking_tokens == 5
    assert rows[b.id].input_tokens is None and rows[b.id].output_tokens is None and rows[b.id].input_chars == 900  # NULL, never 0
    assert rows[c.id].outcome == "provider_error" and rows[c.id].input_tokens is None
    assert all(r.at is not None for r in rows.values())


def test_sums_group_by_day_type_class_and_count_measured_and_unmeasured(session):
    _add(session, D1, i=100, o=10)
    _add(session, D1, i=50, o=5, t=7)
    _add(session, D1, measured=False)  # unmeasured: counted, adds nothing to the token sums
    _add(session, D1, "embed", "backfill", chars=500, measured=False)
    _add(session, D2, i=10, o=1)
    session.commit()
    rows = repo.sums(session, D1, D3, ["day", "request_type", "priority_class"])
    by_key = {(r["budget_day"], r["request_type"], r["priority_class"]): r for r in rows}
    g = by_key[(D1, "generate", "monitoring")]
    assert (g["calls"], g["measured_calls"], g["unmeasured_calls"]) == (3, 2, 1)
    assert (g["input_tokens"], g["output_tokens"], g["thinking_tokens"]) == (150, 15, 7)
    e = by_key[(D1, "embed", "backfill")]
    assert (e["calls"], e["measured_calls"], e["unmeasured_calls"], e["input_chars"]) == (1, 0, 1, 500)
    assert e["input_tokens"] == 0 and e["output_tokens"] == 0  # sums over no values are shown as 0 in the SUM row only
    assert (by_key[(D2, "generate", "monitoring")]["calls"]) == 1
    assert [r["budget_day"] for r in rows] == sorted(r["budget_day"] for r in rows)  # deterministic order


def test_sums_can_group_by_source_and_respect_the_window(session):
    s1, s2 = _source(session), _source(session)
    _add(session, D1, source=s1.id, i=10, o=1)
    _add(session, D1, source=s1.id, i=20, o=2)
    _add(session, D1, source=s2.id, i=5, o=1)
    _add(session, D1, i=1, o=1)  # no source
    _add(session, D3 + timedelta(days=5), source=s1.id, i=999, o=9)  # outside the window
    session.commit()
    rows = repo.sums(session, D1, D3, ["source"])
    by_source = {r["source_id"]: r for r in rows}
    assert by_source[s1.id]["calls"] == 2 and by_source[s1.id]["input_tokens"] == 30
    assert by_source[s2.id]["calls"] == 1
    assert by_source[None]["calls"] == 1
    assert sum(r["calls"] for r in rows) == 4


def test_percentiles_use_measured_rows_only(session):
    for value in (10, 20, 30, 40, 100):
        _add(session, D1, i=value, o=value // 10)
    _add(session, D1, measured=False)  # no tokens: must not pull a percentile down to zero
    _add(session, D1, "embed", "backfill", chars=10, measured=False)
    session.commit()
    result = repo.percentiles(session, D1, D3)
    assert result["generate"]["p50_input"] == 30 and result["generate"]["p95_input"] == pytest.approx(88.0)
    assert result["generate"]["p50_output"] == 3
    assert result["embed"] == {"p50_input": None, "p95_input": None, "p50_output": None, "p95_output": None}


def test_measured_days_counts_distinct_days_with_a_measured_row(session):
    _add(session, D1, i=1, o=1)
    _add(session, D1, i=1, o=1)
    _add(session, D2, measured=False)
    _add(session, D3, i=1, o=1)
    session.commit()
    assert repo.measured_days(session, D1, D3) == 2


def test_retention_counts_first_then_prunes_old_days_only(session):
    for day in (D1, D2, D3):
        _add(session, day, i=1, o=1)
    session.commit()
    assert repo.count_older_than(session, D3) == 2  # D1 and D2; the cutoff day itself is kept
    assert repo.prune_older_than(session, D3) == 2
    session.commit()
    assert repo.count_older_than(session, D3 + timedelta(days=1)) == 1
    assert session.query(LlmUsage).filter(LlmUsage.budget_day == D3).count() == 1


def test_a_deleted_source_keeps_its_tokens_with_a_null_source(session):
    source = _source(session)
    row = _add(session, D1, source=source.id, i=11, o=2)
    session.commit()
    session.delete(source)
    session.commit()
    session.expire_all()
    kept = session.get(LlmUsage, row.id)
    assert kept is not None and kept.source_id is None and kept.input_tokens == 11
