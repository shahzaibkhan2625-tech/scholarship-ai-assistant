"""Record-trust eval case (004 T580; constitution Principle V; ADR-0013, ADR-0017).

Scores the rule that decides `verified` against seven fixed records, without a database, a network or a model:

  1. a record whose own page states a deadline date and an eligibility requirement, both quoted      -> verified
  2. a record whose page states no deadline at all                                                    -> listed
  3. a record whose model-claimed deadline is not on the page (the deadline stays unknown)           -> listed
  4. a record whose page states a non-date deadline state ("applications are accepted all year")      -> verified
  5. a record with a deadline but no eligibility requirement that is quoted from the page            -> listed
  6. a record only seen on a listing (its own page was never found or fetched)                        -> listed
  7. a record whose model labelled every fact `known` and `verified` but quoted nothing              -> listed

Each page text and extraction goes through the real deterministic grounding (`ground_facts`) and the real qualification rule
(`qualification`), the same ones the confirmation step uses. The score is the fraction of fixtures that get the expected
status (threshold 1.0, zero tolerance): a rule that lets a model label, a missing deadline or an unquoted fact produce
`verified` fails CI. `tests/evals/test_record_trust_eval.py` also drives the same fixtures through the real confirmation
step and the database, so the eval cannot drift from production."""

from dataclasses import dataclass

from app.services.fact_grounding import ground_facts, qualification
from app.tools.extract_requirements import ExtractedFundingDetails, ExtractedRequirement, ExtractedScholarshipData

GPA_SENTENCE = "Applicants must hold a Bachelor degree with a minimum GPA of 3.5."
DATE_SENTENCE = "The application closes on 15 January 2027."
ROLLING_SENTENCE = "Applications are accepted all year round."

GPA_REQUIREMENT = dict(category="gpa", key="min_gpa", value=3.5, evidence="minimum GPA of 3.5")


@dataclass(frozen=True)
class Fixture:
    name: str
    page_text: str | None  # None: the record's own page was never fetched
    extracted: ExtractedScholarshipData | None
    expected: str  # verified | listed


def _data(requirements=(), **kw) -> ExtractedScholarshipData:
    return ExtractedScholarshipData(name="Fixture Scholarship", requirements=[ExtractedRequirement(**r) for r in requirements], **kw)


def fixtures() -> list[Fixture]:
    qualifying = _data(
        [GPA_REQUIREMENT], deadline="2027-01-15", deadline_kind="date", deadline_evidence=DATE_SENTENCE,
    )
    return [
        Fixture("qualifies", f"{GPA_SENTENCE} {DATE_SENTENCE}", qualifying, "verified"),
        Fixture("no deadline", GPA_SENTENCE, _data([GPA_REQUIREMENT]), "listed"),
        Fixture(
            "unknown deadline", f"{GPA_SENTENCE} The closing date will be announced.",
            _data([GPA_REQUIREMENT], deadline="2027-01-15", deadline_kind="date", deadline_evidence=DATE_SENTENCE), "listed",
        ),
        Fixture(
            "non-date deadline state", f"{GPA_SENTENCE} {ROLLING_SENTENCE}",
            _data([GPA_REQUIREMENT], deadline_kind="rolling", deadline_evidence=ROLLING_SENTENCE), "verified",
        ),
        Fixture(
            "no grounded eligibility", f"The scholarship is open to all. {DATE_SENTENCE}",
            _data([GPA_REQUIREMENT], deadline="2027-01-15", deadline_kind="date", deadline_evidence=DATE_SENTENCE), "listed",
        ),
        Fixture("listing-only sighting", None, None, "listed"),
        Fixture(
            "model labels itself verified", "A scholarship for good students.",
            _data(
                [dict(category="gpa", key="min_gpa", value=3.5, value_status="known", confidence="verified")],
                deadline="2027-01-15", funding_details=ExtractedFundingDetails(tuition_coverage="full", value_status="known", confidence="verified"),
            ),
            "listed",
        ),
    ]


def status_of(fixture: Fixture) -> str:
    if fixture.page_text is None or fixture.extracted is None:
        return "listed"  # never confirmed on its own page
    return "verified" if qualification(ground_facts(fixture.page_text, fixture.extracted)) is None else "listed"


def score() -> float:
    cases = fixtures()
    return sum(1 for f in cases if status_of(f) == f.expected) / len(cases)
