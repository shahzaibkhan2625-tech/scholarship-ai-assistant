"""006 T645 (FR-PAGES-6, FR-PROC-3, SC-001): the page-set prompt and its single request.

The provider client and the gate are fakes; `generate_text` is the real wrapper, so the test sees the priority class the
gate is really asked for."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core import llm, llm_gate
from app.core.config import settings
from app.core.llm_gate import LlmResponseUnparseable, Priority, llm_priority
from app.rag.loaders import load_html
from app.tools import extract_requirements as er
from app.tools.extract_requirements import SetPage, extract_requirements_from_pages, select_pages_for_prompt

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "hec"
SOURCE = "https://a.example.test/p/"


class Provider:
    def __init__(self, reply=None):
        self.models = self
        self.calls = []
        self.reply = reply or json.dumps({"name": "Fund"})

    def generate_content(self, *, model, contents, config=None):
        self.calls.append((contents, config))
        return SimpleNamespace(text=self.reply)


class Gate:
    def __init__(self):
        self.seen = []

    def acquire(self, request_type, priority):
        self.seen.append((request_type.value, priority.value))

    def report_provider_error(self, request_type, error):
        pass


@pytest.fixture
def fakes(monkeypatch):
    provider, gate = Provider(), Gate()
    monkeypatch.setattr(llm, "get_gemini_client", lambda: provider)
    llm_gate.install_gate(gate)
    yield provider, gate
    llm_gate.install_gate(None)


def _page(n, role, text):
    return SetPage(url=f"{SOURCE}{n}", role=role, text=text)


def _azs():
    names = [("intro", "azs_intro.html"), ("eligibility", "azs_eligibility.html"), ("apply", "azs_how_to_apply.html")]
    return [
        _page(n, role, load_html((FIXTURES / f).read_text(encoding="utf-8"), source_url="", scholarship_id="").text)
        for n, (role, f) in enumerate(names)
    ]


def test_four_pages_make_exactly_one_request_in_the_callers_class(fakes):
    provider, gate = fakes
    pages = _azs() + [_page(3, "funding", "The award covers tuition.")]
    with llm_priority(Priority.BACKFILL):
        extract_requirements_from_pages(pages, source_url=pages[0].url)
    assert len(provider.calls) == 1
    assert gate.seen == [("generate", "backfill")]


def test_the_pages_are_concatenated_in_position_order_each_behind_its_marker(fakes):
    provider, _ = fakes
    pages = _azs()
    with llm_priority(Priority.BACKFILL):
        extract_requirements_from_pages(pages, source_url=pages[0].url)
    [(prompt, config)] = provider.calls
    positions = []
    for n, page in enumerate(pages, start=1):
        marker = f"=== PAGE {n} ({page.role}) {page.url} ==="
        assert f"{marker}\n{page.text}" in prompt
        positions.append(prompt.index(marker))
    assert positions == sorted(positions)
    assert pages[0].url in prompt.split("===")[0]
    assert config.system_instruction == er._SYSTEM_INSTRUCTION  # unchanged


def test_pages_are_added_until_the_next_would_not_fit_and_the_rest_are_left_out(monkeypatch):
    monkeypatch.setattr(settings, "confirm_model_input_chars", 1000)
    pages = [_page(0, "intro", "a" * 400), _page(1, "eligibility", "b" * 400), _page(2, "apply", "c" * 400),
             _page(3, "funding", "d" * 10)]
    included, skipped = select_pages_for_prompt(pages)
    assert included == pages[:2]
    assert skipped == pages[2:]  # in priority order: a later, smaller page does not jump the queue


def test_a_page_left_out_is_not_shown_to_the_model_at_all(fakes, monkeypatch):
    provider, _ = fakes
    monkeypatch.setattr(settings, "confirm_model_input_chars", 1000)
    pages = [_page(0, "intro", "a" * 900), _page(1, "eligibility", "SECRETWORD " * 20)]
    with llm_priority(Priority.BACKFILL):
        extract_requirements_from_pages(pages, source_url=pages[0].url)
    [(prompt, _)] = provider.calls
    assert "SECRETWORD" not in prompt and "=== PAGE 2" not in prompt


def test_a_single_page_longer_than_the_limit_is_cut(fakes, monkeypatch):
    provider, _ = fakes
    monkeypatch.setattr(settings, "confirm_model_input_chars", 1000)
    pages = [_page(0, "intro", "a" * 1000 + "TAIL"), _page(1, "eligibility", "b")]
    included, skipped = select_pages_for_prompt(pages)
    assert included == pages[:1] and skipped == pages[1:]
    with llm_priority(Priority.BACKFILL):
        extract_requirements_from_pages(pages, source_url=pages[0].url)
    [(prompt, _)] = provider.calls
    assert "a" * 1000 in prompt and "TAIL" not in prompt


def test_an_unparseable_reply_is_the_same_error_as_for_one_page(fakes):
    provider, _ = fakes
    provider.reply = "not json"
    with llm_priority(Priority.BACKFILL), pytest.raises(LlmResponseUnparseable):
        extract_requirements_from_pages(_azs(), source_url=SOURCE)
