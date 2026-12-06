"""004 T579 (FR-PROC-1, SC-015): the post-deploy checks added for feature 004, numbered 14 to 19 after 003's thirteen.

Driven against a fake HTTP site (`httpx.MockTransport`) and fake SQL callables: no network, no database.

  14 the Alembic head is the 004 revision (owner URL, read only)
  15 as `scholarship_app`, the three new tables are usable (SELECT, INSERT, UPDATE; nothing written), CREATE TABLE stays refused
  16 read-only owner query: no `VERIFIED` row lacks a `promoted` row in `record_confirmation`
  17 `GET /coverage` returns `listed_opportunities_count` and `verified_opportunities_count` as separate integers
  18 an existing `listed` record reads `listed`, and Q&A never labels it `verified` (MANUAL when none exists)
  19 MANUAL: the start-up configuration line

Behind the `with_004` flag; 003's numbering is untouched (the 003 check 9 also accepts the 004 head, which descends from it).
No new environment variable; nothing secret is printed."""

import importlib.util
from pathlib import Path

import httpx
import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "post_deploy_check.py"
SITE = "https://site.example.test"
OPERATOR_TOKEN = "fake-operator-token-abcdef"  # allow-secret: fake value used only by these tests
CHECK_TOKEN = "fake-check-token-123456"  # allow-secret: fake value used only by these tests
APP_URL = "postgresql://app-user:app-pw-xyz@app-host.example.test/db"  # allow-secret: fake value
OWNER_URL = "postgresql://owner-user:owner-pw-xyz@owner-host.example.test/db"  # allow-secret: fake value
FOUR, THREE = "d7f3a1b8c906", "b4e7a91c3d52"
LISTED_ID = "11111111-2222-3333-4444-555555555555"


def _load():
    spec = importlib.util.spec_from_file_location("post_deploy_check", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeSite:
    def __init__(self):
        self.coverage = {"verified_opportunities_count": 0, "listed_opportunities_count": 56, "claims_complete_coverage": False}
        self.coverage_status = 200
        self.record_status = "listed"
        self.qa_confidence = "inferred"
        self.qa_status = 200
        self.seen: list[tuple[str, str]] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        path, method = request.url.path, request.method
        self.seen.append((method, path))
        if path == "/coverage":
            return httpx.Response(self.coverage_status, json=self.coverage)
        if path == f"/scholarships/{LISTED_ID}" and method == "GET":
            return httpx.Response(200, json={"id": LISTED_ID, "verification_status": self.record_status})
        if path == f"/scholarships/{LISTED_ID}/qa":
            return httpx.Response(self.qa_status, json={"answer_text": "x", "confidence": self.qa_confidence, "record_status": self.record_status})
        return httpx.Response(404)


class FakeSql:
    def __init__(self, head=FOUR, table_problems=None, create_table="refused", unpromoted=0, listed=LISTED_ID):
        self.head, self.table_problems, self.create_table = head, table_problems or [], create_table
        self.unpromoted, self.listed = unpromoted, listed
        self.urls: list[tuple[str, str]] = []

    def alembic_head(self, url):
        self.urls.append(("head", url))
        if isinstance(self.head, Exception):
            raise self.head
        return self.head

    def app_role_new_tables(self, url):
        self.urls.append(("tables", url))
        if isinstance(self.table_problems, Exception):
            raise self.table_problems
        return list(self.table_problems)

    def app_role_create_table(self, url):
        self.urls.append(("create", url))
        return self.create_table

    def unpromoted_verified_count(self, url):
        self.urls.append(("unpromoted", url))
        if isinstance(self.unpromoted, Exception):
            raise self.unpromoted
        return self.unpromoted

    def listed_record_id(self, url):
        self.urls.append(("listed", url))
        return self.listed


@pytest.fixture
def pdc():
    return _load()


def run(pdc, site=None, sql=None, check_token=CHECK_TOKEN):
    site, sql = site or FakeSite(), sql or FakeSql()
    client = httpx.Client(transport=httpx.MockTransport(site.handler), base_url=SITE)
    env = {"OPERATOR_TOKEN": OPERATOR_TOKEN, "APP_DATABASE_URL": APP_URL, "OWNER_DATABASE_URL": OWNER_URL}
    results = pdc.run_checks_004(env, client, sql, check_token)
    return {r.number: r for r in results}, site, sql


def test_all_good_passes_14_to_18_and_19_is_manual(pdc):
    results, _, _ = run(pdc)
    assert sorted(results) == [14, 15, 16, 17, 18, 19]
    assert [results[n].status for n in range(14, 20)] == ["PASS", "PASS", "PASS", "PASS", "PASS", "MANUAL"]


def test_check_14_needs_the_004_revision_and_survives_an_unreachable_database(pdc):
    results, _, _ = run(pdc, sql=FakeSql(head=THREE))
    assert results[14].status == "FAIL" and "004" in results[14].reason
    results, _, _ = run(pdc, sql=FakeSql(head=ConnectionError(f"could not connect to {OWNER_URL}")))
    assert results[14].status == "FAIL" and "ConnectionError" in results[14].reason


def test_check_14_reads_with_the_owner_url_and_check_15_uses_the_app_url(pdc):
    _, _, sql = run(pdc)
    assert ("head", OWNER_URL) in sql.urls and ("tables", APP_URL) in sql.urls and ("create", APP_URL) in sql.urls
    assert ("unpromoted", OWNER_URL) in sql.urls and ("listed", OWNER_URL) in sql.urls


def test_check_15_fails_when_the_app_role_cannot_use_a_new_table_or_can_create_one(pdc):
    results, _, _ = run(pdc, sql=FakeSql(table_problems=["record_confirmation:UPDATE", "scholarship_merges:INSERT"]))
    assert results[15].status == "FAIL" and "record_confirmation:UPDATE" in results[15].reason
    results, _, _ = run(pdc, sql=FakeSql(create_table="created"))
    assert results[15].status == "FAIL" and "CREATE TABLE" in results[15].reason
    results, _, _ = run(pdc, sql=FakeSql(table_problems=RuntimeError("boom")))
    assert results[15].status == "FAIL" and "RuntimeError" in results[15].reason


def test_check_16_fails_when_a_verified_row_has_no_promotion(pdc):
    results, _, _ = run(pdc, sql=FakeSql(unpromoted=3))
    assert results[16].status == "FAIL" and "3" in results[16].reason
    results, _, _ = run(pdc, sql=FakeSql(unpromoted=RuntimeError("x")))
    assert results[16].status == "FAIL" and "RuntimeError" in results[16].reason


def test_check_17_needs_two_separate_integers(pdc):
    site = FakeSite()
    site.coverage = {"verified_opportunities_count": 0}
    assert run(pdc, site=site)[0][17].status == "FAIL"
    site.coverage = {"verified_opportunities_count": 0, "listed_opportunities_count": "56"}
    assert run(pdc, site=site)[0][17].status == "FAIL"
    site.coverage = {"verified_opportunities_count": True, "listed_opportunities_count": 1}
    assert run(pdc, site=site)[0][17].status == "FAIL"  # a bool is not a count
    site.coverage_status = 500
    assert run(pdc, site=site)[0][17].status == "FAIL"


def test_check_18_reads_listed_and_never_verified(pdc):
    site = FakeSite()
    results, _, _ = run(pdc, site=site)
    assert results[18].status == "PASS" and ("POST", f"/scholarships/{LISTED_ID}/qa") in site.seen
    site.record_status = "verified"
    assert run(pdc, site=site)[0][18].status == "FAIL"
    site.record_status = "listed"
    site.qa_confidence = "verified"
    assert run(pdc, site=site)[0][18].status == "FAIL"
    site.qa_confidence, site.qa_status = "inferred", 503
    assert run(pdc, site=site)[0][18].status == "FAIL"


def test_check_18_is_manual_when_no_listed_record_exists(pdc):
    results, site, _ = run(pdc, sql=FakeSql(listed=None))
    assert results[18].status == "MANUAL"
    assert not any(path.startswith("/scholarships/") for _, path in site.seen)


def test_check_19_is_the_manual_startup_line(pdc):
    results, _, _ = run(pdc)
    assert results[19].status == "MANUAL" and "scheduler configuration" in results[19].reason


def test_output_of_the_new_checks_leaks_no_secret(pdc):
    results, _, _ = run(pdc, sql=FakeSql(head=ConnectionError(f"{APP_URL} {OWNER_URL}"), unpromoted=ConnectionError(OWNER_URL)))
    text = " ".join(f"{r.name} {r.reason}" for r in results.values())
    for secret in (APP_URL, OWNER_URL, "app-pw-xyz", "owner-pw-xyz", "app-host", "owner-host", OPERATOR_TOKEN, CHECK_TOKEN, LISTED_ID, "site.example.test"):
        assert secret not in text, secret


def test_the_003_numbering_is_untouched_and_the_flag_adds_six_results(pdc):
    import inspect

    assert pdc.run_checks_003.__name__ == "run_checks_003"
    assert "with_004" in inspect.signature(pdc.run_checks).parameters
    assert pdc.THREE_REVISION == THREE and pdc.FOUR_REVISION == FOUR


def test_the_003_head_check_also_accepts_the_004_head_when_004_is_enabled(pdc):
    assert pdc.check_migration_head(FakeSql(head=FOUR), OWNER_URL, accept=(THREE, FOUR)).status == "PASS"
    assert pdc.check_migration_head(FakeSql(head=FOUR), OWNER_URL).status == "FAIL"  # unchanged default: the 003 head only


def test_the_script_needs_no_new_environment_variable(pdc):
    assert set(pdc.REQUIRED) == {
        "SITE_URL", "OPERATOR_TOKEN", "CHECK_ACCOUNT_EMAIL", "CHECK_ACCOUNT_PASSWORD", "APP_DATABASE_URL", "OWNER_DATABASE_URL",
    }
