"""006 T602 (FR-TOKEN-1, FR-TOKEN-3, SC-005): the recorder hook in the single LLM choke point.

A row is reported after the reply, or after a provider error, and never for a call the gate refused. A recorder that
raises is swallowed: measurement observes, it never changes what the caller sees."""

import logging
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from google.genai import errors as genai_errors

from app.core import llm, llm_gate
from app.core.llm_gate import LlmBudgetDeferred, LlmProviderError, Priority, RequestType, llm_priority


class Recorder:
    def __init__(self, fail: bool = False) -> None:
        self.records: list = []
        self.fail = fail

    def record(self, record) -> None:
        if self.fail:
            raise RuntimeError("recorder is broken: secret-looking text must never reach a log")
        self.records.append(record)


class Gate:
    def __init__(self, refuse=None) -> None:
        self.refuse = refuse
        self.errors: list = []

    def acquire(self, request_type, priority):
        if self.refuse is not None:
            raise self.refuse

    def report_provider_error(self, request_type, error):
        self.errors.append(error)


class Models:
    def __init__(self, error=None) -> None:
        self.error = error
        self.calls = 0

    def generate_content(self, **kwargs):
        self.calls += 1
        if self.error:
            raise self.error
        return SimpleNamespace(text="ok", usage_metadata=SimpleNamespace(prompt_token_count=1, candidates_token_count=2))

    def embed_content(self, **kwargs):
        self.calls += 1
        if self.error:
            raise self.error
        return SimpleNamespace(embeddings=[SimpleNamespace(values=[0.5])])


@pytest.fixture(autouse=True)
def _reset():
    yield
    llm_gate.install_gate(None)
    llm_gate.install_usage_recorder(None)


def _wire(monkeypatch, gate, models, recorder):
    llm_gate.install_gate(gate)
    llm_gate.install_usage_recorder(recorder)
    monkeypatch.setattr(llm, "get_gemini_client", lambda: SimpleNamespace(models=models))


def _server_error():
    return genai_errors.ServerError(500, {"error": {"message": "boom", "status": "INTERNAL"}})


def test_one_successful_generate_and_one_embed_each_report_one_record(monkeypatch):
    rec = Recorder()
    _wire(monkeypatch, Gate(), Models(), rec)
    with llm_priority(Priority.BACKFILL):
        llm.generate_text("a")
        llm.embed_texts(["b"])
    assert [(r.request_type, r.priority_class, r.outcome) for r in rec.records] == [
        (RequestType.GENERATE, Priority.BACKFILL, "ok"),
        (RequestType.EMBED, Priority.BACKFILL, "ok"),
    ]


def test_a_provider_error_reports_one_record_with_null_tokens(monkeypatch):
    rec = Recorder()
    _wire(monkeypatch, Gate(), Models(error=_server_error()), rec)
    with llm_priority(Priority.MONITORING):
        with pytest.raises(LlmProviderError):
            llm.generate_text("a")
    [r] = rec.records
    assert r.outcome == "provider_error" and r.measured is False
    assert r.input_tokens is None and r.output_tokens is None and r.thinking_tokens is None and r.total_tokens is None


def test_a_call_refused_by_the_gate_reports_nothing_and_makes_no_call(monkeypatch):
    rec = Recorder()
    models = Models()
    refusal = LlmBudgetDeferred(datetime(2026, 1, 1, tzinfo=timezone.utc))
    _wire(monkeypatch, Gate(refuse=refusal), models, rec)
    with llm_priority(Priority.BACKFILL):
        with pytest.raises(LlmBudgetDeferred):
            llm.generate_text("a")
    assert rec.records == [] and models.calls == 0


def test_a_missing_priority_reports_nothing(monkeypatch):
    rec = Recorder()
    _wire(monkeypatch, Gate(), Models(), rec)
    with pytest.raises(llm_gate.LlmPriorityMissing):
        llm.generate_text("a")
    assert rec.records == []


def test_a_recorder_that_raises_is_swallowed_and_logged_by_class_only(monkeypatch, caplog):
    rec = Recorder(fail=True)
    _wire(monkeypatch, Gate(), Models(), rec)
    with caplog.at_level(logging.WARNING):
        with llm_priority(Priority.USER_FACING):
            assert llm.generate_text("a") == "ok"  # the caller still gets its result
    assert "RuntimeError" in caplog.text
    assert "secret-looking" not in caplog.text


def test_a_recorder_that_raises_does_not_change_a_provider_error(monkeypatch):
    rec = Recorder(fail=True)
    _wire(monkeypatch, Gate(), Models(error=_server_error()), rec)
    with llm_priority(Priority.USER_FACING):
        with pytest.raises(LlmProviderError):
            llm.generate_text("a")


def test_with_no_recorder_installed_the_call_works_unchanged(monkeypatch):
    llm_gate.install_gate(Gate())
    llm_gate.install_usage_recorder(None)
    monkeypatch.setattr(llm, "get_gemini_client", lambda: SimpleNamespace(models=Models()))
    with llm_priority(Priority.USER_FACING):
        assert llm.generate_text("a") == "ok"
    assert llm_gate.get_usage_recorder() is None


def test_the_record_carries_the_current_source_and_none_outside_a_scope(monkeypatch):
    from app.core.llm_usage import llm_source

    rec = Recorder()
    _wire(monkeypatch, Gate(), Models(), rec)
    source = uuid.uuid4()
    with llm_priority(Priority.MONITORING):
        llm.generate_text("outside")
        with llm_source(source):
            llm.generate_text("inside")
    assert [r.source_id for r in rec.records] == [None, source]
