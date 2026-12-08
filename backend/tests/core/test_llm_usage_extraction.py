"""006 T601 (FR-TOKEN-1, FR-TOKEN-2, SC-005, N-1): what the wrapper reads from a provider reply.

Generate replies carry `usage_metadata`; embed replies on the Developer API carry no token count at all (research
R-3), so an embed row has `input_chars` measured and tokens NULL. A missing number is NULL, never 0."""

from types import SimpleNamespace

import pytest

from app.core import llm, llm_gate
from app.core.llm_gate import Priority, RequestType, llm_priority


class Recorder:
    def __init__(self) -> None:
        self.records: list = []

    def record(self, record) -> None:
        self.records.append(record)


class Gate:
    def acquire(self, request_type, priority):
        return None

    def report_provider_error(self, request_type, error):
        return None


class Models:
    def __init__(self, generate_reply=None, embed_reply=None) -> None:
        self.generate_reply = generate_reply
        self.embed_reply = embed_reply

    def generate_content(self, **kwargs):
        return self.generate_reply

    def embed_content(self, **kwargs):
        return self.embed_reply


@pytest.fixture
def recorder():
    rec = Recorder()
    llm_gate.install_gate(Gate())
    llm_gate.install_usage_recorder(rec)
    yield rec
    llm_gate.install_gate(None)
    llm_gate.install_usage_recorder(None)


def _use(monkeypatch, models) -> None:
    monkeypatch.setattr(llm, "get_gemini_client", lambda: SimpleNamespace(models=models))


def _usage(**fields):
    return SimpleNamespace(**fields)


def test_a_full_generate_reply_is_measured(recorder, monkeypatch):
    reply = SimpleNamespace(
        text="ok",
        usage_metadata=_usage(prompt_token_count=120, candidates_token_count=40, thoughts_token_count=300, total_token_count=460),
    )
    _use(monkeypatch, Models(generate_reply=reply))
    with llm_priority(Priority.MONITORING):
        assert llm.generate_text("hello world") == "ok"
    [rec] = recorder.records
    assert rec.request_type is RequestType.GENERATE and rec.priority_class is Priority.MONITORING
    assert (rec.input_tokens, rec.output_tokens, rec.thinking_tokens, rec.total_tokens) == (120, 40, 300, 460)
    assert rec.measured is True and rec.outcome == "ok"
    assert rec.input_chars == len("hello world")
    assert rec.model == llm.settings.llm_generation_model


def test_a_reply_without_usage_metadata_is_unmeasured_and_never_zero(recorder, monkeypatch):
    _use(monkeypatch, Models(generate_reply=SimpleNamespace(text="ok")))
    with llm_priority(Priority.BACKFILL):
        llm.generate_text("x")
    [rec] = recorder.records
    assert rec.measured is False
    assert rec.input_tokens is None and rec.output_tokens is None
    assert rec.thinking_tokens is None and rec.total_tokens is None


def test_usage_metadata_object_with_none_fields_is_unmeasured(recorder, monkeypatch):
    reply = SimpleNamespace(text="ok", usage_metadata=_usage(prompt_token_count=None, candidates_token_count=None))
    _use(monkeypatch, Models(generate_reply=reply))
    with llm_priority(Priority.BACKFILL):
        llm.generate_text("x")
    [rec] = recorder.records
    assert rec.measured is False and rec.input_tokens is None and rec.output_tokens is None


def test_a_prompt_count_alone_is_not_enough_to_call_it_measured(recorder, monkeypatch):
    reply = SimpleNamespace(text="ok", usage_metadata=_usage(prompt_token_count=50))
    _use(monkeypatch, Models(generate_reply=reply))
    with llm_priority(Priority.BACKFILL):
        llm.generate_text("x")
    [rec] = recorder.records
    assert rec.measured is False
    assert rec.input_tokens == 50 and rec.output_tokens is None  # the number the provider gave is kept, the rest is NULL


def test_a_reply_with_no_thinking_has_null_thinking_tokens(recorder, monkeypatch):
    reply = SimpleNamespace(text="ok", usage_metadata=_usage(prompt_token_count=5, candidates_token_count=6, total_token_count=11))
    _use(monkeypatch, Models(generate_reply=reply))
    with llm_priority(Priority.USER_FACING):
        llm.generate_text("x")
    [rec] = recorder.records
    assert rec.measured is True and rec.thinking_tokens is None


def test_an_embed_reply_records_chars_and_no_tokens(recorder, monkeypatch):
    reply = SimpleNamespace(embeddings=[SimpleNamespace(values=[0.1, 0.2]), SimpleNamespace(values=[0.3, 0.4])])
    _use(monkeypatch, Models(embed_reply=reply))
    with llm_priority(Priority.BACKFILL):
        vectors = llm.embed_texts(["alpha", "beta gamma"])
    assert vectors == [[0.1, 0.2], [0.3, 0.4]]
    [rec] = recorder.records
    assert rec.request_type is RequestType.EMBED
    assert rec.input_chars == len("alpha") + len("beta gamma")
    assert rec.input_tokens is None and rec.output_tokens is None and rec.thinking_tokens is None
    assert rec.measured is False
    assert rec.model == llm.settings.llm_embedding_model


def test_an_empty_text_list_makes_no_call_and_no_row(recorder, monkeypatch):
    class NoCalls:
        def __getattr__(self, name):
            raise AssertionError("no provider call for an empty list")

    _use(monkeypatch, NoCalls())
    with llm_priority(Priority.BACKFILL):
        assert llm.embed_texts([]) == []
    assert recorder.records == []
