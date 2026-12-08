"""006 post-deploy checks (SC-020), numbered 20 to 29 after 004's 19. Extended by every batch with its own checks.

B1 adds 22 (`GET /monitoring/usage` is operator only) and 23 (a measured usage row exists after the first generate call;
MANUAL until one has). Driven against a fake HTTP site (`httpx.MockTransport`) and fake SQL callables: no network, no
database. Behind the `with_006` flag; 003's and 004's numbering is untouched, and the older head checks (9 and 14) also
accept the 006 heads, as 004 did for 003's check 9 (otherwise they would fail forever after the first 006 migration)."""

import importlib.util
import inspect
from pathlib import Path

import httpx
import pytest

BACKEND = Path(__file__).resolve().parents[2]
SCRIPT = BACKEND / "scripts" / "post_deploy_check.py"
SITE = "https://site.example.test"
OPERATOR_TOKEN = "fake-operator-token-abcdef"  # allow-secret: fake value used only by these tests
CHECK_TOKEN = "fake-check-token-123456"  # allow-secret: fake value used only by these tests
APP_URL = "postgresql://app-user:app-pw-xyz@app-host.example.test/db"  # allow-secret: fake value
OWNER_URL = "postgresql://owner-user:owner-pw-xyz@owner-host.example.test/db"  # allow-secret: fake value
FOUR, THREE = "d7f3a1b8c906", "b4e7a91c3d52"


def _load():
    spec = importlib.util.spec_from_file_location("post_deploy_check", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeSite:
    def __init__(self):
        self.usage_for_check_account = 403
        self.usage_for_operator = 200
        self.seen: list[tuple[str, str, str]] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        auth = request.headers.get("authorization", "")
        self.seen.append((request.method, request.url.path, auth))
        if request.url.path == "/monitoring/usage":
            if OPERATOR_TOKEN in auth:
                return httpx.Response(self.usage_for_operator, json={})
            return httpx.Response(self.usage_for_check_account, json={"detail": "Operator access required"})
        return httpx.Response(404)


class FakeSql:
    def __init__(self, measured=3):
        self.measured = measured
        self.urls: list[tuple[str, str]] = []

    def measured_usage_count(self, url):
        self.urls.append(("measured", url))
        if isinstance(self.measured, Exception):
            raise self.measured
        return self.measured


@pytest.fixture
def pdc():
    return _load()


def run(pdc, site=None, sql=None):
    site, sql = site or FakeSite(), sql or FakeSql()
    client = httpx.Client(transport=httpx.MockTransport(site.handler), base_url=SITE)
    env = {"OPERATOR_TOKEN": OPERATOR_TOKEN, "APP_DATABASE_URL": APP_URL, "OWNER_DATABASE_URL": OWNER_URL}
    results = pdc.run_checks_006(env, client, sql, CHECK_TOKEN)
    return {r.number: r for r in results}, site, sql


# -- B1: checks 22 and 23 -------------------------------------------------------------------------------------------


def test_b1_adds_checks_22_and_23(pdc):
    results, _, _ = run(pdc)
    assert [n for n in sorted(results) if n in (22, 23)] == [22, 23]
    assert results[22].status == "PASS" and results[23].status == "PASS"


def test_check_22_needs_403_for_the_check_account_and_200_for_the_operator(pdc):
    site = FakeSite()
    results, site, _ = run(pdc, site=site)
    assert [h for m, p, h in site.seen if p == "/monitoring/usage"] == [f"Bearer {CHECK_TOKEN}", f"Bearer {OPERATOR_TOKEN}"]
    site = FakeSite()
    site.usage_for_check_account = 200  # a non-operator may read it: that is a failure
    assert run(pdc, site=site)[0][22].status == "FAIL"
    site = FakeSite()
    site.usage_for_operator = 500
    results = run(pdc, site=site)[0]
    assert results[22].status == "FAIL" and "operator" in results[22].reason


def test_check_22_fails_without_a_check_account_token(pdc):
    assert pdc.check_usage_route(httpx.Client(transport=httpx.MockTransport(FakeSite().handler), base_url=SITE), None, OPERATOR_TOKEN).status == "FAIL"


def test_check_23_is_manual_until_a_measured_row_exists_then_passes(pdc):
    results, _, sql = run(pdc, sql=FakeSql(measured=0))
    assert results[23].status == "MANUAL" and "generate" in results[23].reason
    assert ("measured", OWNER_URL) in sql.urls  # read with the owner URL, read-only
    assert run(pdc, sql=FakeSql(measured=1))[0][23].status == "PASS"


def test_check_23_fails_by_class_name_only_when_the_query_fails(pdc):
    results, _, _ = run(pdc, sql=FakeSql(measured=ConnectionError(f"could not connect to {OWNER_URL}")))
    assert results[23].status == "FAIL" and "ConnectionError" in results[23].reason
    assert OWNER_URL not in results[23].reason and "owner-pw-xyz" not in results[23].reason


def test_output_of_the_new_checks_leaks_no_secret(pdc):
    site = FakeSite()
    site.usage_for_operator = 500
    results, _, _ = run(pdc, site=site, sql=FakeSql(measured=ConnectionError(f"{APP_URL} {OWNER_URL}")))
    text = " ".join(f"{r.name} {r.reason}" for r in results.values())
    for secret in (APP_URL, OWNER_URL, "app-pw-xyz", "owner-pw-xyz", "app-host", "owner-host", OPERATOR_TOKEN, CHECK_TOKEN, "site.example.test"):
        assert secret not in text, secret


# -- the older head checks accept the 006 heads --------------------------------------------------------------------------


def test_006_heads_are_listed_and_the_b1_revision_is_one_of_them(pdc):
    versions = BACKEND / "migrations" / "versions"
    [path] = list(versions.glob("*_llm_usage.py"))
    spec = importlib.util.spec_from_file_location("b1_rev", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.revision in pdc.SIX_REVISIONS


def test_check_9_and_14_accept_a_006_head_only_when_006_is_enabled(pdc):
    b1 = pdc.SIX_REVISIONS[0]

    class Sql:
        def alembic_head(self, url):
            return b1

    assert pdc.check_migration_head(Sql(), OWNER_URL, accept=(THREE, FOUR, *pdc.SIX_REVISIONS)).status == "PASS"
    assert pdc.check_migration_head(Sql(), OWNER_URL, accept=(THREE, FOUR)).status == "FAIL"  # 004-only behaviour unchanged
    assert pdc.check_004_migration_head(Sql(), OWNER_URL, accept=(FOUR, *pdc.SIX_REVISIONS)).status == "PASS"
    assert pdc.check_004_migration_head(Sql(), OWNER_URL).status == "FAIL"  # default unchanged


def test_run_checks_has_a_with_006_flag_and_the_default_is_unchanged(pdc):
    params = inspect.signature(pdc.run_checks).parameters
    assert "with_006" in params and params["with_006"].default is False


def test_the_script_needs_no_new_environment_variable(pdc):
    assert set(pdc.REQUIRED) == {
        "SITE_URL", "OPERATOR_TOKEN", "CHECK_ACCOUNT_EMAIL", "CHECK_ACCOUNT_PASSWORD", "APP_DATABASE_URL", "OWNER_DATABASE_URL",
    }
