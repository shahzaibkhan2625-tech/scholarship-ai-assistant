"""`extract_requirements` tool — LLM-assisted extraction of a scholarship's
requirements/funding/deadline from a fetched official page. Every extracted
field carries an explicit value_status/confidence — the LLM is instructed to
say "unknown" rather than guess, per constitution Principle I. This tool only
extracts; it never decides eligibility (that stays in the deterministic
hard_constraints service, per Principle II)."""

from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel, Field, ValidationError

from app.core.config import settings

from app.core.llm_gate import LlmResponseUnparseable
from app.tools._json_utils import ExtractionParseError, extract_json_object

_SYSTEM_INSTRUCTION = """You extract structured scholarship data from official scholarship-page text.
Respond with ONLY a JSON object (no markdown, no commentary) matching exactly this shape:
{
  "name": string,
  "provider": string or null,
  "country": string or null,
  "field": string or null,
  "degree_level": one of "BS", "MS", "PhD", "other", or null,
  "funding_status": one of "fully_funded", "substantially_funded", "partially_funded",
                    "tuition_only", "stipend_only", "other_combination", "unknown",
  "official_application_url": string or null,
  "deadline": an ISO date string (YYYY-MM-DD) or null,
  "deadline_kind": "date" when the page states a date, "rolling" when it says applications are accepted
                   continuously or all year, "not_applicable" when it says there is no deadline, otherwise null,
  "deadline_evidence": the sentence of the page that states the deadline (or that applications are rolling or have
                       no deadline), copied word for word, or null,
  "closing_evidence": the sentence of the page that says applications are closed, copied word for word, or null,
  "requirements": [
    {
      "category": one of "eligibility", "academic", "gpa", "language", "test", "age",
                  "experience", "nationality", "research", "other",
      "key": string,
      "value": the requirement's value (string, number, or null),
      "mandatory": boolean,
      "evidence": the sentence or phrase of the page that states this requirement, copied word for word, or null,
      "value_status": one of "known", "unknown", "not_applicable", "conditional", "conflicting",
      "confidence": one of "verified", "inferred", "unknown"
    }
  ],
  "funding_details": {
    "tuition_coverage": string or null,
    "stipend": string or null,
    "accommodation": string or null,
    "travel_airfare": string or null,
    "health_insurance": string or null,
    "visa_support": string or null,
    "spouse_allowed": boolean or null,
    "evidence": the sentence of the page that states the funding, copied word for word, or null,
    "value_status": one of "known", "unknown", "not_applicable", "conditional", "conflicting",
    "confidence": one of "verified", "inferred", "unknown"
  }
}
"country" is the HOST (study) country: the country where the scholarship holder will study or where the programme is
held, as a country name, or several names separated by commas when the page names several host countries. It is NOT
the nationality of the applicants: never put eligible nationalities in "country"; put each eligible nationality (or
group of nationalities) in "requirements" with category "nationality". Use null when the page does not say where the
scholarship is held.
If the page text does not state a field, use null and value_status "unknown" — never invent a
value. "value_status" MUST be "known" only when the page text explicitly states that value.
Every "evidence" value MUST be a verbatim quote: characters copied exactly from the page text, never reworded,
shortened with your own words, translated or combined from different places. Use null when you cannot quote it."""


class ExtractedRequirement(BaseModel):
    category: str = "other"
    key: str
    value: object = None
    mandatory: bool = True
    value_status: str = "unknown"
    confidence: str = "unknown"
    # 004 FR-VERIFY-9: a verbatim quote the fact is grounded against (optional: an old-shaped reply has none).
    evidence: str | None = None


class ExtractedFundingDetails(BaseModel):
    tuition_coverage: str | None = None
    tuition_amount_or_pct: str | None = None
    stipend: str | None = None
    accommodation: str | None = None
    travel_airfare: str | None = None
    health_insurance: str | None = None
    visa_support: str | None = None
    family_dependent_benefits: str | None = None
    spouse_allowed: bool | None = None
    dependent_policy: str | None = None
    value_status: str = "unknown"
    confidence: str = "unknown"
    evidence: str | None = None


class ExtractedScholarshipData(BaseModel):
    name: str
    provider: str | None = None
    country: str | None = None
    field: str | None = None
    degree_level: str | None = None
    funding_status: str = "unknown"
    official_application_url: str | None = None
    deadline: str | None = None
    # 004 FR-VERIFY-1/9: all optional. `deadline_kind` date | rolling | not_applicable; the evidence fields are verbatim
    # quotes that `services/fact_grounding.py` re-finds in the page before anything becomes a known fact.
    deadline_kind: str | None = None
    deadline_evidence: str | None = None
    closing_evidence: str | None = None
    requirements: list[ExtractedRequirement] = Field(default_factory=list)
    funding_details: ExtractedFundingDetails | None = None


@dataclass(frozen=True)
class SetPage:
    """One fetched page of a record's page set, as text (006 FR-PAGES-6)."""

    url: str
    role: str
    text: str


def build_page_prompt(page_text: str, *, source_url: str) -> str:
    return f"Official scholarship page (source: {source_url}):\n\n{page_text[:20000]}"


def request_reply(prompt: str) -> str:
    """ONE generate request with the extraction instruction; the raw reply."""
    from app.core.llm import generate_text

    return generate_text(prompt, system_instruction=_SYSTEM_INSTRUCTION)


def parse_reply(raw: str) -> ExtractedScholarshipData:
    try:
        return ExtractedScholarshipData(**extract_json_object(raw))
    except (ExtractionParseError, ValidationError, TypeError):
        raise LlmResponseUnparseable() from None  # 003 FR-ERR-6: the route answers 503, never 500


def extract_requirements_from_page(page_text: str, *, source_url: str) -> ExtractedScholarshipData:
    return parse_reply(request_reply(build_page_prompt(page_text, source_url=source_url)))


def select_pages_for_prompt(pages: Sequence[SetPage]) -> tuple[list[SetPage], list[SetPage]]:
    """`(shown to the model, left out for size)`. Pages are taken in priority order until the next one would pass
    `CONFIRM_MODEL_INPUT_CHARS`; that one and all after it are left out whole, never cut. The first page is always taken
    (when it alone is too long it is cut in the prompt, and the grounding flags the set truncated)."""
    limit = settings.confirm_model_input_chars
    used = 0
    for index, page in enumerate(pages):
        if index and used + len(page.text) > limit:
            return list(pages[:index]), list(pages[index:])
        used += len(page.text)
    return list(pages), []


def extract_requirements_from_pages(pages: Sequence[SetPage], *, source_url: str) -> ExtractedScholarshipData:
    """ONE request over a record's page set, each page behind a fixed marker line (decision P-2)."""
    included, _ = select_pages_for_prompt(pages)
    limit = settings.confirm_model_input_chars
    blocks = [
        f"=== PAGE {number} ({page.role}) {page.url} ===\n{page.text[:limit]}"
        for number, page in enumerate(included, start=1)
    ]
    prompt = f"Official scholarship pages (source: {source_url}):\n\n" + "\n\n".join(blocks)
    return parse_reply(request_reply(prompt))
