"""004 T544 (FR-DATA-1, R-4, SC-011): how a country value is stored, from every entry point.

`scholarships.country` is the host / study country. A new value is split on commas and mapped to ISO codes: the list is the
`countries` field (`inferred` from a listing, `known` once the confirmation step grounds it), the single column is set only
when exactly one code results, a group name stays raw and `conditional`, and no `country_raw` row is ever written outside the
migration. A pre-004 record keeps its `country` value and its `country_raw` row. Entry points: `POST /discovery`,
`POST /scholarships/match-url`, the monitoring run, the classify drain and the confirmation step. Only the network, the
provider, the gate and Qdrant are fake."""

import json
import uuid
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from sqlalchemy import select

from app.agents.discovery.agent import QueryPlanStep, run_discovery
from app.core import llm_gate
from app.data.repositories import source_repo
from app.models.classify_pending import ClassifyPending
from app.models.scholarship import Scholarship, ScholarshipField
from app.schemas.source import SourceRegistryCreate
from app.services import classify_backfill, record_confirmation as rc
from app.services.classify import ClassifiedScholarshipFields
from app.tools.api_connector import ApiConnectorOutput
from app.tools.extract_requirements import ExtractedScholarshipData
from app.tools.listing_fetch import ListingFetchOutput
from app.tools.web_fetch import FetchResult
from tests.alert_helpers import FUTURE, build_monitor_env, cand
from tests.services.confirmation_world import NOW, World, close_world

NO_COUNTRY = ClassifiedScholarshipFields(
    degree_level=None, degree_level_confidence="unknown", funding_status=None, funding_status_confidence="unknown",
    provider_type=None, provider_type_confidence="unknown", country=None, country_confidence="unknown",
    field=None, field_confidence="unknown",
)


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
    close_world()


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()


def _fields(session, name):
    session.expire_all()
    record = session.execute(select(Scholarship).where(Scholarship.name == name)).scalar_one()
    rows = {f.key: f for f in session.execute(select(ScholarshipField).where(ScholarshipField.scholarship_id == record.id)).scalars()}
    return record, rows


# -- POST /discovery -------------------------------------------------------------------------------------------------------


def test_discovery_stores_the_host_country_list_the_single_column_and_raw_groups(authed_user, session, monkeypatch):
    tag = uuid.uuid4().hex[:6]
    names = {k: f"{k} Fund {tag}" for k in ("multi", "single", "group", "usa", "odd")}
    countries = {"multi": "USA, Pakistan", "single": "France", "group": "Commonwealth countries", "usa": "usa", "odd": "Narnia"}
    monkeypatch.setattr("app.api.discovery._has_discovery_criteria", lambda profile: True)
    monkeypatch.setattr("app.workflows.ingestion.graph.classify_service.classify_candidate", lambda text: NO_COUNTRY)
    source = source_repo.upsert_source_by_domain(
        session,
        SourceRegistryCreate(
            name="Country Route", source_type="api", official_status="official", domain=f"country-{tag}.example.com",
            access_method="api", reliability_level="high", status="active", discovery_role=True, country="Germany",
        ),
    )
    session.commit()

    def with_fakes(db, profile, **kwargs):
        def fetch_api(db_arg, source_id, query):
            raw = [{"name": names[k], "country": countries[k], "deadline": FUTURE} for k in names] if query == "Germany" else []
            return ApiConnectorOutput(source_id=source_id, query=query, status="ok", records=raw)

        def listing(_db, source_id, _url):
            return ListingFetchOutput(source_id=source_id, status="ok", candidates=[])

        fake_profile = SimpleNamespace(target_countries=["Germany"], target_fields=[], target_degree_level=None, nationality=None)
        return run_discovery(db, fake_profile, fetch_api=fetch_api, listing_fetch=listing)

    monkeypatch.setattr("app.api.discovery.run_discovery", with_fakes)
    response = authed_user["client"].post("/discovery", headers=authed_user["headers"])
    assert response.status_code == 200, response.text

    record, rows = _fields(session, names["multi"])
    assert rows["countries"].value == ["US", "PK"] and rows["countries"].value_status == "inferred"
    assert record.country is None and "country_raw" not in rows  # two codes: no single column value

    record, rows = _fields(session, names["single"])
    assert rows["countries"].value == ["FR"] and record.country == "FR"
    assert "country_groups" not in rows and "country_raw" not in rows

    record, rows = _fields(session, names["usa"])
    assert rows["countries"].value == ["US"] and record.country == "US"

    record, rows = _fields(session, names["group"])
    assert "countries" not in rows and record.country is None
    assert rows["country_groups"].value == ["Commonwealth countries"] and rows["country_groups"].value_status == "conditional"

    record, rows = _fields(session, names["odd"])
    assert "countries" not in rows and record.country is None
    assert rows["country_groups"].value == ["Narnia"] and rows["country_groups"].value_status == "unknown"


# -- POST /scholarships/match-url ------------------------------------------------------------------------------------------


def _match_url(user, country):
    url = f"https://example.test/{uuid.uuid4().hex}"
    extracted = ExtractedScholarshipData(name=f"Url Country {uuid.uuid4().hex[:6]}", country=country)
    with (
        patch("app.workflows.url_match.graph.fetch_url", return_value=FetchResult(url=url, success=True, status_code=200, html="<html><body>page</body></html>")),
        patch("app.workflows.url_match.graph.extract_requirements_from_page", return_value=extracted),
        patch("app.workflows.url_match.graph.ingest_html_page", return_value=0),
    ):
        response = user["client"].post("/scholarships/match-url", headers=user["headers"], json={"url": url})
    assert response.status_code == 200, response.text
    return extracted.name


def test_match_url_stores_the_country_list_and_the_single_column(authed_user, session):
    name = _match_url(authed_user, "USA, Pakistan")
    record, rows = _fields(session, name)
    assert rows["countries"].value == ["US", "PK"] and rows["countries"].value_status == "inferred"
    assert record.country is None and "country_raw" not in rows

    name = _match_url(authed_user, "France")
    record, rows = _fields(session, name)
    assert rows["countries"].value == ["FR"] and record.country == "FR"


def test_match_url_keeps_a_group_name_raw_and_conditional(authed_user, session):
    name = _match_url(authed_user, "OIC Least Developed Countries")
    record, rows = _fields(session, name)
    assert record.country is None and "countries" not in rows
    assert rows["country_groups"].value == ["OIC Least Developed Countries"] and rows["country_groups"].value_status == "conditional"


# -- the monitoring run ----------------------------------------------------------------------------------------------------


def test_a_monitoring_run_stores_a_new_records_countries(db_session_factory, monkeypatch):
    env = build_monitor_env(db_session_factory, monkeypatch)
    monkeypatch.setattr("app.workflows.ingestion.graph.classify_service.classify_candidate", lambda text: NO_COUNTRY)
    try:
        source = env.make_source()
        two, one = env.name("Two"), env.name("One")
        env.listing.by_host[source.domain] = [cand(two, country="USA, Pakistan"), cand(one, country="France")]
        env.run()
        record, rows = _fields(env.session, two)
        assert rows["countries"].value == ["US", "PK"] and record.country is None and "country_raw" not in rows
        record, rows = _fields(env.session, one)
        assert rows["countries"].value == ["FR"] and record.country == "FR"
    finally:
        env.session.close()


# -- the classify drain ----------------------------------------------------------------------------------------------------


def _pending(session, *, country, with_raw):
    record = Scholarship(name=f"Backfill {uuid.uuid4().hex[:8]}", official_scholarship_url=f"https://b.example.test/{uuid.uuid4().hex}", country=country)
    if with_raw:
        record.fields.append(ScholarshipField(key="country_raw", value=country, value_status="unknown", confidence="unknown"))
    session.add(record)
    session.flush()
    session.add(ClassifyPending(scholarship_id=record.id, last_reason="budget_deferred", attempts=0))
    session.commit()
    return record


def _classified(country):
    from app.tools.classify import ClassificationField, ClassificationResult

    def field(value):
        return ClassificationField(value=value, confidence="inferred")

    return ClassificationResult(
        degree_level=field(None), funding_type=field(None), provider_type=field(None), country=field(country), field=field(None)
    )


def test_the_classify_drain_fills_an_unknown_country_and_never_overwrites_a_known_one(session):
    unknown = _pending(session, country=None, with_raw=False)
    legacy = _pending(session, country="Pakistan", with_raw=True)
    with patch.object(classify_backfill, "classify_tool", lambda text: _classified("France")):
        result = classify_backfill.drain_classify_pending(session)
    assert result.answered == 2
    session.expire_all()
    filled = session.get(Scholarship, unknown.id)
    assert filled.country == "FR"
    assert next(f for f in filled.fields if f.key == "countries").value == ["FR"]
    kept = session.get(Scholarship, legacy.id)
    assert kept.country == "Pakistan"  # a pre-004 value is never overwritten
    assert [f.key for f in kept.fields if f.key in {"countries", "country_groups"}] == []
    assert next(f for f in kept.fields if f.key == "country_raw").value == "Pakistan"


# -- the confirmation step -------------------------------------------------------------------------------------------------


def test_confirmation_grounds_the_countries_and_marks_them_known(session, monkeypatch):
    world = World(session, monkeypatch, page_extra="<p>The scholarship is held in Germany and France.</p>")
    world.rebuild_pages()
    [record] = world.records
    reply = world.standard_reply(record)
    reply["country"] = "Germany, France"
    world.reply_overrides[record.name] = json.dumps(reply)
    rc.drain_record_confirmation(session, now=NOW, fetch=world.fetch, sleep=world.sleep)
    refreshed, rows = _fields(session, record.name)
    assert rows["countries"].value == ["DE", "FR"] and rows["countries"].value_status == "known"
    assert refreshed.country is None  # two codes


def test_confirmation_replaces_a_legacy_column_value_only_when_the_page_grounds_one_country(session, monkeypatch):
    world = World(session, monkeypatch, page_extra="<p>The scholarship is held in Germany.</p>")
    world.rebuild_pages()
    [record] = world.records
    record.country = "Pakistan"  # a pre-004 value, meaning unknown
    session.add(ScholarshipField(scholarship_id=record.id, key="country_raw", value="Pakistan", value_status="unknown", confidence="unknown"))
    session.commit()
    reply = world.standard_reply(record)
    reply["country"] = "Germany"
    world.reply_overrides[record.name] = json.dumps(reply)
    rc.drain_record_confirmation(session, now=NOW, fetch=world.fetch, sleep=world.sleep)
    refreshed, rows = _fields(session, record.name)
    assert refreshed.country == "DE" and rows["countries"].value == ["DE"] and rows["countries"].value_status == "known"
    assert rows["country_raw"].value == "Pakistan"  # the legacy value is still on record


def test_confirmation_ignores_a_country_the_page_does_not_state(session, monkeypatch):
    world = World(session, monkeypatch)  # the page never names a country
    [record] = world.records
    record.country = "Pakistan"
    session.commit()
    reply = world.standard_reply(record)
    reply["country"] = "Germany"
    world.reply_overrides[record.name] = json.dumps(reply)
    rc.drain_record_confirmation(session, now=NOW, fetch=world.fetch, sleep=world.sleep)
    refreshed, rows = _fields(session, record.name)
    assert refreshed.country == "Pakistan" and "countries" not in rows


# -- the read route -----------------------------------------------------------------------------------------------------------


def test_the_scholarship_read_route_returns_the_country_fields(authed_user, session):
    name = _match_url(authed_user, "USA, Pakistan, Commonwealth countries")
    record, _ = _fields(session, name)
    body = authed_user["client"].get(f"/scholarships/{record.id}", headers=authed_user["headers"]).json()
    assert body["countries"] == ["US", "PK"] and body["country_groups"] == ["Commonwealth countries"] and body["country_raw"] is None

    legacy = Scholarship(name=f"Legacy {uuid.uuid4().hex[:6]}", official_scholarship_url="https://l.example.test/x", country="Pakistan")
    legacy.fields.append(ScholarshipField(key="country_raw", value="Pakistan", value_status="unknown", confidence="unknown"))
    session.add(legacy)
    session.commit()
    body = authed_user["client"].get(f"/scholarships/{legacy.id}", headers=authed_user["headers"]).json()
    assert body["country_raw"] == "Pakistan" and body["countries"] == [] and body["country_groups"] == []
