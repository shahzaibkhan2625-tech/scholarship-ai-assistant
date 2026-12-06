"""004 T564 (FR-DATA-6, audit P4-LD-2, P4-LD-3): the listing diff reads ISO datetimes and grounds monitored changes.

An ISO datetime-shaped deadline counts by its date (its first 10 characters, nothing else). With the page text, a monitored field
change is reported (and so alerted) only when the new value is re-found in the page by a deterministic check; an ungrounded
one is ignored for events, logged, and never overwrites a stored value. `MONITORED_FIELDS` is unchanged."""

import logging
from datetime import date
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.models.scholarship import DegreeLevel, FundingStatus, Scholarship
from app.services.listing_diff import MONITORED_FIELDS, diff_listing_fields, extract_monitored_values, split_changes
from app.tools.web_fetch import FetchResult
from tests.alert_helpers import build_monitor_env, cand


def _stored(**overrides):
    base = dict(deadline=date(2027, 3, 1), funding_status=FundingStatus.FULLY_FUNDED, degree_level=DegreeLevel.PHD)
    return SimpleNamespace(**{**base, **overrides})


def test_the_monitored_fields_are_unchanged():
    assert MONITORED_FIELDS == ("deadline", "funding_status", "degree_level")


@pytest.mark.parametrize("stated", ["2027-04-01T00:00:00Z", "2027-04-01T23:59:00+05:00", "2027-04-01 10:00:00", "2027-04-01"])
def test_an_iso_datetime_deadline_is_read_as_its_date(stated):
    assert extract_monitored_values({"deadline": stated}) == {"deadline": date(2027, 4, 1)}
    assert diff_listing_fields(_stored(), {"deadline": stated}) == {"deadline": date(2027, 4, 1)}


@pytest.mark.parametrize("stated", ["2027-04-01Tjunk", "1 April 2027", "01/04/2027", "2027-13-01T00:00:00", "tomorrow", "2027-04"])
def test_nothing_else_is_read_as_a_date(stated):
    assert extract_monitored_values({"deadline": stated}) == {}


def test_a_datetime_equal_to_the_stored_date_is_not_a_change():
    assert diff_listing_fields(_stored(), {"deadline": "2027-03-01T00:00:00Z"}) == {}


# -- grounding against the page text ---------------------------------------------------------------------------------------


def test_a_deadline_the_page_states_is_reported():
    page = "Applications close on 1 April 2027 for all applicants."
    assert diff_listing_fields(_stored(), {"deadline": "2027-04-01"}, page_text=page) == {"deadline": date(2027, 4, 1)}
    iso_page = "Deadline: 2027-04-01"
    assert diff_listing_fields(_stored(), {"deadline": "2027-04-01"}, page_text=iso_page) == {"deadline": date(2027, 4, 1)}


def test_a_deadline_the_page_does_not_state_is_ignored_and_returned_as_ungrounded():
    changes, ungrounded = split_changes(_stored(), {"deadline": "2027-04-01"}, page_text="Applications close on 1 March 2027.")
    assert changes == {} and ungrounded == {"deadline": date(2027, 4, 1)}


def test_an_ambiguous_numeric_date_on_the_page_does_not_ground():
    assert diff_listing_fields(_stored(), {"deadline": "2027-04-01"}, page_text="closes 01/04/2027") == {}


@pytest.mark.parametrize(
    ("raw", "page", "expected"),
    [
        ({"funding_status": "tuition_only"}, "The award covers tuition only.", {"funding_status": FundingStatus.TUITION_ONLY}),
        ({"funding_status": "partially_funded"}, "This is a partially funded programme.", {"funding_status": FundingStatus.PARTIALLY_FUNDED}),
        ({"funding_status": "tuition_only"}, "A fully funded scholarship.", {}),
        ({"degree_level": "MS"}, "Open to Master students.", {"degree_level": DegreeLevel.MS}),
        ({"degree_level": "MS"}, "Open to doctoral candidates.", {}),
        ({"degree_level": "BS"}, "For undergraduate study.", {"degree_level": DegreeLevel.BS}),
        ({"degree_level": "other"}, "For other levels.", {}),  # no fixed phrase: never guessed
        ({"funding_status": "other_combination"}, "A combination of benefits.", {}),
    ],
)
def test_enum_changes_need_a_stating_phrase_on_the_page(raw, page, expected):
    assert diff_listing_fields(_stored(), raw, page_text=page) == expected


def test_without_page_text_nothing_is_checked():
    assert diff_listing_fields(_stored(), {"deadline": "2027-04-01"}) == {"deadline": date(2027, 4, 1)}


def test_protected_fields_are_never_changes_even_when_the_page_states_them():
    assert diff_listing_fields(_stored(), {"deadline": "2027-04-01"}, protected=frozenset({"deadline"}), page_text="2027-04-01") == {}


# -- the monitor ------------------------------------------------------------------------------------------------------------


def test_the_monitor_ignores_logs_and_keeps_the_stored_value_for_an_ungrounded_change(db_session_factory, monkeypatch, caplog):
    env = build_monitor_env(db_session_factory, monkeypatch)
    try:
        source = env.make_source()
        name = env.name("Grounded")
        env.listing.by_host[source.domain] = [cand(name, deadline="2027-03-01")]
        env.run()
        counter = {"n": 0}

        def stale_page_fetcher(listing):
            def fetch(url):
                counter["n"] += 1
                return FetchResult(url=url, success=True, status_code=200, html=f"<html><body>{name} closes on 1 March 2027 ({counter['n']})</body></html>")

            return fetch

        monkeypatch.setattr("tests.alert_helpers._fetcher_for", stale_page_fetcher)
        env.listing.by_host[source.domain] = [cand(name, deadline="2027-09-09")]  # the model says 9 September; the page does not
        with caplog.at_level(logging.INFO):
            run = env.run()
        record = env.session.execute(select(Scholarship).where(Scholarship.name == name)).scalar_one()
        assert record.deadline == date(2027, 3, 1)  # never overwritten
        assert run.changes_detected == 0  # no event
        assert any("not found in the page" in r.getMessage() and "deadline" in r.getMessage() for r in caplog.records)
    finally:
        env.session.close()


def test_the_monitor_applies_a_grounded_change_and_an_iso_datetime(db_session_factory, monkeypatch):
    env = build_monitor_env(db_session_factory, monkeypatch)
    try:
        source = env.make_source()
        name = env.name("Datetime")
        env.listing.by_host[source.domain] = [cand(name, deadline="2027-03-01")]
        env.run()
        env.listing.by_host[source.domain] = [cand(name, deadline="2027-09-09T00:00:00Z")]  # the page below states 2027-09-09T...
        run = env.run()
        record = env.session.execute(select(Scholarship).where(Scholarship.name == name)).scalar_one()
        assert record.deadline == date(2027, 9, 9) and run.changes_detected == 1
    finally:
        env.session.close()
