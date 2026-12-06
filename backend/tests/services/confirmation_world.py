"""Shared fakes for the official-page confirmation tests (004 T530-T532, T539): one registry source with a listing page, a
few `listed` records linked to it, their own pages, a fake provider client, a recording gate and a fake Qdrant.

Only the network (`fetch`), the LLM provider (`get_gemini_client`), the gate and Qdrant (`upsert_chunks`) are fake.
Everything else is the real code: the finder, the grounding, the repositories, the promotion, the real `generate_text`
and `embed_texts` (so a test sees the priority class the gate is really asked for)."""

import json
import uuid
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

from app.core import llm, llm_gate
from app.core.llm_gate import Priority, RequestType
from app.data.repositories import scholarship_repo, source_repo
from app.models.scholarship import LifecycleStatus, Scholarship, VerificationStatus
from app.models.source import ScholarshipSource
from app.schemas.source import SourceRegistryCreate
from app.tools.web_fetch import FetchResult

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
DEADLINE_SENTENCE = "The application closes on 15 January 2027."
GPA_QUOTE = "minimum GPA of 3.5"
ELIGIBILITY_SENTENCE = "Eligibility: applicants must hold a Bachelor degree with a minimum GPA of 3.5."


class RecordingGate:
    """Admits everything and records the (request type, priority class) of every request it is asked for."""

    def __init__(self) -> None:
        self.seen: list[tuple[RequestType, Priority]] = []
        self.raise_on: dict[RequestType, BaseException] = {}
        self.provider_errors: list[tuple[RequestType, BaseException]] = []

    def acquire(self, request_type, priority):
        self.seen.append((request_type, priority))
        error = self.raise_on.get(request_type)
        if error is not None:
            raise error

    def report_provider_error(self, request_type, error):
        self.provider_errors.append((request_type, error))

    def classes(self) -> set[tuple[str, str]]:
        return {(t.value, p.value) for t, p in self.seen}


class FakeGemini:
    """`client.models.generate_content` / `embed_content`, answering from the world."""

    def __init__(self, world: "World") -> None:
        self.world = world
        self.models = self
        self.generate_calls = 0
        self.embed_calls = 0

    def generate_content(self, *, model, contents, config=None):
        self.generate_calls += 1
        return SimpleNamespace(text=self.world.reply(contents))

    def embed_content(self, *, model, contents, config=None):
        self.embed_calls += 1
        return SimpleNamespace(embeddings=[SimpleNamespace(values=[0.1] * 768) for _ in contents])


class World:
    def __init__(self, session, monkeypatch, *, records=1, source_status="active", listing_extra="", page_extra=""):
        self.session = session
        self.tag = uuid.uuid4().hex[:8]
        self.host = f"confirm-{self.tag}.example.org"
        self.listing_url = f"https://www.{self.host}/scholarships"
        self.fetches: list[str] = []
        self.sleeps: list[float] = []
        self.upserts: list[tuple[list[dict], list]] = []
        self.pages: dict[str, str] = {}
        self.fetch_failures: set[str] = set()
        self.reply_overrides: dict[str, str | BaseException] = {}
        self.page_extra = page_extra

        self.source = source_repo.upsert_source_by_domain(
            session,
            SourceRegistryCreate(
                name=f"Confirm {self.tag}", organization="Org", source_type="gov", official_status="official",
                domain=f"www.{self.host}", access_method="web", discovery_role=True, reliability_level="high",
                status=source_status, update_frequency="weekly", listing_page_url=self.listing_url,
                extraction_rules={"allowed_path_prefixes": ["/p/"]}, constraints={"min_request_delay_seconds": 2},
            ),
        )
        self.records = []
        for n in range(records):
            self.records.append(self._record(f"Fund {chr(65 + n)}{n} {self.tag}", n))
        session.commit()
        self.listing_extra = listing_extra
        self.rebuild_pages()

        self.gate = RecordingGate()
        llm_gate.install_gate(self.gate)
        self.client = FakeGemini(self)
        monkeypatch.setattr(llm, "get_gemini_client", lambda: self.client)
        monkeypatch.setattr("app.rag.embed.upsert_chunks", self._upsert)
        monkeypatch.setattr("app.rag.embed.delete_other_generations", lambda *args, **kwargs: None)  # the fake store has no old chunks

    # -- data ------------------------------------------------------------------------------------------------------------

    def _record(self, name: str, n: int = 0):
        record = scholarship_repo.create(
            self.session,
            Scholarship(
                name=name, official_scholarship_url=f"https://www.{self.host}",
                retrieved_at=NOW - timedelta(hours=100 - n),  # distinct, so the oldest-first order is the creation order
                verification_status=VerificationStatus.LISTED, lifecycle_status=LifecycleStatus.UNVERIFIED,
            ),
        )
        self.session.add(ScholarshipSource(scholarship_id=record.id, source_id=self.source.id, url=f"https://www.{self.host}"))
        return record

    def slug(self, record) -> str:
        return record.name.split()[1].lower()

    def page_url(self, record) -> str:
        return f"https://www.{self.host}/p/{self.slug(record)}"

    def detail_html(self, record) -> str:
        return (
            f"<html><body><h1>{record.name}</h1><p>{ELIGIBILITY_SENTENCE}</p><p>{DEADLINE_SENTENCE}</p>"
            f"{self.page_extra}</body></html>"
        )

    def rebuild_pages(self) -> None:
        cards = "".join(
            f'<li class="card"><div class="desc">{r.name}</div><a href="/p/{self.slug(r)}"><i></i></a></li>' for r in self.records
        )
        self.pages[self.listing_url] = f'<html><body><ul class="cards">{cards}</ul>{self.listing_extra}</body></html>'
        for r in self.records:
            self.pages[self.page_url(r)] = self.detail_html(r)

    # -- the fakes -------------------------------------------------------------------------------------------------------

    def fetch(self, url, headers=None):
        self.fetches.append(url)
        if url in self.fetch_failures or url not in self.pages:
            return FetchResult(url=url, success=False, error="Could not reach URL: refused")
        return FetchResult(url=url, success=True, status_code=200, html=self.pages[url], final_url=url)

    def sleep(self, seconds):
        self.sleeps.append(seconds)

    def _upsert(self, payloads, vectors, *args, **kwargs):
        self.upserts.append((payloads, vectors))
        return [str(uuid.uuid4()) for _ in payloads]

    def standard_reply(self, record) -> dict:
        return {
            "name": record.name, "provider": None, "country": None, "field": None, "degree_level": None,
            "funding_status": "unknown", "official_application_url": None,
            "deadline": "2027-01-15", "deadline_kind": "date", "deadline_evidence": DEADLINE_SENTENCE,
            "requirements": [
                {"category": "gpa", "key": "min_gpa", "value": 3.5, "mandatory": True, "value_status": "known",
                 "confidence": "verified", "evidence": GPA_QUOTE}
            ],
        }

    def reply(self, prompt: str) -> str:
        for record in self.records:
            if record.name in prompt:
                override = self.reply_overrides.get(record.name)
                if isinstance(override, BaseException):
                    raise override
                if isinstance(override, str):
                    return override
                return json.dumps(self.standard_reply(record))
        return "{}"

    # -- helpers for the tests -------------------------------------------------------------------------------------------

    def refresh(self, record):
        self.session.expire_all()
        return self.session.get(Scholarship, record.id)

    def detail_fetches(self) -> list[str]:
        return [u for u in self.fetches if u != self.listing_url]

    def generate_count(self) -> int:
        return sum(1 for t, _ in self.gate.seen if t == RequestType.GENERATE)

    def later(self, **kw) -> datetime:
        return NOW + timedelta(**kw)


def close_world() -> None:
    llm_gate.install_gate(None)
