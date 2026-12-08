"""006 T609 (FR-TOKEN-4, FR-PROC-1, SC-006): `GET /monitoring/usage`, operator only; `GET /monitoring/budget` unchanged."""

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from app.core.config import settings
from app.data.repositories import llm_budget_repo, llm_usage_repo as repo

URL = "/monitoring/usage"
BUDGET_URL = "/monitoring/budget"


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()


@pytest.fixture
def operator(client, make_user):
    return {"client": client, "headers": make_user(is_operator=True)["headers"]}


def _today() -> date:
    return datetime.now(timezone.utc).astimezone(ZoneInfo(settings.llm_budget_timezone)).date()


def _seed(session):
    day = _today()
    repo.add(session, budget_day=day, request_type="generate", priority_class="monitoring", source_id=None, model="m",
             input_tokens=100, output_tokens=10, thinking_tokens=4, total_tokens=114, input_chars=300, measured=True, outcome="ok")
    repo.add(session, budget_day=day, request_type="embed", priority_class="backfill", source_id=None, model="m",
             input_tokens=None, output_tokens=None, thinking_tokens=None, total_tokens=None, input_chars=900, measured=False, outcome="ok")
    llm_budget_repo.increment(session, day, "generate", "monitoring", "deferred", by=2)
    session.commit()


def test_auth_levels(client, authed_user, operator):
    assert client.get(URL).status_code == 401
    assert client.get(URL, headers={"Authorization": "Bearer not-a-token"}).status_code == 401
    forbidden = client.get(URL, headers=authed_user["headers"])
    assert forbidden.status_code == 403 and forbidden.json() == {"detail": "Operator access required"}
    assert operator["client"].get(URL, headers=operator["headers"]).status_code == 200


def test_the_body_has_the_documented_shape(operator, session):
    _seed(session)
    body = operator["client"].get(URL, headers=operator["headers"]).json()
    assert {"from", "to", "days", "per_call", "deferrals", "prices", "cost", "cost_note", "paid_tier_input", "projection"} <= set(body)
    assert body["to"] == _today().isoformat()
    row = next(r for r in body["days"] if r["request_type"] == "generate")
    assert {"budget_day", "request_type", "priority_class", "calls", "measured_calls", "unmeasured_calls", "input_tokens",
            "output_tokens", "thinking_tokens", "input_chars"} <= set(row)
    assert row["measured_calls"] == 1 and row["input_tokens"] == 100
    embed = next(r for r in body["days"] if r["request_type"] == "embed")
    assert embed["unmeasured_calls"] == 1 and embed["input_chars"] == 900
    assert body["deferrals"][_today().isoformat()]["monitoring"] == 2


def test_the_window_defaults_to_the_last_seven_budget_days(operator):
    body = operator["client"].get(URL, headers=operator["headers"]).json()
    assert date.fromisoformat(body["to"]) - date.fromisoformat(body["from"]) == timedelta(days=6)


def test_query_parameters_are_validated(operator):
    client, headers = operator["client"], operator["headers"]
    assert client.get(URL, params={"from": "not-a-day"}, headers=headers).status_code == 422
    assert client.get(URL, params={"group_by": "nonsense"}, headers=headers).status_code == 422
    assert client.get(URL, params={"sources": 0}, headers=headers).status_code == 422
    assert client.get(URL, params={"from": "2030-01-10", "to": "2030-01-01"}, headers=headers).status_code == 422
    assert client.get(URL, params={"group_by": "day,source", "sources": 5}, headers=headers).status_code == 200


def test_no_write_method_exists(operator):
    for method in ("post", "put", "patch", "delete"):
        assert getattr(operator["client"], method)(URL, headers=operator["headers"]).status_code == 405


def test_the_usage_body_never_contains_page_or_prompt_text(operator, session):
    _seed(session)
    text = operator["client"].get(URL, headers=operator["headers"]).text
    assert "prompt" not in text.lower().replace("prompt_token", "") and "api_key" not in text.lower()


def test_the_budget_route_is_unchanged_by_the_usage_rows(operator, session):
    """The 003 contract: same keys, same numbers, whether or not usage rows exist."""
    before = operator["client"].get(BUDGET_URL, headers=operator["headers"]).json()
    _seed(session)
    after = operator["client"].get(BUDGET_URL, headers=operator["headers"]).json()
    assert set(before) == set(after) == {"budget_day", "reset_at", "classify_pending", "request_types", "sources"}
    for name in ("generate", "embed"):
        assert set(before["request_types"][name]) == set(after["request_types"][name])
    assert after["request_types"]["generate"]["deferred"] == before["request_types"]["generate"]["deferred"] + 2  # the ledger row only
