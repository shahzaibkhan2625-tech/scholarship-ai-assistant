"""Post-deploy checks for feature 010 (US9, FR-DEPLOY-2, SC-009) and feature 003 (T464/T465).

Run after the containers are recreated; see docs/operations-hardening.md "Deploy 010" and "Deploy 003".
Checks 1-8 are 010's; checks 9-13 are 003's (the Alembic head, the new tables' privileges, the operator budget
view, a repeated manual run, and the manual start-up-line check); checks 14-19 are 004's (the 004 head, the three new
tables, no verified record without a promotion, the two coverage counts, a listed record read, the manual start-up line);
006's are numbered 20-29 and added batch by batch (22, 23: token usage; 28: a record's page set is readable).
No new environment variable is needed.
Everything comes from environment variables (nothing on the command line, nothing read from a
file) and nothing secret is printed: a failure shows the check number, a fixed description and the
HTTP status or exception class, never a URL, token, password or e-mail address.

  SITE_URL                 public address of the site, e.g. https://<site>
  OPERATOR_TOKEN           access token of the owner's operator account
  CHECK_ACCOUNT_EMAIL      the ONE fixed non-operator check account (signed up on the first run,
  CHECK_ACCOUNT_PASSWORD   logged into on later runs, so no account is created per run; 8-72 bytes)
  APP_DATABASE_URL         scholarship_app URL (the restricted role)
  OWNER_DATABASE_URL       owner URL (read-only query)
  SITE_VERIFY_TLS          optional; "0" skips certificate checks (Caddy `tls internal`)

Prints PASS, FAIL or MANUAL per check and exits non-zero if any check is FAIL (2 if a variable
is missing). Check 7 (the alert e-mail) cannot be automated and is always MANUAL.
"""

import os
import sys
import time
import uuid
from dataclasses import dataclass

import httpx

REQUIRED = (
    "SITE_URL",
    "OPERATOR_TOKEN",
    "CHECK_ACCOUNT_EMAIL",
    "CHECK_ACCOUNT_PASSWORD",
    "APP_DATABASE_URL",
    "OWNER_DATABASE_URL",
)
TIMEOUT_SECONDS = 20.0
THREE_REVISION = "b4e7a91c3d52"  # feature 003's Alembic revision
FOUR_REVISION = "d7f3a1b8c906"  # feature 004's Alembic revision (it descends from 003's)
# Feature 006's revisions, one per batch that needs one, in chain order (each descends from the one before). Checks 9
# and 14 pin an older head, so when the 006 checks run they also accept these; otherwise they would fail for good after
# the first 006 migration (as 003's check 9 did for 004).
SIX_REVISIONS = (
    "c8e2a5f7d140",  # B1: llm_usage
    "a4f19c6b2e87",  # B2: page set
)
THREE_TABLES = ("llm_budget_ledger", "llm_budget_state", "source_check_state")
FOUR_TABLES = ("record_confirmation", "scholarship_merges", "verification_reclassification")
RUN_POLL_SECONDS = 3.0
RUN_TIMEOUT_SECONDS = 180.0
METADATA_URL = "http://169.254.169.254/"
WEAK_PASSWORD = "x" * 7  # one below the 8-byte minimum


@dataclass
class Result:
    number: int
    name: str
    status: str  # PASS | FAIL | MANUAL
    reason: str = ""


def _ok(number: int, name: str, reason: str = "") -> Result:
    return Result(number, name, "PASS", reason)


def _fail(number: int, name: str, reason: str) -> Result:
    return Result(number, name, "FAIL", reason)


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _expect(client, method, path, number, name, want, **kwargs):
    """Send one request; return (response | None, FAIL Result | None)."""
    try:
        response = client.request(method, path, **kwargs)
    except httpx.HTTPError as exc:
        return None, _fail(number, name, f"{method} {path} raised {type(exc).__name__}")
    if response.status_code != want:
        return response, _fail(number, name, f"{method} {path} returned {response.status_code}, expected {want}")
    return response, None


class PsycopgSql:
    """The two database probes. Only exception class names are ever surfaced."""

    def app_role_create_table(self, url: str) -> str:
        import psycopg

        with psycopg.connect(url, connect_timeout=15) as conn:
            try:
                conn.execute("CREATE TABLE zz_check (a int)")
            except psycopg.errors.InsufficientPrivilege:
                conn.rollback()
                return "refused"
            conn.rollback()  # DDL is transactional: nothing stays behind
            return "created"

    def alembic_head(self, url: str) -> str | None:
        import psycopg

        with psycopg.connect(url, connect_timeout=15) as conn:
            row = conn.execute("SELECT version_num FROM alembic_version").fetchone()
            return row[0] if row else None

    def app_role_budget_tables(self, url: str) -> list[str]:
        """SELECT and a no-row UPDATE on each 003 table as the app role, all rolled back. Returns the
        `table:operation` pairs that failed (empty when the role can use every table)."""
        import psycopg

        problems: list[str] = []
        for table in THREE_TABLES:
            update_column = "count" if table == "llm_budget_ledger" else "updated_at" if table == "source_check_state" else "request_type"
            for operation, statement in (
                ("SELECT", f"SELECT 1 FROM {table} LIMIT 1"),
                ("UPDATE", f"UPDATE {table} SET {update_column} = {update_column} WHERE false"),
            ):
                with psycopg.connect(url, connect_timeout=15) as conn:
                    try:
                        conn.execute(statement)
                    except psycopg.errors.InsufficientPrivilege:
                        problems.append(f"{table}:{operation}")
                    finally:
                        conn.rollback()
        return problems

    def app_role_new_tables(self, url: str) -> list[str]:
        """004: SELECT and a no-row UPDATE on each of the three new tables as the app role, and the INSERT privilege (asked
        of the server, not exercised, so no row is ever written), all in connections that are rolled back. Returns the
        `table:operation` pairs that are not permitted."""
        import psycopg

        problems: list[str] = []
        for table in FOUR_TABLES:
            update_column = {"record_confirmation": "state", "scholarship_merges": "qdrant_repointed"}.get(table, "migrated_at")
            with psycopg.connect(url, connect_timeout=15) as conn:
                try:
                    for operation, statement in (
                        ("SELECT", f"SELECT 1 FROM {table} LIMIT 1"),
                        ("UPDATE", f"UPDATE {table} SET {update_column} = {update_column} WHERE false"),
                    ):
                        try:
                            conn.execute(statement)
                        except psycopg.errors.InsufficientPrivilege:
                            problems.append(f"{table}:{operation}")
                            conn.rollback()
                    allowed = conn.execute("SELECT has_table_privilege(current_user, %s, 'INSERT')", (table,)).fetchone()
                    if not allowed or not allowed[0]:
                        problems.append(f"{table}:INSERT")
                finally:
                    conn.rollback()
        return problems

    def unpromoted_verified_count(self, url: str) -> int:
        """Owner, read only: verified records that no `promoted` confirmation row accounts for."""
        import psycopg

        with psycopg.connect(url, connect_timeout=15) as conn:
            row = conn.execute(
                "SELECT count(*) FROM scholarships s WHERE s.verification_status = 'VERIFIED' AND NOT EXISTS "
                "(SELECT 1 FROM record_confirmation c WHERE c.scholarship_id = s.id AND c.state = 'promoted')"
            ).fetchone()
            return int(row[0]) if row else 0

    def listed_record_id(self, url: str) -> str | None:
        import psycopg

        with psycopg.connect(url, connect_timeout=15) as conn:
            row = conn.execute("SELECT id FROM scholarships WHERE verification_status = 'LISTED' LIMIT 1").fetchone()
            return str(row[0]) if row else None

    def record_with_page_set_id(self, url: str) -> str | None:
        """Owner, read only: one record that has a stored page set."""
        import psycopg

        with psycopg.connect(url, connect_timeout=15) as conn:
            row = conn.execute("SELECT scholarship_id FROM record_page LIMIT 1").fetchone()
            return str(row[0]) if row else None

    def measured_usage_count(self, url: str) -> int:
        """Owner, read only: how many `llm_usage` rows carry provider-measured tokens."""
        import psycopg

        with psycopg.connect(url, connect_timeout=15) as conn:
            row = conn.execute("SELECT count(*) FROM llm_usage WHERE measured").fetchone()
            return int(row[0]) if row else 0

    def operator_count(self, url: str) -> int:
        import psycopg

        with psycopg.connect(url, connect_timeout=15) as conn:
            return len(conn.execute("SELECT 1 FROM users WHERE is_operator").fetchall())


def check_health(client) -> Result:
    name = "site answers over HTTPS (/health)"
    _, failure = _expect(client, "GET", "/health", 1, name, 200)
    return failure or _ok(1, name)


def check_accounts(client, email: str, password: str) -> tuple[Result, str | None]:
    """Weak password refused; the fixed account signs up (201) or, after a 409, logs in."""
    name = "password rules; fixed check account signs up or logs in"
    _, failure = _expect(client, "POST", "/auth/signup", 2, name, 422, json={"email": email, "password": WEAK_PASSWORD})
    if failure:
        return _fail(2, name, f"a 7-character password was not refused: {failure.reason}"), None
    try:
        signup = client.post("/auth/signup", json={"email": email, "password": password})
    except httpx.HTTPError as exc:
        return _fail(2, name, f"POST /auth/signup raised {type(exc).__name__}"), None
    if signup.status_code not in (201, 409):
        return _fail(2, name, f"POST /auth/signup returned {signup.status_code}, expected 201 or 409"), None
    login, failure = _expect(client, "POST", "/auth/login", 2, name, 200, json={"email": email, "password": password})
    if failure:
        return failure, None
    token = login.json().get("access_token")
    if not token:
        return _fail(2, name, "POST /auth/login returned no access token"), None
    return _ok(2, name, "created" if signup.status_code == 201 else "existing account"), token


def check_operator_boundary(client, check_token: str | None, operator_token: str) -> Result:
    name = "non-operator forbidden on operator routes, operator allowed"
    if not check_token:
        return _fail(3, name, "no check-account token (check 2 failed)")
    guest = _bearer(check_token)
    _, failure = _expect(client, "POST", "/monitoring/runs", 3, name, 403, headers=guest)
    if failure:
        return failure
    _, failure = _expect(client, "GET", f"/monitoring/runs/{uuid.uuid4()}", 3, name, 403, headers=guest)
    if failure:
        return failure
    _, failure = _expect(client, "GET", "/monitoring/runs", 3, name, 200, headers=guest)
    if failure:
        return _fail(3, name, "check account " + failure.reason + " (list)")
    operator = _bearer(operator_token)
    _, failure = _expect(client, "POST", "/monitoring/runs", 3, name, 202, headers=operator)
    if failure:
        return _fail(3, name, "operator " + failure.reason)
    _, failure = _expect(client, "GET", "/monitoring/runs", 3, name, 200, headers=operator)
    if failure:
        return _fail(3, name, "operator " + failure.reason + " (list)")
    return _ok(3, name)


def check_match_url_blocked(client, check_token: str | None) -> Result:
    name = "match-url to the metadata address is refused"
    if not check_token:
        return _fail(4, name, "no check-account token (check 2 failed)")
    response, failure = _expect(
        client, "POST", "/scholarships/match-url", 4, name, 422, headers=_bearer(check_token), json={"url": METADATA_URL}
    )
    if failure:
        return failure
    try:
        error = str(response.json().get("error", ""))
    except ValueError:
        error = ""
    if "blocked" not in error:
        return _fail(4, name, "returned 422 but the error does not say blocked")
    return _ok(4, name)


def check_app_role_cannot_create(sql, url: str) -> Result:
    name = "app database role cannot create a table"
    try:
        outcome = sql.app_role_create_table(url)
    except Exception as exc:  # noqa: BLE001 - only the class name may be shown
        return _fail(5, name, f"could not run the probe: {type(exc).__name__}")
    if outcome != "refused":
        return _fail(5, name, "CREATE TABLE zz_check was not refused")
    return _ok(5, name)


def check_metrics_hidden(client) -> Result:
    name = "public /metrics is refused"
    _, failure = _expect(client, "GET", "/metrics", 6, name, 404)
    return failure or _ok(6, name)


def check_alert_email_manual() -> Result:
    return Result(7, "alert e-mail reaches the owner", "MANUAL", "trigger one alert and confirm the mail within 5 minutes")


def check_single_operator(sql, url: str) -> Result:
    name = "the owner is the only operator"
    try:
        count = sql.operator_count(url)
    except Exception as exc:  # noqa: BLE001
        return _fail(8, name, f"could not run the query: {type(exc).__name__}")
    if count != 1:
        return _fail(8, name, f"{count} operator rows, expected exactly 1")
    return _ok(8, name)


# -- feature 003 (T465) --------------------------------------------------------------------------------------------


def check_migration_head(sql, owner_url: str, accept: tuple[str, ...] = (THREE_REVISION,)) -> Result:
    """`accept` is only widened (to the 004 head as well) when the 004 checks run: the 004 revision descends from 003's."""
    name = "Alembic head is the 003 revision"
    try:
        head = sql.alembic_head(owner_url)
    except Exception as exc:  # noqa: BLE001 - only the class name may be shown
        return _fail(9, name, f"could not read the head: {type(exc).__name__}")
    if head not in accept:
        return _fail(9, name, "the database head is not the 003 revision")
    return _ok(9, name)


def check_new_tables_usable(sql, app_url: str) -> Result:
    name = "app role can SELECT and UPDATE the three 003 tables"
    try:
        problems = sql.app_role_budget_tables(app_url)
    except Exception as exc:  # noqa: BLE001
        return _fail(10, name, f"could not run the probe: {type(exc).__name__}")
    if problems:
        return _fail(10, name, "not permitted: " + ", ".join(problems))
    return _ok(10, name)


def check_budget_view(client, check_token: str | None, operator_token: str) -> Result:
    name = "GET /monitoring/budget: 403 for a non-operator, 200 for the operator"
    if not check_token:
        return _fail(11, name, "no check-account token (check 2 failed)")
    _, failure = _expect(client, "GET", "/monitoring/budget", 11, name, 403, headers=_bearer(check_token))
    if failure:
        return _fail(11, name, "check account " + failure.reason)
    _, failure = _expect(client, "GET", "/monitoring/budget", 11, name, 200, headers=_bearer(operator_token))
    if failure:
        return _fail(11, name, "operator " + failure.reason)
    return _ok(11, name)


def _json(response) -> dict | list:
    try:
        return response.json()
    except ValueError:
        return {}


def _wait_for_run(client, headers, run_id, sleep) -> dict | None:
    """Poll one run until it is no longer `running`; `None` when it does not finish in time."""
    waited = 0.0
    while waited <= RUN_TIMEOUT_SECONDS:
        try:
            response = client.get(f"/monitoring/runs/{run_id}", headers=headers)
        except httpx.HTTPError:
            return None
        body = _json(response)
        if response.status_code == 200 and isinstance(body, dict) and body.get("status") not in (None, "running"):
            return body
        sleep(RUN_POLL_SECONDS)
        waited += RUN_POLL_SECONDS
    return None


def _wait_until_idle(client, headers, sleep) -> bool:
    """A run another check started may still be going; only one run at a time is allowed."""
    waited = 0.0
    while waited <= RUN_TIMEOUT_SECONDS:
        try:
            response = client.get("/monitoring/runs", params={"limit": 1}, headers=headers)
        except httpx.HTTPError:
            return False
        runs = _json(response) if response.status_code == 200 else []
        if not runs or not isinstance(runs, list) or runs[0].get("status") != "running":
            return True
        sleep(RUN_POLL_SECONDS)
        waited += RUN_POLL_SECONDS
    return False


def check_manual_runs_are_cheap(client, operator_token: str, sleep=time.sleep) -> Result:
    """Two manual runs in a row. A manual run checks only the sources that are DUE (spec story 3, scenario 6), so
    right after the first run the second normally checks nothing; it must never extract the same pages again.
    Today's `allowed` total must never be above the allowance."""
    name = "repeated manual run does not extract again; ledger within the allowance"
    headers = _bearer(operator_token)
    if not _wait_until_idle(client, headers, sleep):
        return _fail(12, name, "a monitoring run was still in progress")
    details = []
    for attempt in (1, 2):
        response, failure = _expect(client, "POST", "/monitoring/runs", 12, name, 202, headers=headers)
        if failure:
            return failure
        run_id = _json(response).get("id")
        if not run_id:
            return _fail(12, name, "POST /monitoring/runs returned no run id")
        detail = _wait_for_run(client, headers, run_id, sleep)
        if detail is None:
            return _fail(12, name, f"manual run {attempt} did not finish in time")
        if detail.get("status") != "completed":
            return _fail(12, name, f"manual run {attempt} ended {detail.get('status')}")
        details.append(detail)
    second = details[1]
    if second.get("sources_processed", 0) > 0 and not second.get("sources_skipped") and not second.get("sources_deferred"):
        return _fail(12, name, "the second run checked sources and extracted again instead of skipping them")
    view, failure = _expect(client, "GET", "/monitoring/budget", 12, name, 200, headers=headers)
    if failure:
        return failure
    generate = (_json(view).get("request_types") or {}).get("generate", {})
    allowance, used = generate.get("allowance"), sum((generate.get("used") or {}).values())
    if allowance is not None and used > allowance:
        return _fail(12, name, "today's allowed total is above the allowance")
    return _ok(12, name)


def check_startup_line_manual() -> Result:
    return Result(
        13, "start-up configuration line is in the log", "MANUAL",
        'sudo podman logs scholarship-ai-assistant_backend_1 | grep "scheduler configuration"',
    )


# -- feature 004 (T579, T581) --------------------------------------------------------------------------------------


def check_004_migration_head(sql, owner_url: str, accept: tuple[str, ...] = (FOUR_REVISION,)) -> Result:
    """`accept` is widened to the 006 heads only when the 006 checks run (they descend from 004's revision)."""
    name = "Alembic head is the 004 revision"
    try:
        head = sql.alembic_head(owner_url)
    except Exception as exc:  # noqa: BLE001 - only the class name may be shown
        return _fail(14, name, f"could not read the head: {type(exc).__name__}")
    if head not in accept:
        return _fail(14, name, "the database head is not the 004 revision")
    return _ok(14, name)


def check_004_tables_usable(sql, app_url: str) -> Result:
    name = "app role can use the three 004 tables; CREATE TABLE still refused"
    try:
        problems = sql.app_role_new_tables(app_url)
        created = sql.app_role_create_table(app_url)
    except Exception as exc:  # noqa: BLE001
        return _fail(15, name, f"could not run the probe: {type(exc).__name__}")
    if problems:
        return _fail(15, name, "not permitted: " + ", ".join(problems))
    if created != "refused":
        return _fail(15, name, "CREATE TABLE was not refused")
    return _ok(15, name)


def check_every_verified_row_was_promoted(sql, owner_url: str) -> Result:
    name = "no verified record lacks a promotion row"
    try:
        count = sql.unpromoted_verified_count(owner_url)
    except Exception as exc:  # noqa: BLE001
        return _fail(16, name, f"could not run the query: {type(exc).__name__}")
    if count != 0:
        return _fail(16, name, f"{count} verified record(s) have no promoted confirmation row")
    return _ok(16, name)


def check_coverage_two_counts(client, token: str) -> Result:
    name = "GET /coverage reports listed and verified counts separately"
    response, failure = _expect(client, "GET", "/coverage", 17, name, 200, headers=_bearer(token))
    if failure:
        return failure
    body = _json(response)
    counts = [body.get(key) if isinstance(body, dict) else None for key in ("listed_opportunities_count", "verified_opportunities_count")]
    if not all(isinstance(c, int) and not isinstance(c, bool) for c in counts):
        return _fail(17, name, "the two counts are not both integers")
    return _ok(17, name)


def check_listed_record_reads_listed(client, sql, owner_url: str, operator_token: str) -> Result:
    name = "a listed record reads listed and Q&A never labels it verified"
    try:
        record_id = sql.listed_record_id(owner_url)
    except Exception as exc:  # noqa: BLE001
        return _fail(18, name, f"could not run the query: {type(exc).__name__}")
    if not record_id:
        return Result(18, name, "MANUAL", "no listed record exists yet; check one by hand after the first run of the confirmation step")
    headers = _bearer(operator_token)
    view, failure = _expect(client, "GET", f"/scholarships/{record_id}", 18, name, 200, headers=headers)
    if failure:
        return failure
    if _json(view).get("verification_status") != "listed":
        return _fail(18, name, "the record does not read listed")
    answer, failure = _expect(
        client, "POST", f"/scholarships/{record_id}/qa", 18, name, 200, headers=headers, json={"question": "What is the application deadline?"}
    )
    if failure:
        return failure
    if _json(answer).get("confidence") == "verified":
        return _fail(18, name, "Q&A labelled an answer about a listed record verified")
    return _ok(18, name)


def check_startup_line_manual_004() -> Result:
    return Result(
        19, "start-up configuration line is still in the log", "MANUAL",
        'sudo podman logs scholarship-ai-assistant_backend_1 | grep "scheduler configuration"  (interval and budget unchanged)',
    )


def run_checks_004(env, client, sql, check_token: str | None, accept_head: tuple[str, ...] = (FOUR_REVISION,)) -> list[Result]:
    return [
        check_004_migration_head(sql, env["OWNER_DATABASE_URL"], accept_head),
        check_004_tables_usable(sql, env["APP_DATABASE_URL"]),
        check_every_verified_row_was_promoted(sql, env["OWNER_DATABASE_URL"]),
        check_coverage_two_counts(client, check_token or env["OPERATOR_TOKEN"]),
        check_listed_record_reads_listed(client, sql, env["OWNER_DATABASE_URL"], env["OPERATOR_TOKEN"]),
        check_startup_line_manual_004(),
    ]


# -- feature 006 (B1: checks 22 and 23; B2: check 28; later batches add 20, 21, 24-27, 29) -------------------------------------------------


def check_usage_route(client, check_token: str | None, operator_token: str) -> Result:
    name = "GET /monitoring/usage: 403 for a non-operator, 200 for the operator"
    if not check_token:
        return _fail(22, name, "no check-account token (check 2 failed)")
    _, failure = _expect(client, "GET", "/monitoring/usage", 22, name, 403, headers=_bearer(check_token))
    if failure:
        return _fail(22, name, "check account " + failure.reason)
    _, failure = _expect(client, "GET", "/monitoring/usage", 22, name, 200, headers=_bearer(operator_token))
    if failure:
        return _fail(22, name, "operator " + failure.reason)
    return _ok(22, name)


def check_usage_row_measured(sql, owner_url: str) -> Result:
    """Owner, read only. MANUAL until a generate call has run: the SDK text on usage metadata is contradictory (research
    R-3), so the first measured row is the proof that the Developer API returns token counts for our key."""
    name = "a measured usage row exists after the first generate call"
    try:
        count = sql.measured_usage_count(owner_url)
    except Exception as exc:  # noqa: BLE001 - only the class name may be shown
        return _fail(23, name, f"could not run the query: {type(exc).__name__}")
    if count < 1:
        return Result(
            23, name, "MANUAL",
            "no measured row yet: after the first generate call, read GET /monitoring/usage (measured_calls must be 1 or more)",
        )
    return _ok(23, name)


def check_page_set_readable(client, sql, owner_url: str, operator_token: str) -> Result:
    """Read only. MANUAL until the confirmation step has stored a page set."""
    name = "a record's page set is readable (official_pages)"
    try:
        record_id = sql.record_with_page_set_id(owner_url)
    except Exception as exc:  # noqa: BLE001 - only the class name may be shown
        return _fail(28, name, f"could not run the query: {type(exc).__name__}")
    if not record_id:
        return Result(
            28, name, "MANUAL",
            "no page set yet: after the first run of the confirmation step, read one record and look for official_pages",
        )
    view, failure = _expect(client, "GET", f"/scholarships/{record_id}", 28, name, 200, headers=_bearer(operator_token))
    if failure:
        return failure
    body = _json(view)
    if not (isinstance(body, dict) and body.get("official_pages")):
        return _fail(28, name, "the record shows no official page")
    return _ok(28, name)


def run_checks_006(env, client, sql, check_token: str | None) -> list[Result]:
    return [
        check_usage_route(client, check_token, env["OPERATOR_TOKEN"]),
        check_usage_row_measured(sql, env["OWNER_DATABASE_URL"]),
        check_page_set_readable(client, sql, env["OWNER_DATABASE_URL"], env["OPERATOR_TOKEN"]),
    ]


def run_checks_003(env, client, sql, check_token: str | None, sleep=time.sleep, accept_head: tuple[str, ...] = (THREE_REVISION,)) -> list[Result]:
    return [
        check_migration_head(sql, env["OWNER_DATABASE_URL"], accept_head),
        check_new_tables_usable(sql, env["APP_DATABASE_URL"]),
        check_budget_view(client, check_token, env["OPERATOR_TOKEN"]),
        check_manual_runs_are_cheap(client, env["OPERATOR_TOKEN"], sleep),
        check_startup_line_manual(),
    ]


def run_checks(env, client, sql, *, with_003: bool = False, with_004: bool = False, with_006: bool = False) -> list[Result]:
    """010's eight checks; `with_003` appends feature 003's (numbered 9-13), `with_004` then feature 004's (14-19),
    `with_006` then feature 006's (20-29, added batch by batch)."""
    account, token = check_accounts(client, env["CHECK_ACCOUNT_EMAIL"], env["CHECK_ACCOUNT_PASSWORD"])
    results = [
        check_health(client),
        account,
        check_operator_boundary(client, token, env["OPERATOR_TOKEN"]),
        check_match_url_blocked(client, token),
        check_app_role_cannot_create(sql, env["APP_DATABASE_URL"]),
        check_metrics_hidden(client),
        check_alert_email_manual(),
        check_single_operator(sql, env["OWNER_DATABASE_URL"]),
    ]
    if with_003:
        accept = (THREE_REVISION, FOUR_REVISION) if with_004 else (THREE_REVISION,)
        if with_006:
            accept += SIX_REVISIONS
        results += run_checks_003(env, client, sql, token, accept_head=accept)
    if with_004:
        results += run_checks_004(env, client, sql, token, (FOUR_REVISION, *SIX_REVISIONS) if with_006 else (FOUR_REVISION,))
    if with_006:
        results += run_checks_006(env, client, sql, token)
    return results


def main(argv=None, env=None, client=None, sql=None) -> int:
    env = os.environ if env is None else env
    missing = [name for name in REQUIRED if not env.get(name)]
    if missing:
        print("FAIL: missing environment variables: " + ", ".join(missing))
        return 2
    if client is None:
        verify = env.get("SITE_VERIFY_TLS", "1") != "0"
        client = httpx.Client(base_url=env["SITE_URL"].rstrip("/"), timeout=TIMEOUT_SECONDS, verify=verify)
    results = run_checks(env, client, sql or PsycopgSql(), with_003=True, with_004=True, with_006=True)
    for result in results:
        detail = f" - {result.reason}" if result.reason else ""
        print(f"{result.status} {result.number}. {result.name}{detail}")
    failed = [r.number for r in results if r.status == "FAIL"]
    print("RESULT: FAIL (checks " + ", ".join(map(str, failed)) + ")" if failed else "RESULT: no failures (checks 7, 13 and 19 are manual; 18 is manual when no listed record exists; 23 is manual until a generate call has run; 28 is manual until a confirmation run has stored a page set)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
