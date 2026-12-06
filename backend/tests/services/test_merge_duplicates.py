"""004 T556 (FR-DATA-4, FR-PROC-1, research R-08): the `merge_duplicates` operator command.

Production has no duplicate groups today, so these tests build fixtures with EVERY dependent table: sources, matches, alerts,
applications, requirements, fields, funding, the classify queue and the confirmation state. Started at
`merge_duplicates.main([...])`. DRY-RUN IS THE DEFAULT and changes nothing; `--apply` merges. Only Qdrant is fake (a client
that records `set_payload` calls). The command prints counts only: no names."""

import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from app.models.alert import Alert
from app.models.application import Application
from app.models.classify_pending import ClassifyPending
from app.models.funding import FundingDetails
from app.models.match import EligibilityVerdict, Match, MatchStrength
from app.models.merges import ScholarshipMerge
from app.models.record_confirmation import RecordConfirmation
from app.models.requirement import Requirement, RequirementCategory
from app.models.scholarship import Scholarship, ScholarshipField
from app.models.source import ScholarshipSource
from app.services import merge_duplicates as md
from tests.alert_helpers import make_user

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)


class FakeQdrant:
    def __init__(self):
        self.calls = []
        self.fail = False

    def set_payload(self, *, collection_name, payload, points, **kw):
        if self.fail:
            raise RuntimeError("qdrant unreachable")
        self.calls.append((collection_name, payload, points.must[0].match.value))


@pytest.fixture
def session(db_session_factory, monkeypatch):
    import app.data.repositories.db as db_mod

    monkeypatch.setattr(db_mod, "SessionLocal", db_session_factory)
    s = db_session_factory()
    yield s
    s.close()


@pytest.fixture
def qdrant(monkeypatch):
    fake = FakeQdrant()
    monkeypatch.setattr(md, "_qdrant_client", lambda: fake)
    return fake


class Group:
    """Two records of one scholarship, `survivor` (older, more known values) and `loser`, with a dependent row everywhere."""

    def __init__(self, session, tag=None):
        self.session = session
        self.tag = tag or uuid.uuid4().hex[:8]
        self.user = make_user(session, f"merge-{self.tag}")
        self.survivor = self._record(f"Merge Fund {self.tag}", NOW - timedelta(days=30), known=True)
        self.loser = self._record(f"MERGE  fund {self.tag}!", NOW - timedelta(days=2), known=False)
        session.commit()
        self.survivor_id, self.loser_id = self.survivor.id, self.loser.id

    def _record(self, name, retrieved_at, *, known):
        s = self.session
        record = Scholarship(
            name=name, provider="Merge Org", official_scholarship_url=f"https://m.example.test/{uuid.uuid4().hex}", retrieved_at=retrieved_at,
            country="DE" if known else None, field="Physics" if known else None, deadline=date(2027, 2, 1) if known else None,
            application_method="web" if known else None, application_fee="none" if known else None, notes="n" if known else None,
            conditions="c" if known else None, opening_date=date(2026, 9, 1) if known else None,
        )
        s.add(record)
        s.flush()
        return record

    def attach_everything_to_the_loser(self):
        s, loser, survivor = self.session, self.loser, self.survivor
        from app.data.repositories import source_repo
        from app.schemas.source import SourceRegistryCreate

        source = source_repo.upsert_source_by_domain(
            s,
            SourceRegistryCreate(
                name="Merge Src", source_type="gov", official_status="official", domain=f"merge-{self.tag}.example.com",
                access_method="web", reliability_level="high", status="active",
            ),
        )
        s.add(ScholarshipSource(scholarship_id=loser.id, source_id=source.id, url="https://merge.example.test/l"))
        s.add(ScholarshipSource(scholarship_id=survivor.id, source_id=source.id, url="https://merge.example.test/s"))
        uid = self.user.id
        s.add(Match(user_id=uid, scholarship_id=loser.id, eligibility_verdict=EligibilityVerdict.POSSIBLY, match_strength=MatchStrength.POSSIBLE))
        s.add(Alert(user_id=uid, scholarship_id=loser.id, change_summary={"kind": "new"}, channels_requested=["in_app"]))
        s.add(Application(user_id=uid, scholarship_id=loser.id))
        # requirements: shared key known on the survivor (loser's dropped); shared key unknown on the survivor
        # (loser's known value adopted); a key only the loser has (moved)
        s.add(Requirement(scholarship_id=survivor.id, category=RequirementCategory.GPA, key="min_gpa", value=3.5, mandatory=True, value_status="known", confidence="verified"))
        s.add(Requirement(scholarship_id=loser.id, category=RequirementCategory.GPA, key="min_gpa", value=2.0, mandatory=True, value_status="known", confidence="inferred"))
        s.add(Requirement(scholarship_id=survivor.id, category=RequirementCategory.LANGUAGE, key="ielts", value=None, mandatory=True, value_status="unknown", confidence="unknown"))
        s.add(Requirement(scholarship_id=loser.id, category=RequirementCategory.LANGUAGE, key="ielts", value=6.5, mandatory=True, value_status="known", confidence="inferred"))
        s.add(Requirement(scholarship_id=loser.id, category=RequirementCategory.OTHER, key="transcript", value=None, mandatory=True, value_status="known", confidence="inferred"))
        # fields: the same three cases
        s.add(ScholarshipField(scholarship_id=survivor.id, key="provider_type", value="gov", value_status="known", confidence="inferred"))
        s.add(ScholarshipField(scholarship_id=loser.id, key="provider_type", value="ngo", value_status="known", confidence="inferred"))
        s.add(ScholarshipField(scholarship_id=survivor.id, key="countries", value=None, value_status="unknown", confidence="unknown"))
        s.add(ScholarshipField(scholarship_id=loser.id, key="countries", value=["FR"], value_status="known", confidence="inferred"))
        s.add(ScholarshipField(scholarship_id=loser.id, key="country_raw", value="France", value_status="unknown", confidence="unknown"))
        # funding: survivor has none known, loser has a known one
        s.add(FundingDetails(scholarship_id=survivor.id, tuition_coverage=None, value_status="unknown", confidence="unknown"))
        s.add(FundingDetails(scholarship_id=loser.id, tuition_coverage="full", value_status="known", confidence="inferred"))
        s.add(ClassifyPending(scholarship_id=loser.id, last_reason="budget_deferred", attempts=0))
        s.add(RecordConfirmation(scholarship_id=loser.id, state="not_found"))
        s.commit()

    def counts(self):
        s = self.session
        s.expire_all()

        def n(model, column, record_id):
            return s.execute(select(func.count()).select_from(model).where(column == record_id)).scalar_one()

        return {
            "scholarships": s.execute(select(func.count()).select_from(Scholarship).where(Scholarship.id.in_([self.survivor_id, self.loser_id]))).scalar_one(),
            "sources_s": n(ScholarshipSource, ScholarshipSource.scholarship_id, self.survivor_id),
            "sources_l": n(ScholarshipSource, ScholarshipSource.scholarship_id, self.loser_id),
            "matches_s": n(Match, Match.scholarship_id, self.survivor_id), "matches_l": n(Match, Match.scholarship_id, self.loser_id),
            "alerts_s": n(Alert, Alert.scholarship_id, self.survivor_id), "alerts_l": n(Alert, Alert.scholarship_id, self.loser_id),
            "apps_s": n(Application, Application.scholarship_id, self.survivor_id), "apps_l": n(Application, Application.scholarship_id, self.loser_id),
            "reqs_s": n(Requirement, Requirement.scholarship_id, self.survivor_id), "reqs_l": n(Requirement, Requirement.scholarship_id, self.loser_id),
            "fields_s": n(ScholarshipField, ScholarshipField.scholarship_id, self.survivor_id), "fields_l": n(ScholarshipField, ScholarshipField.scholarship_id, self.loser_id),
            "pending_l": n(ClassifyPending, ClassifyPending.scholarship_id, self.loser_id),
            "confirm_l": n(RecordConfirmation, RecordConfirmation.scholarship_id, self.loser_id),
            "merges": s.execute(select(func.count()).select_from(ScholarshipMerge).where(ScholarshipMerge.loser_id == self.loser_id)).scalar_one(),
        }


def test_dry_run_is_the_default_and_changes_nothing(session, qdrant, capsys):
    g = Group(session)
    g.attach_everything_to_the_loser()
    before = g.counts()
    assert md.main([]) == 0  # no flag: dry-run
    out = capsys.readouterr().out
    assert "dry-run" in out and "nothing written" in out and "groups: 1" in out
    assert g.counts() == before
    assert qdrant.calls == []  # not even Qdrant is touched
    assert md.main(["--dry-run"]) == 0 and g.counts() == before  # the explicit flag is the same


def test_apply_merges_every_dependent_table_into_the_survivor(session, qdrant):
    g = Group(session)
    g.attach_everything_to_the_loser()
    loser_id, survivor_id = g.loser_id, g.survivor_id
    assert md.main(["--apply"]) == 0
    c = g.counts()
    assert c["scholarships"] == 1 and session.get(Scholarship, loser_id) is None and session.get(Scholarship, survivor_id) is not None
    assert (c["sources_s"], c["sources_l"]) == (2, 0)
    assert (c["matches_s"], c["matches_l"], c["alerts_s"], c["alerts_l"], c["apps_s"], c["apps_l"]) == (1, 0, 1, 0, 1, 0)
    assert (c["pending_l"], c["confirm_l"], c["reqs_l"], c["fields_l"]) == (0, 0, 0, 0)
    assert c["merges"] == 1
    merge = session.get(ScholarshipMerge, loser_id)
    assert merge.survivor_id == survivor_id


def test_the_survivor_is_the_record_with_the_most_known_values(session, qdrant):
    g = Group(session)  # the survivor candidate has the known country, field and deadline
    g.attach_everything_to_the_loser()
    md.main(["--apply"])
    session.expire_all()
    assert session.get(Scholarship, g.survivor_id) is not None and session.get(Scholarship, g.loser_id) is None


def test_ties_go_to_the_oldest_then_the_smallest_id(session, qdrant):
    tag = uuid.uuid4().hex[:8]
    older = Scholarship(name=f"Tie Fund {tag}", provider="Org", official_scholarship_url="https://t.example.test/a", retrieved_at=NOW - timedelta(days=5))
    newer = Scholarship(name=f"tie  fund {tag}", provider="Org", official_scholarship_url="https://t.example.test/b", retrieved_at=NOW - timedelta(days=1))
    session.add_all([newer, older])
    session.commit()
    older_id, newer_id = older.id, newer.id
    md.main(["--apply"])
    session.expire_all()
    assert session.get(Scholarship, older_id) is not None and session.get(Scholarship, newer_id) is None


def test_no_known_value_is_replaced_by_an_unknown_one_and_unknowns_adopt_known_values(session, qdrant):
    g = Group(session)
    g.attach_everything_to_the_loser()
    md.main(["--apply"])
    session.expire_all()
    survivor = session.get(Scholarship, g.survivor_id)
    assert (survivor.country, survivor.field, survivor.deadline) == ("DE", "Physics", date(2027, 2, 1))  # known values kept
    reqs = {r.key: r for r in session.execute(select(Requirement).where(Requirement.scholarship_id == survivor.id)).scalars()}
    assert reqs["min_gpa"].value == 3.5 and reqs["min_gpa"].confidence == "verified"  # the survivor's known value stands
    assert reqs["ielts"].value == 6.5 and reqs["ielts"].value_status == "known"  # an unknown one adopts the loser's known value
    assert "transcript" in reqs  # a key only the loser had moves
    fields = {f.key: f for f in session.execute(select(ScholarshipField).where(ScholarshipField.scholarship_id == survivor.id)).scalars()}
    assert fields["provider_type"].value == "gov"
    assert fields["countries"].value == ["FR"] and fields["countries"].value_status == "known"
    assert fields["country_raw"].value == "France"
    funding = session.execute(select(FundingDetails).where(FundingDetails.scholarship_id == survivor.id)).scalar_one()
    assert funding.tuition_coverage == "full" and funding.value_status == "known"  # one funding row per record; the known one wins


def test_qdrant_points_are_repointed_and_flagged(session, qdrant):
    g = Group(session)
    g.attach_everything_to_the_loser()
    loser_id, survivor_id = g.loser_id, g.survivor_id
    md.main(["--apply"])
    assert qdrant.calls == [("scholarship_chunks", {"scholarship_id": str(survivor_id)}, str(loser_id))]
    session.expire_all()
    assert session.get(ScholarshipMerge, loser_id).qdrant_repointed is True


def test_a_qdrant_failure_leaves_the_flag_false_and_the_next_run_repairs_it(session, qdrant, capsys):
    g = Group(session)
    g.attach_everything_to_the_loser()
    loser_id = g.loser_id
    qdrant.fail = True
    assert md.main(["--apply"]) == 0  # the merge itself is committed; a Qdrant outage is not a failure of the merge
    session.expire_all()
    assert session.get(ScholarshipMerge, loser_id).qdrant_repointed is False
    assert "qdrant pending: 1" in capsys.readouterr().out
    qdrant.fail = False
    assert md.main(["--apply"]) == 0
    session.expire_all()
    assert session.get(ScholarshipMerge, loser_id).qdrant_repointed is True
    assert len(qdrant.calls) == 1


def test_a_second_apply_changes_nothing(session, qdrant, capsys):
    g = Group(session)
    g.attach_everything_to_the_loser()
    md.main(["--apply"])
    after_first = g.counts()
    calls = list(qdrant.calls)
    capsys.readouterr()
    assert md.main(["--apply"]) == 0
    assert "groups: 0" in capsys.readouterr().out
    assert g.counts() == after_first and qdrant.calls == calls


def test_zero_groups_is_a_reported_no_op(session, qdrant, capsys):
    session.add(Scholarship(name=f"Lonely {uuid.uuid4().hex[:8]}", official_scholarship_url="https://l.example.test/x"))
    session.commit()
    assert md.main(["--apply"]) == 0
    out = capsys.readouterr().out
    assert "groups: 0" in out and "nothing to merge" in out
    assert qdrant.calls == []


def test_different_providers_are_not_a_group(session, qdrant, capsys):
    tag = uuid.uuid4().hex[:8]
    session.add_all([
        Scholarship(name=f"Same Name {tag}", provider="Org One", official_scholarship_url="https://p.example.test/1"),
        Scholarship(name=f"same name {tag}", provider="Org Two", official_scholarship_url="https://p.example.test/2"),
    ])
    session.commit()
    md.main(["--apply"])
    assert session.execute(select(func.count()).select_from(Scholarship).where(func.lower(Scholarship.name).like(f"same name {tag}"))).scalar_one() == 2


def test_the_output_is_counts_only_no_names(session, qdrant, capsys):
    g = Group(session)
    g.attach_everything_to_the_loser()
    md.main([])
    md.main(["--apply"])
    out = capsys.readouterr().out
    for token in (g.tag, "Merge Org", "Fund", "@", "http"):
        assert token not in out
