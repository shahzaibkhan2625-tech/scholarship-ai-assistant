"""006 T611 (FR-TOKEN-4, FR-PROC-1): `python -m app.services.llm_usage_report`, read-only, text output.

Starts at `llm_usage_report.main([...])`. The numbers equal the route's for the same rows; it opens no write
transaction, installs no gate and makes no provider request."""

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from app.core.config import settings
from app.data.repositories import llm_usage_repo as repo
from app.models.llm_usage import LlmUsage
from app.services import llm_usage_report


@pytest.fixture
def shared_sessions(db_session_factory, monkeypatch):
    import app.data.repositories.db as db_mod

    monkeypatch.setattr(db_mod, "SessionLocal", db_session_factory)
    return db_session_factory


def _today() -> date:
    return datetime.now(timezone.utc).astimezone(ZoneInfo(settings.llm_budget_timezone)).date()


def _seed(factory):
    session = factory()
    repo.add(session, budget_day=_today(), request_type="generate", priority_class="monitoring", source_id=None, model="m",
             input_tokens=1000, output_tokens=100, thinking_tokens=0, total_tokens=1100, input_chars=400, measured=True, outcome="ok")
    repo.add(session, budget_day=_today(), request_type="embed", priority_class="backfill", source_id=None, model="m",
             input_tokens=None, output_tokens=None, thinking_tokens=None, total_tokens=None, input_chars=900, measured=False, outcome="ok")
    session.commit()
    session.close()


def test_the_report_prints_the_same_figures_as_the_route_in_text_form(shared_sessions, capsys):
    _seed(shared_sessions)
    assert llm_usage_report.main(["--days", "7"]) == 0
    out = capsys.readouterr().out
    assert "usage report" in out.lower()
    assert "generate" in out and "monitoring" in out and "input_tokens=1000" in out
    assert "unmeasured" in out and "paid-tier decision input" in out.lower()
    assert "recommend" not in out.lower()


def test_sources_prints_the_projection_line_labelled_as_an_estimate(shared_sessions, capsys):
    _seed(shared_sessions)
    assert llm_usage_report.main(["--days", "7", "--sources", "10"]) == 0
    assert "estimate" in capsys.readouterr().out.lower()


def test_it_exits_zero_with_no_rows(shared_sessions, capsys):
    assert llm_usage_report.main([]) == 0
    assert "no usage rows" in capsys.readouterr().out.lower()


def test_it_writes_nothing_and_installs_no_gate(shared_sessions, capsys):
    from app.core import llm_gate

    _seed(shared_sessions)
    session = shared_sessions()
    before = session.query(LlmUsage).count()
    session.close()
    llm_gate.install_gate(None)
    assert llm_usage_report.main(["--days", "3"]) == 0
    session = shared_sessions()
    assert session.query(LlmUsage).count() == before
    session.close()
    assert type(llm_gate.get_gate()).__name__ == "_ClosedGate"  # the CLI never installs a gate: it makes no provider call
    capsys.readouterr()


def test_a_bad_argument_is_refused():
    with pytest.raises(SystemExit):
        llm_usage_report.main(["--days", "0"])
    with pytest.raises(SystemExit):
        llm_usage_report.main(["--sources", "-3"])


def test_the_window_argument_bounds_the_rows(shared_sessions, capsys):
    session = shared_sessions()
    repo.add(session, budget_day=_today() - timedelta(days=40), request_type="generate", priority_class="monitoring",
             source_id=None, model="m", input_tokens=777, output_tokens=7, thinking_tokens=0, total_tokens=784, input_chars=1,
             measured=True, outcome="ok")
    session.commit()
    session.close()
    assert llm_usage_report.main(["--days", "7"]) == 0
    assert "777" not in capsys.readouterr().out
