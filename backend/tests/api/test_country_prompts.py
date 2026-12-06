"""004 T543 (R-4, FR-DATA-1): both extraction prompts define `country` as the host / study country and send eligible
nationalities to requirements with category `nationality`.

Started at the two routes that reach the extractors: `POST /scholarships/match-url` (requirements extraction) and
`POST /discovery` (listing extraction). Only the network and the provider are fake; the provider fake records the system
instruction it was given."""

import json
import uuid

import pytest

from app.agents.discovery.agent import QueryPlanStep
from app.core import llm_gate
from app.data.repositories import source_repo
from app.schemas.source import SourceRegistryCreate
from app.tools.web_fetch import FetchResult
from unittest.mock import patch


class AllowGate:
    def acquire(self, request_type, priority):
        return None

    def report_provider_error(self, request_type, error):
        return None


@pytest.fixture(autouse=True)
def _gate():
    llm_gate.install_gate(AllowGate())
    yield
    llm_gate.install_gate(None)


def _assert_defines_host_country(instruction: str) -> None:
    text = " ".join(instruction.lower().split())
    assert "host" in text and "study" in text and '"country"' in text  # defined, not just named
    assert "nationalit" in text and "requirements" in text and '"nationality"' in text
    # the prompt must say the nationality does NOT go in `country`
    assert "not" in text[text.index("nationalit") - 120 : text.index("nationalit") + 220] or "never" in text


def test_the_requirements_prompt_defines_country_as_the_host_country(authed_user):
    seen: list[str] = []

    def fake_generate(prompt, *, system_instruction=None, **kwargs):
        seen.append(system_instruction or "")
        return json.dumps({"name": "Prompt Probe Scholarship", "country": "Germany", "requirements": []})

    url = f"https://example.test/{uuid.uuid4().hex}"
    with (
        patch("app.workflows.url_match.graph.fetch_url", return_value=FetchResult(url=url, success=True, status_code=200, html="<html><body>Probe</body></html>")),
        patch("app.core.llm.generate_text", side_effect=fake_generate),
        patch("app.workflows.url_match.graph.ingest_html_page", return_value=0),
    ):
        response = authed_user["client"].post("/scholarships/match-url", headers=authed_user["headers"], json={"url": url})
    assert response.status_code == 200, response.text
    assert len(seen) == 1
    _assert_defines_host_country(seen[0])


def test_the_listing_prompt_defines_country_as_the_host_country(authed_user, db_session_factory, monkeypatch):
    seen: list[str] = []

    def fake_generate(prompt, *, system_instruction=None, **kwargs):
        seen.append(system_instruction or "")
        return json.dumps({"candidates": []})

    session = db_session_factory()
    domain = f"prompt-probe-{uuid.uuid4().hex[:10]}.example.com"
    source = source_repo.upsert_source_by_domain(
        session,
        SourceRegistryCreate(
            name="Prompt Probe", source_type="gov", official_status="official", domain=domain, access_method="web",
            discovery_role=True, reliability_level="high", status="active", update_frequency="weekly",
            listing_page_url=f"https://{domain}/scholarships",
        ),
    )
    session.commit()
    monkeypatch.setattr("app.api.discovery._has_discovery_criteria", lambda profile: True)
    step = QueryPlanStep("country", "X", source.id, "gov", "web")
    monkeypatch.setattr("app.agents.discovery.agent.build_query_plan", lambda db, profile: [step])
    page = "<html><body>" + "<p>This page lists scholarships for international students every year.</p>" * 6 + "</body></html>"

    def fake_fetch(url):
        return FetchResult(url=url, success=True, status_code=200, html=page, final_url=url)

    from app.sources.connectors import official_fetch

    real = official_fetch.fetch_and_extract_listing
    monkeypatch.setattr(
        "app.tools.listing_fetch.fetch_and_extract_listing",
        lambda db, source_id, url=None: real(db, source_id, url, fetch=fake_fetch),
    )
    with patch("app.core.llm.generate_text", side_effect=fake_generate):
        response = authed_user["client"].post("/discovery", headers=authed_user["headers"])
    session.close()
    assert response.status_code == 200, response.text
    assert len(seen) >= 1
    _assert_defines_host_country(seen[0])
