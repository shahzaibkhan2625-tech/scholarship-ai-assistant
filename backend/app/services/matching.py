"""Thin orchestration for matching an already-stored scholarship against the
current profile (no fetch/extract — that's the url_match workflow's job).
Shared by POST /scholarships/{id}/match and the url_match workflow's own
matching step conceptually, though url_match inlines its own graph node for
LangGraph state-machine reasons; this module exists for the "match a
scholarship already in our DB" entrypoint (US2's second endpoint)."""

import hashlib
import json
import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.agents.matching.agent import build_verdict, produce_soft_preference_outcomes
from app.data.repositories import match_repo
from app.models.match import Match
from app.models.scholarship import Scholarship
from app.schemas.match import CriterionResult, MatchVerdict
from app.services.hard_constraints import evaluate_hard_constraints


def _plain(value):
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return getattr(value, "value", value)  # an enum member as its value


def profile_fingerprint(profile) -> str:
    """004 AL-06: a hash of everything in the profile the matching reads (identity, targets, education, tests, experience, the
    stated criteria, the missing-information list), never of timestamps. Two matches with the same fingerprint were made against
    the same profile, so a changed hard-constraint result between them is a change in the scholarship; a different fingerprint
    means the profile moved and the later match is a new baseline."""

    def rows(items, *names):
        return sorted(json.dumps([_plain(getattr(item, name, None)) for name in names], default=str) for item in items or [])

    payload = {
        "profile": [
            _plain(getattr(profile, name, None))
            for name in ("nationality", "country_of_residence", "current_degree", "target_degree_level")
        ],
        "targets": [sorted(getattr(profile, "target_fields", None) or []), sorted(getattr(profile, "target_countries", None) or [])],
        "education": rows(getattr(profile, "education_records", None), "degree", "field", "university", "gpa", "gpa_scale", "start", "end"),
        "tests": rows(getattr(profile, "test_scores", None), "test_type", "status", "score", "taken_at"),
        "experience": rows(getattr(profile, "experience", None), "kind", "title", "org", "detail", "start", "end"),
        "criteria": rows(getattr(profile, "criteria", None), "dimension", "operator", "value", "kind", "weight"),
        "missing": rows(getattr(profile, "missing_info", None), "dimension"),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def persist_match(db: Session, user_id: uuid.UUID, verdict: MatchVerdict, fingerprint: str | None) -> Match:
    return match_repo.create(
        db,
        Match(
            user_id=user_id,
            scholarship_id=verdict.scholarship_id,
            eligibility_verdict=verdict.eligibility_verdict.value,
            match_strength=verdict.match_strength.value,
            hard_constraints=[o.model_dump(mode="json") for o in verdict.hard_constraints],
            soft_preferences=[o.model_dump(mode="json") for o in verdict.soft_preferences],
            exclusions_triggered=verdict.exclusions_triggered,
            matched_criteria=verdict.matched_criteria,
            failed_criteria=verdict.failed_criteria,
            missing_information=verdict.missing_information,
            unverified_criteria=verdict.unverified_criteria,
            required_documents=verdict.required_documents,
            remaining_actions=verdict.remaining_actions,
            evidence=verdict.evidence,
            profile_fingerprint=fingerprint,
        ),
    )


def match_scholarship(
    db: Session, user_id: uuid.UUID, profile, scholarship: Scholarship, *, persist: bool = True
) -> MatchVerdict:
    """The on-demand match (`persist=True`, the default) stores a `matches` row, as it always has. The alert path (004 AL-11) passes
    `persist=False`: it evaluates without writing a row (the caller writes one only when an alert or a new baseline follows) and
    asks for the soft preferences only when some hard result is favourable. With no hard PASS the eligibility verdict cannot depend
    on the soft outcomes (`build_verdict` derives it from the hard results alone in that case), so nothing the alert rule reads
    changes."""
    hard_outcomes = evaluate_hard_constraints(profile, scholarship)
    hard_criteria_names = {o.criterion for o in hard_outcomes}
    if persist or any(o.result == CriterionResult.PASS for o in hard_outcomes):
        soft_outcomes, exclusions = produce_soft_preference_outcomes(
            profile, scholarship, hard_outcome_criteria=hard_criteria_names
        )
    else:
        soft_outcomes, exclusions = [], []
    missing_information = [item.dimension for item in profile.missing_info]
    verdict = build_verdict(
        scholarship.id, hard_outcomes, soft_outcomes, exclusions, missing_information,
        record_status=scholarship.verification_status.value,
    )

    if persist:
        persist_match(db, user_id, verdict, profile_fingerprint(profile))
    return verdict
