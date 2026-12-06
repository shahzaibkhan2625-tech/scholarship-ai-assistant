"""004 T555 (FR-DATA-4, audit S-04, OQ-7): one shared name key and a deterministic dedup key that can match listing records.

`core.names.name_key` (casefold, diacritics, punctuation, whitespace) is the single function behind `find_by_name`, the
monitor's `_normalized_name` and dedup. With `university` and `intake` present the key is (name, university, intake) as
before; with both absent it is (name, provider) when both records carry a provider, otherwise the name within the same
source. A different provider never matches. A vector near-duplicate stays `flag_for_review` (never a merge)."""

import uuid

import pytest

from app.core.names import name_key
from app.data.repositories import scholarship_repo
from app.models.scholarship import Scholarship
from app.services.dedup import DedupCandidate, DedupDecision, find_duplicate
from app.workflows.source_monitor import graph as monitor_graph


def _no_embed(text):
    raise AssertionError("a deterministic match must not reach the vector step")


# -- the shared key -------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("Chevening Scholarship", "  CHEVENING   scholarship "),
        ("Türkiye Bursları", "Turkiye Burslari"),
        ("Fulbright: Foreign Student Program", "Fulbright - Foreign Student Program!"),
        ("DAAD (Helmut-Schmidt) Programme", "daad helmut schmidt programme"),
        ("Ｅｒａｓｍｕｓ Mundus", "Erasmus Mundus"),  # full-width letters (NFKD)
    ],
)
def test_names_that_differ_only_in_case_diacritics_punctuation_or_spacing_share_a_key(a, b):
    assert name_key(a) == name_key(b) != ""


@pytest.mark.parametrize("a, b", [("Alpha Grant", "Alpha Grants"), ("Alpha Grant 2026", "Alpha Grant 2027"), ("Alpha", "Beta")])
def test_different_names_have_different_keys(a, b):
    assert name_key(a) != name_key(b)


@pytest.mark.parametrize("empty", ["", "   ", "!!!", None])
def test_a_name_with_no_letters_or_digits_has_an_empty_key(empty):
    assert name_key(empty) == ""


def test_the_monitor_uses_the_shared_key():
    for name in ("  Ünïcode—Name! ", "A  B", "x"):
        assert monitor_graph._normalized_name(name) == name_key(name)


@pytest.fixture
def session(db_session_factory):
    s = db_session_factory()
    yield s
    s.close()


def _store(session, name, provider=None):
    return scholarship_repo.create(
        session, Scholarship(name=name, provider=provider, official_scholarship_url=f"https://k.example.test/{uuid.uuid4().hex}")
    )


def test_find_by_name_uses_the_shared_key(session):
    tag = uuid.uuid4().hex[:6]
    row = _store(session, f"Türkiye Bursları {tag}")
    assert [r.id for r in scholarship_repo.find_by_name(session, f"  turkiye   BURSLARI {tag}!")] == [row.id]
    assert scholarship_repo.find_by_name(session, f"Turkiye Burslari {tag} Extra") == []
    assert scholarship_repo.find_by_name(session, "   ") == [] and scholarship_repo.find_by_name(session, "!!!") == []


# -- the dedup key --------------------------------------------------------------------------------------------------------


def _c(id, name, **kw):
    return DedupCandidate(id=id, name=name, **kw)


def test_name_university_and_intake_still_match_exactly_after_the_shared_normalisation():
    existing = [_c("1", "Alpha Grant", university="TU Berlin", intake="2027")]
    result = find_duplicate(_c("new", "ALPHA  grant!", university="tu berlin", intake="2027"), existing, embed=_no_embed)
    assert result.decision == DedupDecision.MERGE_WITH_EXISTING and result.matched_id == "1"


def test_without_university_and_intake_the_name_and_provider_match():
    existing = [_c("1", "Alpha Grant", provider="DAAD", source_ids=frozenset({"s1"}))]
    result = find_duplicate(_c("new", "alpha grant", provider=" daad ", source_ids=frozenset({"s2"})), existing, embed=_no_embed)
    assert result.decision == DedupDecision.MERGE_WITH_EXISTING and result.matched_id == "1"  # another source: the provider decides


def test_a_different_provider_never_matches_even_in_the_same_source():
    existing = [_c("1", "Alpha Grant", provider="DAAD", source_ids=frozenset({"s1"}))]
    result = find_duplicate(_c("new", "Alpha Grant", provider="HEC", source_ids=frozenset({"s1"})), existing, embed=lambda t: [1.0, 0.0])
    assert result.decision != DedupDecision.MERGE_WITH_EXISTING


def test_without_a_provider_on_both_sides_the_name_matches_only_within_the_same_source():
    existing = [_c("1", "Alpha Grant", source_ids=frozenset({"s1"})), _c("2", "Alpha Grant", provider="DAAD", source_ids=frozenset({"s2"}))]
    same = find_duplicate(_c("new", "Alpha Grant", source_ids=frozenset({"s1"})), existing, embed=_no_embed)
    assert same.decision == DedupDecision.MERGE_WITH_EXISTING and same.matched_id == "1"
    other = find_duplicate(_c("new", "Alpha Grant", source_ids=frozenset({"s3"})), existing, embed=lambda t: [1.0, 0.0])
    assert other.decision != DedupDecision.MERGE_WITH_EXISTING  # same name, other source, no provider to tell them apart


def test_a_provider_on_only_one_side_falls_back_to_the_name_within_the_source():
    existing = [_c("1", "Alpha Grant", provider="DAAD", source_ids=frozenset({"s1"}))]
    result = find_duplicate(_c("new", "Alpha Grant", source_ids=frozenset({"s1"})), existing, embed=_no_embed)
    assert result.decision == DedupDecision.MERGE_WITH_EXISTING and result.matched_id == "1"


def test_a_vector_near_duplicate_is_flagged_never_merged():
    existing = [_c("1", "Alpha Grant for Students", text="Alpha Grant for Students", source_ids=frozenset({"s1"}))]
    result = find_duplicate(
        _c("new", "Alpha Grant for Student", text="Alpha Grant for Student", source_ids=frozenset({"s1"})), existing, embed=lambda t: [1.0, 0.0]
    )
    assert result.decision == DedupDecision.FLAG_FOR_REVIEW and result.matched_id == "1"
