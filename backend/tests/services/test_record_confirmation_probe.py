"""006 T658 (FR-FACT-1, FR-PROC-1, FR-PROC-3): `record_confirmation probe --html FILE --url URL`.

Starts at `record_confirmation.main`. One generate request on a saved page, the raw reply and a grounding verdict per
fact, and NO database: every session factory raises here. Only the provider client is fake."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core import llm, llm_gate
from app.rag.loaders import load_html
from app.services import record_confirmation as rc
from app.tools.extract_requirements import build_page_prompt

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "hec" / "azs_intro.html"
URL = "https://www.hec.gov.pk/english/scholarshipsgrants/lao/AZS/Pages/default.aspx"
QUOTA = "providing three (3) scholarship slots for Pakistan/AJ&K national in bachelor, master and doctoral"
UNQUOTED = "one bachelor, one master and one doctoral candidate will be considered"  # on the page, never quoted below


def _reply(**requirement):
    values = {"category": "nationality", "key": "nationality", "value": "Pakistani", "evidence": QUOTA, **requirement}
    return json.dumps({"name": "AZS", "requirements": [values]})


@pytest.fixture
def provider(monkeypatch):
    import app.data.repositories.db as db_mod

    def no_database(*args, **kwargs):
        raise AssertionError("the probe must not open a database session")

    monkeypatch.setattr(db_mod, "SessionLocal", no_database)
    fake = SimpleNamespace(calls=[], reply=_reply())
    fake.models = fake

    def generate_content(*, model, contents, config=None):
        fake.calls.append(contents)
        return SimpleNamespace(text=fake.reply)

    fake.generate_content = generate_content
    monkeypatch.setattr(llm, "get_gemini_client", lambda: fake)
    yield fake
    llm_gate.install_gate(None)
    llm_gate.install_usage_recorder(None)


def _probe(path=FIXTURE):
    return rc.main(["probe", "--html", str(path), "--url", URL])


def _verdicts(out: str) -> list[dict]:
    return [json.loads(line.split(": ", 1)[1]) for line in out.splitlines() if line.startswith("requirement ")]


def test_it_makes_one_request_with_the_prompt_of_the_step(provider, capsys):
    assert _probe() == 0
    text = load_html(FIXTURE.read_text(encoding="utf-8"), source_url=URL, scholarship_id="").text
    assert provider.calls == [build_page_prompt(text, source_url=URL)]


def test_the_request_passes_the_gate_in_the_backfill_class_and_no_second_one_is_allowed(provider, capsys, monkeypatch):
    seen = []
    real = rc._OneRequestGate.acquire

    def spy(self, request_type, priority):
        seen.append((request_type.value, priority.value))
        return real(self, request_type, priority)

    monkeypatch.setattr(rc._OneRequestGate, "acquire", spy)
    assert _probe() == 0
    assert seen == [("generate", "backfill")]
    gate = llm_gate.get_gate()
    with pytest.raises(llm_gate.LlmBudgetDeferred):
        gate.acquire(llm_gate.RequestType.GENERATE, llm_gate.Priority.BACKFILL)


def test_it_prints_the_raw_reply_and_why_each_fact_fails(provider, capsys):
    assert _probe() == 0
    out = capsys.readouterr().out
    assert provider.reply in out
    assert _verdicts(out) == [{
        "category": "nationality", "value": "Pakistani", "quote_in_page": True, "value_in_quote": False, "grounded": False,
        "first_failing_reason": "value_not_in_quote",
    }]
    assert "eligibility requirements grounded: 0" in out


@pytest.mark.parametrize(
    "requirement, reason, grounded",
    [
        ({"value": "Pakistan/AJ&K"}, None, True),
        ({"value": "Pakistan/AJ&K", "category": "other"}, "category_not_eligibility", True),
        ({"evidence": "citizens of Pakistan may apply"}, "quote_not_in_page", False),
        ({"evidence": None}, "no_quote", False),
    ],
)
def test_the_first_failing_reason(provider, capsys, requirement, reason, grounded):
    provider.reply = _reply(**requirement)
    assert _probe() == 0
    [verdict] = _verdicts(capsys.readouterr().out)
    assert verdict["first_failing_reason"] == reason and verdict["grounded"] is grounded


def test_an_empty_requirement_list_is_said_plainly(provider, capsys):
    provider.reply = json.dumps({"name": "AZS", "requirements": []})
    assert _probe() == 0
    assert "the reply has no requirement" in capsys.readouterr().out


def test_it_prints_no_page_text_beyond_the_quotes(provider, capsys):
    assert _probe() == 0
    assert UNQUOTED not in capsys.readouterr().out


def test_a_missing_file_is_refused_with_exit_2_and_no_request(provider, capsys, tmp_path):
    assert _probe(tmp_path / "absent.html") == 2
    assert provider.calls == [] and "no such file" in capsys.readouterr().out


def test_an_unreadable_reply_is_printed_and_exits_1(provider, capsys):
    provider.reply = "I cannot help with that."
    assert _probe() == 1
    out = capsys.readouterr().out
    assert "I cannot help with that." in out and "LlmResponseUnparseable" in out


def test_a_provider_that_is_not_configured_exits_1_with_the_class_name_only(provider, capsys, monkeypatch):
    def not_configured():
        raise llm.LlmNotConfiguredError()

    monkeypatch.setattr(llm, "get_gemini_client", not_configured)
    assert _probe() == 1
    assert "LlmNotConfiguredError" in capsys.readouterr().out
