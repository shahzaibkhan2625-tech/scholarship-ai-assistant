"""006 T608 (FR-TOKEN-4, FR-TOKEN-5, SC-006, SC-007): the usage report that feeds the paid-tier decision (O-1).

Every number below is exact arithmetic on the fixture rows. Prices come from settings; with none set no cost is computed.
The report states measurements and never a recommendation."""

import json
import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.core.config import settings
from app.data.repositories import llm_budget_repo, llm_usage_repo as repo, source_repo
from app.schemas.source import SourceRegistryCreate
from app.services import llm_usage

D1 = date(2032, 2, 10)
D2 = D1 + timedelta(days=1)
D3 = D1 + timedelta(days=2)
M = 1_000_000


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()


@pytest.fixture
def prices(monkeypatch):
    monkeypatch.setattr(settings, "llm_price_input_per_mtok", Decimal("0.30"))
    monkeypatch.setattr(settings, "llm_price_output_per_mtok", Decimal("2.50"))
    monkeypatch.setattr(settings, "llm_price_currency", "USD")


@pytest.fixture
def no_prices(monkeypatch):
    monkeypatch.setattr(settings, "llm_price_input_per_mtok", None)
    monkeypatch.setattr(settings, "llm_price_output_per_mtok", None)


def _add(session, day, rt="generate", cls="monitoring", *, source=None, i=None, o=None, t=None, chars=None, outcome="ok"):
    repo.add(
        session, budget_day=day, request_type=rt, priority_class=cls, source_id=source, model="models/test",
        input_tokens=i, output_tokens=o, thinking_tokens=t, total_tokens=None, input_chars=chars,
        measured=(i is not None and o is not None), outcome=outcome,
    )


def _seed(session):
    _add(session, D1, i=M, o=M // 2, t=M // 2)            # measured: 1.00 Mtok in, 0.5 + 0.5 Mtok out
    _add(session, D1, "generate", "backfill")              # unmeasured
    _add(session, D1, "embed", "backfill", chars=4000)     # embed: chars only
    _add(session, D2, i=M // 2, o=M // 4, t=M // 4)       # measured
    llm_budget_repo.increment(session, D1, "generate", "monitoring", "deferred", by=4)
    llm_budget_repo.increment(session, D2, "generate", "backfill", "deferred", by=1)
    session.commit()


def _report(session, **kw):
    return llm_usage.build_report(session, from_=D1, to=D3, group_by=kw.pop("group_by", ["day", "request_type", "priority_class"]), **kw)


def test_the_days_rows_split_measured_from_unmeasured(session, no_prices):
    _seed(session)
    rows = {(r["budget_day"], r["request_type"], r["priority_class"]): r for r in _report(session)["days"]}
    m = rows[(D1.isoformat(), "generate", "monitoring")]
    assert (m["calls"], m["measured_calls"], m["unmeasured_calls"]) == (1, 1, 0)
    assert (m["input_tokens"], m["output_tokens"], m["thinking_tokens"]) == (M, M // 2, M // 2)
    b = rows[(D1.isoformat(), "generate", "backfill")]
    assert (b["calls"], b["measured_calls"], b["unmeasured_calls"]) == (1, 0, 1)
    e = rows[(D1.isoformat(), "embed", "backfill")]
    assert e["input_chars"] == 4000 and e["measured_calls"] == 0


def test_without_prices_the_cost_is_not_computed_and_says_so(session, no_prices):
    _seed(session)
    report = _report(session)
    assert report["prices"] == {"configured": False, "currency": "USD"}
    assert report["cost"] is None and report["cost_note"] == "prices not configured"
    assert report["paid_tier_input"]["monthly_cost_at_configured_prices"] is None


def test_with_prices_the_output_includes_thinking_tokens_and_the_cost_is_exact(session, prices):
    _seed(session)
    report = _report(session)
    cost = report["cost"]
    # D1: 1.0 x 0.30 + (0.5 + 0.5) x 2.50 = 2.80 ; D2: 0.5 x 0.30 + (0.25 + 0.25) x 2.50 = 1.40
    assert cost["per_day"] == {D1.isoformat(): pytest.approx(2.80), D2.isoformat(): pytest.approx(1.40)}
    assert cost["per_week"] == pytest.approx(2.10 * 7) and cost["per_month_projected"] == pytest.approx(2.10 * 30)
    assert cost["currency"] == "USD"
    note = report["cost_note"].lower()
    assert "thinking" in note and "unmeasured" in note and "embed" in note
    assert report["paid_tier_input"]["monthly_cost_at_configured_prices"] == pytest.approx(63.0)


def test_per_call_percentiles_come_from_measured_rows_only(session, no_prices):
    for value in (100, 200, 300):
        _add(session, D1, i=value, o=value // 10)
    _add(session, D1)  # unmeasured generate
    session.commit()
    per_call = _report(session)["per_call"]
    assert per_call["generate"]["p50_input"] == 200 and per_call["generate"]["p50_output"] == 20
    assert per_call["embed"]["p50_input"] is None


def test_deferrals_come_from_the_existing_ledger(session, no_prices):
    _seed(session)
    deferrals = _report(session)["deferrals"]
    assert deferrals[D1.isoformat()]["monitoring"] == 4 and deferrals[D2.isoformat()]["backfill"] == 1


def test_the_paid_tier_input_lists_measurements_only(session, prices):
    _seed(session)
    block = _report(session)["paid_tier_input"]
    assert block["measured_days"] == 2 and block["days_with_rows"] == 2
    need = block["need_by_class"]
    assert need["monitoring"] == {
        "calls_per_day": 1.0, "input_tokens_per_day": pytest.approx(750_000), "output_tokens_per_day": pytest.approx(375_000),
        "thinking_tokens_per_day": pytest.approx(375_000),
    }
    assert need["backfill"]["calls_per_day"] == 1.0  # one unmeasured generate and one embed, over two days
    assert block["deferral_backlog"] == 5


def test_the_report_makes_no_recommendation(session, prices):
    _seed(session)
    text = json.dumps(_report(session), default=str).lower()
    for word in ("recommend", "should", "advise", "suggest", "upgrade", "switch to", "you need", "worth"):
        assert word not in text, word


def test_the_sources_projection_is_labelled_arithmetic_on_the_measured_mean(session, no_prices):
    s = source_repo.upsert_source_by_domain(
        session,
        SourceRegistryCreate(
            name="Projection", source_type="gov", official_status="official", domain=f"proj-{uuid.uuid4().hex[:8]}.example.com",
            access_method="web", discovery_role=True, reliability_level="high", status="active", update_frequency="weekly",
        ),
    )
    for _ in range(2):
        _add(session, D1, source=s.id, i=1, o=1)
    for _ in range(4):
        _add(session, D2, source=s.id, i=1, o=1)
    session.commit()
    projection = _report(session, sources=10)["projection"]
    assert projection["sources"] == 10 and projection["label"] == "estimate"
    assert projection["calls_per_source_per_day"] == pytest.approx(3.0)
    assert projection["estimated_daily_calls"] == pytest.approx(30.0)
    assert _report(session)["projection"] is None


def test_an_empty_window_is_a_valid_report(session, no_prices):
    report = _report(session)
    assert report["days"] == [] and report["paid_tier_input"]["measured_days"] == 0
    assert report["cost"] is None
