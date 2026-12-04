"""004 T521 (FR-VERIFY-9): `extract_requirements` accepts the new OPTIONAL evidence keys.

The extraction shape gains `deadline_kind`, `deadline_evidence`, `closing_evidence`, a per-requirement `evidence` and a
funding `evidence`. All are optional, so an old-shaped response (none of them) still parses, and the prompt asks for
verbatim quotes. The provider is faked."""

import json
from unittest.mock import patch

import pytest

from app.core.llm_gate import LlmResponseUnparseable
from app.tools.extract_requirements import extract_requirements_from_page

OLD_SHAPE = {
    "name": "Old Shape Scholarship",
    "provider": "Test University",
    "country": "Germany",
    "field": None,
    "degree_level": "MS",
    "funding_status": "fully_funded",
    "official_application_url": None,
    "deadline": "2027-01-15",
    "requirements": [
        {"category": "gpa", "key": "min_gpa", "value": 3.0, "mandatory": True, "value_status": "known", "confidence": "verified"}
    ],
    "funding_details": {"tuition_coverage": "full", "value_status": "known", "confidence": "verified"},
}

NEW_SHAPE = {
    **OLD_SHAPE,
    "deadline_kind": "date",
    "deadline_evidence": "The application closes on 15 January 2027.",
    "closing_evidence": "Applications are now closed.",
    "requirements": [{**OLD_SHAPE["requirements"][0], "evidence": "minimum GPA of 3.0"}],
    "funding_details": {**OLD_SHAPE["funding_details"], "evidence": "covers tuition in full"},
}


def _extract(payload):
    with patch("app.core.llm.generate_text", return_value=json.dumps(payload)) as generate:
        return extract_requirements_from_page("page text", source_url="https://example.test/p"), generate


def test_an_old_shaped_response_still_parses_and_the_new_fields_are_empty():
    data, _ = _extract(OLD_SHAPE)
    assert data.name == "Old Shape Scholarship" and data.deadline == "2027-01-15"
    assert data.deadline_kind is None and data.deadline_evidence is None and data.closing_evidence is None
    assert data.requirements[0].evidence is None
    assert data.funding_details is not None and data.funding_details.evidence is None


def test_the_new_optional_keys_are_parsed():
    data, _ = _extract(NEW_SHAPE)
    assert data.deadline_kind == "date"
    assert data.deadline_evidence == "The application closes on 15 January 2027."
    assert data.closing_evidence == "Applications are now closed."
    assert data.requirements[0].evidence == "minimum GPA of 3.0"
    assert data.funding_details.evidence == "covers tuition in full"


def test_a_response_with_null_evidence_keys_parses():
    payload = {**OLD_SHAPE, "deadline_kind": None, "deadline_evidence": None, "closing_evidence": None}
    data, _ = _extract(payload)
    assert data.deadline_kind is None


def test_the_prompt_asks_for_verbatim_quotes_for_every_fact():
    _, generate = _extract(NEW_SHAPE)
    instruction = generate.call_args.kwargs["system_instruction"]
    for fragment in ("evidence", "verbatim", "deadline_kind", "deadline_evidence", "closing_evidence", "rolling", "not_applicable"):
        assert fragment in instruction, fragment


def test_a_malformed_reply_is_still_an_unparseable_response():
    with patch("app.core.llm.generate_text", return_value="not json at all"):
        with pytest.raises(LlmResponseUnparseable):
            extract_requirements_from_page("page text", source_url="https://example.test/p")
