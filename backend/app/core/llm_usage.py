"""LLM usage measurement: the record, the `llm_source` scope and the reading of a provider reply (006, FR-TOKEN-1..3).

`core` defines only the types and the pure reading of a reply. The database-backed recorder lives in
`app.services.llm_usage` and is installed beside the budget gate (`install_usage_recorder` in `llm_gate`). This module
imports no database code, and nothing here can change an admission decision: measurement observes (FR-TOKEN-3).

A usage record holds numbers and names only: no prompt, no reply, no page text (FR-TOKEN-1). A number the provider did not
return is None, never 0 (FR-TOKEN-2). Embeds on the Gemini Developer API return no token count at all (research R-3,
deviation N-1), so an embed record carries `input_chars` and `measured = False`."""

import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any, Protocol

from app.core.llm_gate import Priority, RequestType

__all__ = [
    "UsageFields",
    "UsageRecord",
    "UsageRecorder",
    "current_source",
    "embed_usage",
    "generate_usage",
    "llm_source",
]

OUTCOME_OK = "ok"
OUTCOME_PROVIDER_ERROR = "provider_error"


@dataclass(frozen=True)
class UsageFields:
    """What was read from one provider reply (or None-filled when nothing was returned)."""

    input_tokens: int | None = None
    output_tokens: int | None = None
    thinking_tokens: int | None = None
    total_tokens: int | None = None
    input_chars: int | None = None
    measured: bool = False


@dataclass(frozen=True)
class UsageRecord:
    request_type: RequestType
    priority_class: Priority
    source_id: uuid.UUID | None
    model: str | None
    input_tokens: int | None = None
    output_tokens: int | None = None
    thinking_tokens: int | None = None
    total_tokens: int | None = None
    input_chars: int | None = None
    measured: bool = False
    outcome: str = OUTCOME_OK

    @classmethod
    def from_fields(
        cls,
        request_type: RequestType,
        priority_class: Priority,
        source_id: uuid.UUID | None,
        model: str | None,
        fields: UsageFields,
        outcome: str = OUTCOME_OK,
    ) -> "UsageRecord":
        return cls(
            request_type=request_type, priority_class=priority_class, source_id=source_id, model=model,
            input_tokens=fields.input_tokens, output_tokens=fields.output_tokens, thinking_tokens=fields.thinking_tokens,
            total_tokens=fields.total_tokens, input_chars=fields.input_chars, measured=fields.measured, outcome=outcome,
        )


class UsageRecorder(Protocol):
    def record(self, record: UsageRecord) -> None:
        """Store one usage record. May raise: the caller swallows it and logs the class only."""


_source: ContextVar[uuid.UUID | None] = ContextVar("llm_source", default=None)


def current_source() -> uuid.UUID | None:
    return _source.get()


@contextmanager
def llm_source(source_id: uuid.UUID | None) -> Iterator[None]:
    """Name the source every provider call made inside the block serves; scopes nest and restore (like `llm_priority`)."""
    token = _source.set(source_id)
    try:
        yield
    finally:
        _source.reset(token)


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def generate_usage(response: Any, prompt_chars: int | None) -> UsageFields:
    """Read `response.usage_metadata` (prompt, candidates, thoughts and total token counts). `measured` is true only when
    the provider returned both the input and the output counts; a missing number stays None."""
    usage = getattr(response, "usage_metadata", None)
    input_tokens = _as_int(getattr(usage, "prompt_token_count", None))
    output_tokens = _as_int(getattr(usage, "candidates_token_count", None))
    return UsageFields(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        thinking_tokens=_as_int(getattr(usage, "thoughts_token_count", None)),
        total_tokens=_as_int(getattr(usage, "total_token_count", None)),
        input_chars=prompt_chars,
        measured=input_tokens is not None and output_tokens is not None,
    )


def embed_usage(texts: Sequence[str]) -> UsageFields:
    """An embed reply carries no token count on the Developer API: the characters sent are measured locally, tokens stay
    None and `measured` is false (research R-3, N-1)."""
    return UsageFields(input_chars=sum(len(t) for t in texts), measured=False)
