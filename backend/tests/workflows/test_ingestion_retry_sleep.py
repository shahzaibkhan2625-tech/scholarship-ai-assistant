"""004 T561 (FR-DATA-5, audit W-07, W-11, B-19): `run_ingestion(retry_sleep=...)`.

The retryable stages of ingestion go through `run_with_retry` (3 tries; delays 2 s then 4 s, capped at 8 s). The default is
`None`: today's no-wait behaviour, the one the user-facing request thread needs. A scheduled caller passes a real sleep. The
sleep is injected, so nothing here waits."""

import time
import uuid

import pytest

from app.data.repositories import source_repo
from app.schemas.source import SourceRegistryCreate
from app.workflows.ingestion import graph as ingestion_graph
from app.workflows.ingestion.graph import run_ingestion


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()


@pytest.fixture
def source(session):
    row = source_repo.upsert_source_by_domain(
        session,
        SourceRegistryCreate(
            name="Retry Src", source_type="gov", official_status="official", domain=f"retry-{uuid.uuid4().hex[:8]}.example.com",
            access_method="web", reliability_level="high", status="active",
        ),
    )
    session.commit()
    return row


def _failing_classifier(monkeypatch):
    calls = {"n": 0}

    def boom(text):
        calls["n"] += 1
        raise RuntimeError("classification backend unavailable")

    monkeypatch.setattr("app.workflows.ingestion.graph.classify_service.classify_candidate", boom)
    return calls


def _run(session, source, **kw):
    return run_ingestion(session, source_id=source.id, source_url="https://example.test/retry", raw={"name": "Retry Case", "deadline": "2027-01-01"}, **kw)


def test_an_injected_sleep_gets_the_policy_delays(session, source, monkeypatch):
    calls = _failing_classifier(monkeypatch)
    slept = []
    result = _run(session, source, retry_sleep=slept.append)
    assert result["error_stage"] == "classify" and calls["n"] == 3  # three tries, then the failure is logged and flagged
    assert slept == [2.0, 4.0]  # base 2 s, doubled, never above the 8 s cap


def test_the_default_never_waits(session, source, monkeypatch):
    calls = _failing_classifier(monkeypatch)
    waits = []
    monkeypatch.setattr(time, "sleep", lambda seconds: waits.append(seconds))
    captured = {}
    real = ingestion_graph.run_with_retry

    def spy(fn, **kwargs):
        captured["sleep"] = kwargs["sleep"]
        return real(fn, **kwargs)

    monkeypatch.setattr(ingestion_graph, "run_with_retry", spy)
    result = _run(session, source)  # retry_sleep=None
    assert result["error_stage"] == "classify" and calls["n"] == 3
    assert captured["sleep"] is not time.sleep and waits == []  # the policy's sleep is replaced by a no-op


def test_a_success_never_sleeps(session, source, monkeypatch):
    from app.services.classify import ClassifiedScholarshipFields

    monkeypatch.setattr(
        "app.workflows.ingestion.graph.classify_service.classify_candidate",
        lambda text: ClassifiedScholarshipFields(
            degree_level=None, degree_level_confidence="unknown", funding_status=None, funding_status_confidence="unknown",
            provider_type=None, provider_type_confidence="unknown", country=None, country_confidence="unknown",
            field=None, field_confidence="unknown",
        ),
    )
    slept = []
    result = _run(session, source, retry_sleep=slept.append)
    assert result.get("error") is None and slept == []
