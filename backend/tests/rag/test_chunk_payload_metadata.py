"""004 T569 (FR-INDEX-3, audit R-01, SC-008): the chunk payload carries `section_type`, `degree_level` and `country`.

`section_type` is a deterministic keyword table (research R-11): first match wins on the lower-cased chunk text, default `other`.
No model is involved. The payload keeps `scholarship_id`, `source_url`, `text` and `retrieved_at`."""

import pytest

from app.core import llm, llm_gate
from app.core.llm_gate import Priority, llm_priority
from app.data.vectors import qdrant_client
from app.rag.chunk import SECTION_TYPES, section_type
from app.rag.embed import ingest_html_page
from tests.qdrant_fake import FakeEmbedProvider, FakeQdrant


@pytest.mark.parametrize(
    ("chunk", "expected"),
    [
        ("Eligibility: applicants must hold a Bachelor degree.", "eligibility"),
        ("Who can apply? Students from developing countries.", "eligibility"),
        ("The selection criteria are listed below.", "eligibility"),
        ("The award covers tuition and a monthly stipend.", "funding"),
        ("A fully funded scholarship with an allowance.", "funding"),
        ("The deadline is 15 January 2027.", "dates"),
        ("Intake: September. Closing date to be announced.", "dates"),
        ("How to apply: complete the application form online.", "application"),
        ("Documents required include a transcript.", "application"),
        ("About the programme and its history.", "about"),
        ("Overview of the organisation.", "about"),
        ("Contact us by post.", "other"),
        ("", "other"),
    ],
)
def test_the_keyword_table_assigns_a_section_type(chunk, expected):
    assert section_type(chunk) == expected


def test_the_first_matching_entry_wins():
    # eligibility comes before funding and dates in the table, so a chunk with all three is `eligibility`
    assert section_type("Eligibility rules, tuition covered, deadline 1 March") == "eligibility"
    assert section_type("Tuition covered; the deadline is 1 March") == "funding"


def test_the_matching_is_case_insensitive_and_the_set_is_closed():
    assert section_type("ELIGIBILITY") == "eligibility"
    assert set(SECTION_TYPES) == {"eligibility", "funding", "dates", "application", "about", "other"}


def test_ingest_writes_the_metadata_beside_the_existing_fields(monkeypatch):
    qdrant, provider = FakeQdrant(), FakeEmbedProvider()
    monkeypatch.setattr(qdrant_client, "get_qdrant_client", lambda: qdrant)
    monkeypatch.setattr(llm, "get_gemini_client", lambda: provider)

    class Allow:
        def acquire(self, *a):
            return None

        def report_provider_error(self, *a):
            return None

    llm_gate.install_gate(Allow())
    try:
        with llm_priority(Priority.BACKFILL):
            ingest_html_page(
                "<html><body><p>Eligibility: a Bachelor degree is required.</p></body></html>",
                source_url="https://example.test/p", scholarship_id="sid-1", degree_level="MS", country="FR",
            )
            ingest_html_page("<html><body><p>Contact us.</p></body></html>", source_url="https://example.test/q", scholarship_id="sid-2")
    finally:
        llm_gate.install_gate(None)
    [with_meta] = qdrant.payloads(scholarship_id="sid-1")
    assert with_meta["section_type"] == "eligibility" and with_meta["degree_level"] == "MS" and with_meta["country"] == "FR"
    assert {"scholarship_id", "source_url", "text", "retrieved_at", "generation", "ingested_at"} <= set(with_meta)
    [bare] = qdrant.payloads(scholarship_id="sid-2")
    assert bare["section_type"] == "other" and bare.get("degree_level") is None and bare.get("country") is None  # absent: unknown
