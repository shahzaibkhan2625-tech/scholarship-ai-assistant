"""006 T-prune (FR-TOKEN-6): `llm_usage` is pruned with the budget ledger, same window, counted first.

`prune_ledger` keeps returning the ledger's own row count (the 003 contract and its tests are unchanged); the usage rows
go in the same call, and a dry run deletes neither."""

from datetime import date, timedelta

import pytest

from app.data.repositories import llm_budget_repo, llm_usage_repo
from app.models.llm_usage import LlmUsage
from app.services import retention

TODAY = date(2033, 6, 30)


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()


def _usage(session, day):
    llm_usage_repo.add(
        session, budget_day=day, request_type="generate", priority_class="monitoring", source_id=None, model="m",
        input_tokens=1, output_tokens=1, thinking_tokens=None, total_tokens=2, input_chars=1, measured=True, outcome="ok",
    )


def _seed(session):
    old, edge, fresh = TODAY - timedelta(days=100), TODAY - timedelta(days=90), TODAY - timedelta(days=1)
    for day in (old, edge, fresh):
        llm_budget_repo.increment(session, day, "generate", "monitoring", "allowed")
        _usage(session, day)
    session.commit()
    return old, edge, fresh


def test_usage_rows_older_than_the_window_are_pruned_with_the_ledger(session):
    old, edge, fresh = _seed(session)
    deleted = retention.prune_ledger(session, retention_days=90, today=TODAY)
    assert deleted == 1  # the ledger's own count, as before
    days = {r.budget_day for r in session.query(LlmUsage).filter(LlmUsage.budget_day.in_((old, edge, fresh)))}
    assert days == {edge, fresh}  # the cutoff day itself is kept


def test_a_dry_run_deletes_nothing_and_counts_first(session):
    old, edge, fresh = _seed(session)
    assert retention.prune_ledger(session, retention_days=90, today=TODAY, dry_run=True) == 1
    assert session.query(LlmUsage).filter(LlmUsage.budget_day.in_((old, edge, fresh))).count() == 3


def test_the_default_window_is_the_ledger_window(session, monkeypatch):
    from app.core.config import settings

    old, edge, fresh = _seed(session)
    monkeypatch.setattr(settings, "llm_ledger_retention_days", 90)
    retention.prune_ledger(session, today=TODAY)
    assert session.query(LlmUsage).filter(LlmUsage.budget_day == old).count() == 0
