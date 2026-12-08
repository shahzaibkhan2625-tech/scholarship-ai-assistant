"""The LLM budget-gate interface (003, ADR-0014).

`core` defines only the interface: priority classes, request types, the context variable that
carries the current class, the refusal/failure exceptions, and the gate registry. The database-backed
gate lives in `app.services.llm_budget` and is installed at application start, in the scheduler
process and in CLI entry points. Nothing here imports database, model or service code, so the layering
stays acyclic. With no gate installed every call is refused (fail closed).

Exception text is a reason class only; provider payloads, page content and secrets never go into one
(FR-ERR-4).
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
from enum import StrEnum
from typing import Protocol, TypeVar


class Priority(StrEnum):
    USER_FACING = "user_facing"
    BACKFILL = "backfill"
    MONITORING = "monitoring"
    VALIDATION = "validation"


class RequestType(StrEnum):
    GENERATE = "generate"
    EMBED = "embed"


class LlmError(Exception):
    """Base of every LLM-side failure or refusal.

    Two class attributes say how the failure is reported, so no caller matches on exception text or
    chains `isinstance`: `reason` is the short non-secret word a student route puts in its 503 body
    (contracts/api-delta.md section 1) and `fetch_outcome` is the `source_fetch_log.outcome` a
    monitoring check records (research R-10)."""

    reason = "provider_unavailable"
    fetch_outcome = "provider_error"


class LlmPriorityMissing(LlmError):
    """A provider call was made outside any `llm_priority` scope (FR-BUDGET-3)."""

    def __init__(self) -> None:
        super().__init__("priority_missing")


class LlmGateNotInstalled(LlmError):
    """No gate is installed: the call is refused (fail closed)."""

    fetch_outcome = "deferred"

    def __init__(self) -> None:
        super().__init__("gate_not_installed")


class LlmBudgetDeferred(LlmError):
    """A background request was refused for now; the work is deferred, never failed."""

    fetch_outcome = "deferred"

    def __init__(self, retry_at: datetime) -> None:
        super().__init__("budget_deferred")
        self.retry_at = retry_at


TEMPORARILY_UNAVAILABLE_REASONS = (
    "daily_allowance_spent",
    "provider_quota",
    "provider_unavailable",
    "provider_response_invalid",
    "not_configured",
)


class LlmTemporarilyUnavailable(LlmError):
    """A user-facing request was refused; the route answers 503 with `Retry-After`."""

    fetch_outcome = "deferred"

    def __init__(self, retry_at: datetime, reason: str) -> None:
        if reason not in TEMPORARILY_UNAVAILABLE_REASONS:
            raise ValueError(f"unknown reason: {reason}")
        super().__init__(reason)
        self.retry_at = retry_at
        self.reason = reason


class LlmQuotaExhausted(LlmError):
    """The provider reported quota exhaustion (HTTP 429)."""

    reason = "provider_quota"
    fetch_outcome = "provider_quota"

    def __init__(
        self, retry_at: datetime | None = None, daily: bool = False, observed_limit: int | None = None
    ) -> None:
        super().__init__("provider_quota")
        self.retry_at = retry_at
        self.daily = daily
        self.observed_limit = observed_limit


class LlmProviderError(LlmError):
    """Outage, network failure or any other provider-side error."""

    reason = "provider_unavailable"
    fetch_outcome = "provider_error"

    def __init__(self) -> None:
        super().__init__("provider_error")


class LlmResponseUnparseable(LlmError):
    """The provider answered but the reply could not be used."""

    reason = "provider_response_invalid"
    fetch_outcome = "provider_parse"

    def __init__(self) -> None:
        super().__init__("provider_parse")


class LlmGate(Protocol):
    def acquire(self, request_type: RequestType, priority: Priority) -> None:
        """Reserve one request or raise `LlmBudgetDeferred` / `LlmTemporarilyUnavailable`."""

    def report_provider_error(self, request_type: RequestType, error: LlmError) -> None:
        """Record a provider-side failure (a 429 sets the pause)."""


_priority: ContextVar[Priority | None] = ContextVar("llm_priority", default=None)


def current_priority() -> Priority | None:
    return _priority.get()


def require_priority() -> Priority:
    priority = _priority.get()
    if priority is None:
        raise LlmPriorityMissing()
    return priority


@contextmanager
def llm_priority(priority: Priority) -> Iterator[None]:
    """Declare the class of every provider call made inside the block; scopes nest and restore."""
    token = _priority.set(priority)
    try:
        yield
    finally:
        _priority.reset(token)


_T = TypeVar("_T")


def run_as_backfill(func: Callable[..., _T], *args, **kwargs) -> _T:
    """Run a one-off job under the `backfill` class (for later features, e.g. 004 re-extraction)."""
    with llm_priority(Priority.BACKFILL):
        return func(*args, **kwargs)


class _ClosedGate:
    def acquire(self, request_type: RequestType, priority: Priority) -> None:
        raise LlmGateNotInstalled()

    def report_provider_error(self, request_type: RequestType, error: LlmError) -> None:
        return None


_CLOSED = _ClosedGate()
_installed: LlmGate | None = None


def install_gate(gate: LlmGate | None) -> None:
    global _installed
    _installed = gate


def get_gate() -> LlmGate:
    return _installed if _installed is not None else _CLOSED


# 006 (FR-TOKEN-1, FR-TOKEN-3): the usage recorder lives beside the gate. It is an observer: with none installed every
# call still works and nothing is recorded, and nothing it does can change an admission decision. The type is
# `app.core.llm_usage.UsageRecorder`; it is not imported here so the gate registry stays free of the usage module.
_usage_recorder = None


def install_usage_recorder(recorder) -> None:
    global _usage_recorder
    _usage_recorder = recorder


def get_usage_recorder():
    return _usage_recorder
