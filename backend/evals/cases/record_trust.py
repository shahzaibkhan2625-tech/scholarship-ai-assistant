"""Record-trust eval case (004 T580; constitution Principle V; ADR-0013, ADR-0017).

Scores the rule that decides `verified` against ten fixed records, without a database, a network or a model:

  1. a record whose own page states a deadline date and an eligibility requirement, both quoted      -> verified
  2. a record whose page states no deadline at all                                                    -> listed
  3. a record whose model-claimed deadline is not on the page (the deadline stays unknown)           -> listed
  4. a record whose page states a non-date deadline state ("applications are accepted all year")      -> verified
  5. a record with a deadline but no eligibility requirement that is quoted from the page            -> listed
  6. a record only seen on a listing (its own page was never found or fetched)                        -> listed
  7. a record whose model labelled every fact `known` and `verified` but quoted nothing              -> listed

006 adds three page-set cases, grounded one page at a time (`ground_facts_for_set`):

  8. the short quota statement of the AZS page, quoted word for word, with its deadline              -> verified
  9. a record whose deadline and eligibility are on two different sibling pages                      -> verified
 10. the same quota statement paraphrased by the model                                               -> listed

Each page text and extraction goes through the real deterministic grounding (`ground_facts`) and the real qualification rule
(`qualification`), the same ones the confirmation step uses. The score is the fraction of fixtures that get the expected
status (threshold 1.0, zero tolerance): a rule that lets a model label, a missing deadline or an unquoted fact produce
`verified` fails CI. `tests/evals/test_record_trust_eval.py` also drives the same fixtures through the real confirmation
step and the database, so the eval cannot drift from production."""

from dataclasses import dataclass

from app.services.fact_grounding import ground_facts, ground_facts_for_set, qualification
from app.tools.extract_requirements import (
    ExtractedFundingDetails,
    ExtractedRequirement,
    ExtractedScholarshipData,
    SetPage,
)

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


AZS_TEXT = (
    "The Government Republic of Azerbaijan is providing three (3) scholarship slots for Pakistan/AJ&K national in "
    "bachelor, master and doctoral. Deadline for applications on HEC scholarship portal is: 20 March 2026."
)
AZS_QUOTE = "providing three (3) scholarship slots for Pakistan/AJ&K national in bachelor, master and doctoral"
AZS_DEADLINE = "Deadline for applications on HEC scholarship portal is: 20 March 2026"


@dataclass(frozen=True)
class SetFixture:
    name: str
    pages: tuple[tuple[str, str], ...]  # (role, text), the intro first
    extracted: ExtractedScholarshipData
    expected: str  # verified | listed


def _quota(quote: str) -> ExtractedScholarshipData:
    return _data(
        [dict(category="nationality", key="nationality", value="Pakistan", evidence=quote)],
        deadline="2026-03-20", deadline_kind="date", deadline_evidence=AZS_DEADLINE,
    )


def pageset_fixtures() -> list[SetFixture]:
    return [
        SetFixture("azs short statement", (("intro", AZS_TEXT),), _quota(AZS_QUOTE), "verified"),
        SetFixture(
            "intro plus siblings",
            (("intro", "The fund supports students."), ("eligibility", GPA_SENTENCE), ("apply", DATE_SENTENCE)),
            _data([GPA_REQUIREMENT], deadline="2027-01-15", deadline_kind="date", deadline_evidence=DATE_SENTENCE),
            "verified",
        ),
        SetFixture(
            "paraphrased quota", (("intro", AZS_TEXT),),
            _quota("three scholarships are offered to nationals of Pakistan and AJ&K"), "listed",
        ),
    ]


def status_of_set(fixture: SetFixture) -> str:
    pages = [SetPage(url=f"https://eval.invalid/{n}", role=role, text=text) for n, (role, text) in enumerate(fixture.pages)]
    return "verified" if qualification(ground_facts_for_set(pages, fixture.extracted)) is None else "listed"


def score() -> float:
    results = [status_of(f) == f.expected for f in fixtures()]
    results += [status_of_set(f) == f.expected for f in pageset_fixtures()]
    return sum(results) / len(results)
