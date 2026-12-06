"""004 T486-T488 (R-3, SC-015): `scripts/deploy/vm_deploy.sh` is tested with stubbed commands only.

Nothing here touches a VM, a container engine, a database or the network: `git`, `sudo`, `podman`, `podman-compose`,
`curl` and `psql` are stub scripts that come first on PATH and record what they were asked to do. The tests prove

- `--dry-run` prints the ten numbered steps and executes none of them;
- every step, failing in turn, stops the run: no later step's command runs, FAIL is printed for that step and the
  rollback instructions are printed;
- the script text is safe: `set -euo pipefail`, no `down -v`, no `--build`, no secret on a command line or echoed.

Tests that need `bash` or `shellcheck` skip with a reason locally and FAIL in CI (`REQUIRE_INFRA_TOOLS=1`)."""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.infra._tools import require_tool

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = REPO_ROOT / "scripts" / "deploy" / "vm_deploy.sh"
STUB_SOURCE = Path(__file__).resolve().parent / "stubs" / "stub.sh"
STEPS = 10
SECRET = "S3cr3tP4ssw0rd-do-not-print"  # allow-secret: fake fixture value; the tests assert it is never printed
OWNER_URL = (
    f"postgresql://neondb_owner:{SECRET}@ep-test-123.eu-central-1.aws.neon.tech/neondb"
    "?sslmode=require&channel_binding=require"
)
GOOD_PSQL = (
    " rolcanlogin | rolsuper | rolcreatedb | rolcreaterole | rolbypassrls\n"
    "--------------+---------+-------------+---------------+--------------\n"
    " t            | f       | f           | f             | f\n(1 row)\n\n"
    " can_create_in_public\n----------------------\n f\n(1 row)\n"
)
BAD_PSQL = GOOD_PSQL.replace(" t            | f       | f", " t            | t       | f")
STUBBED = ("git", "podman", "podman-compose", "sudo", "curl", "psql")

# (step number, regex over a recorded command line) - which step a command belongs to
MARKERS = [
    (1, r"^git (fetch|switch|pull|branch|log)"),
    (2, r"^podman (images|tag) "),
    (3, r"^podman run .*pre-004 .*alembic current"),
    (4, r"^podman-compose .* build backend"),
    (5, r"^podman run .*:latest .*alembic upgrade head"),
    (6, r"^podman run .*:latest .*alembic (current|heads)"),
    (7, r"^psql "),
    (8, r"^(podman (stop|rm) |podman-compose .* up -d)"),
    (9, r"^curl "),
    (10, r"^podman logs "),
]


def _bash() -> str:
    return require_tool("bash")


class World:
    def __init__(self, tmp_path: Path):
        self.root = tmp_path
        self.stubs = tmp_path / "stubs"
        self.stubs.mkdir()
        for name in STUBBED:
            target = self.stubs / name
            shutil.copyfile(STUB_SOURCE, target)
            target.chmod(0o755)
        self.repo = tmp_path / "repo"
        (self.repo / "backend" / "scripts" / "db").mkdir(parents=True)
        (self.repo / ".env").write_text("SOME=value\n", encoding="utf-8")
        (self.repo / "docker-compose.podman.yml").write_text("services: {}\n", encoding="utf-8")
        (self.repo / "backend" / "scripts" / "db" / "create_app_role.sql").write_text("SELECT 1;\n", encoding="utf-8")
        self.log = tmp_path / "stub.log"

    def env(self, **extra) -> dict:
        env = dict(os.environ)
        env.update(
            PATH=str(self.stubs) + os.pathsep + env.get("PATH", ""),
            STUB_LOG=self.log.as_posix(),
            REPO_DIR=self.repo.as_posix(),
            COMPOSE_BIN=(self.stubs / "podman-compose").as_posix(),
            PYTHON_BIN=Path(sys.executable).as_posix(),
            HEALTH_SLEEP="0",
            HEALTH_TRIES="2",
            STUB_NEW_HEAD="c0ffee004004",
            STUB_PSQL_OUT=GOOD_PSQL,
            OWNER_DATABASE_URL=OWNER_URL,
        )
        env.update(extra)
        return env

    def run(self, *args, **extra_env) -> subprocess.CompletedProcess:
        env = self.env(**extra_env)
        if extra_env.get("OWNER_DATABASE_URL") == "":
            env.pop("OWNER_DATABASE_URL")
        return subprocess.run(
            [_bash(), SCRIPT.as_posix(), *args], cwd=self.repo, env=env, capture_output=True, text=True, timeout=120
        )

    @property
    def commands(self) -> list[str]:
        if not self.log.exists():
            return []
        return [ln for ln in self.log.read_text(encoding="utf-8").splitlines() if not ln.startswith("env ")]

    @property
    def raw_log(self) -> str:
        return self.log.read_text(encoding="utf-8") if self.log.exists() else ""


@pytest.fixture
def world(tmp_path):
    _bash()
    return World(tmp_path)


def _step_lines(stdout: str) -> list[str]:
    return [ln for ln in stdout.splitlines() if re.match(r"^\[\d+/%d\] " % STEPS, ln)]


# -- dry run ---------------------------------------------------------------------------------------------------------------


def test_dry_run_prints_the_ten_steps_and_executes_none_of_them(world):
    result = world.run("--dry-run", OWNER_DATABASE_URL="")
    assert result.returncode == 0, result.stdout + result.stderr
    numbers = [int(re.match(r"^\[(\d+)/", ln).group(1)) for ln in _step_lines(result.stdout)]
    assert numbers == list(range(1, STEPS + 1))
    assert "DRY RUN" in result.stdout
    for fragment in ("alembic upgrade head", "build backend", "create_app_role.sql", "up -d", "/health", "scheduler configuration"):
        assert fragment in result.stdout, fragment
    assert world.raw_log == ""  # no stub was executed


def test_dry_run_masks_secrets_even_when_the_url_is_in_the_environment(world):
    result = world.run("--dry-run")  # OWNER_DATABASE_URL is set here
    assert result.returncode == 0
    assert SECRET not in result.stdout + result.stderr
    assert "ep-test-123" not in result.stdout + result.stderr
    assert world.raw_log == ""


# -- a full run ------------------------------------------------------------------------------------------------------------


def test_a_full_run_passes_ten_steps_in_order_and_migrates_then_recreates_back_to_back(world):
    result = world.run()
    assert result.returncode == 0, result.stdout + result.stderr
    lines = _step_lines(result.stdout)
    assert [bool(re.search(r"\bPASS\b", ln)) for ln in lines] == [True] * STEPS and len(lines) == STEPS

    positions = {}
    for number, pattern in MARKERS:
        found = [i for i, cmd in enumerate(world.commands) if re.search(pattern, cmd)]
        assert found, f"no command recorded for step {number}"
        positions[number] = (found[0], found[-1])
    for number in range(1, STEPS):
        assert positions[number][0] <= positions[number + 1][0], f"step {number + 1} started before step {number}"

    migrate = next(i for i, cmd in enumerate(world.commands) if "alembic upgrade head" in cmd)
    recreate = next(i for i, cmd in enumerate(world.commands) if re.search(r"podman-compose .* up -d", cmd))
    between = world.commands[migrate + 1 : recreate]
    assert not any(re.search(r"build|git |pull", cmd) for cmd in between), between  # nothing slow in between

    assert (world.repo / ".env.pre-004").read_text(encoding="utf-8") == "SOME=value\n"
    assert any("podman tag" in cmd and "pre-004" in cmd for cmd in world.commands)
    assert "env MIGRATION_DATABASE_URL set=yes" in world.raw_log  # the throwaway container sees it
    assert "PGPASSWORD set=yes" in world.raw_log  # the role script's psql gets the parts, not the URL
    assert "PGHOST=ep-test-123.eu-central-1.aws.neon.tech" in world.raw_log
    assert SECRET not in result.stdout + result.stderr + world.raw_log


def test_the_script_runs_from_stdin_like_the_deploy_ps1_pipe_does(world):
    # `ssh host "bash -s"` feeds the script on stdin: a command that read stdin would swallow the rest of it.
    script_text = SCRIPT.read_text(encoding="utf-8")
    result = subprocess.run(
        [_bash(), "-s"], input=script_text, cwd=world.repo, env=world.env(), capture_output=True, text=True, timeout=120
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert len(_step_lines(result.stdout)) == STEPS and result.stdout.count("PASS") >= STEPS


def test_a_dry_run_from_a_windows_powershell_pipe_ignores_the_trailing_crlf(world):
    # Windows PowerShell appends "\r\n" after the last line it pipes to ssh; bash -s must not run that stray "\r" as a command.
    piped = SCRIPT.read_bytes() + b"\r\n"
    result = subprocess.run(
        [_bash(), "-s", "--", "--dry-run"], input=piped, cwd=world.repo, env=world.env(), capture_output=True, timeout=120
    )
    assert result.returncode == 0, result.stdout.decode(errors="replace") + result.stderr.decode(errors="replace")
    assert b"$'\\r'" not in result.stderr
    assert b"DRY RUN: nothing was executed." in result.stdout


def test_a_full_run_from_a_windows_powershell_pipe_passes_and_exits_zero(world):
    # exactly what deploy.ps1 sends: the export line, the script, then the CRLF that PowerShell adds
    piped = b"export OWNER_DATABASE_URL='" + OWNER_URL.encode() + b"'\n" + SCRIPT.read_bytes() + b"\r\n"
    env = world.env()
    env.pop("OWNER_DATABASE_URL")  # it must come from the export line
    result = subprocess.run([_bash(), "-s"], input=piped, cwd=world.repo, env=env, capture_output=True, timeout=120)
    stdout, stderr = result.stdout.decode(errors="replace"), result.stderr.decode(errors="replace")
    assert result.returncode == 0, stdout + stderr
    lines = _step_lines(stdout)
    assert len(lines) == STEPS and [bool(re.search(r"\bPASS\b", ln)) for ln in lines] == [True] * STEPS
    assert b"$'\\r'" not in result.stderr
    assert SECRET not in stdout + stderr + world.raw_log


def test_the_script_ends_with_an_explicit_exit():
    last = [line for line in SCRIPT.read_text(encoding="utf-8").splitlines() if line.strip()][-1]
    assert last == 'main "$@" </dev/null; exit $?'
    assert b"\r" not in SCRIPT.read_bytes()  # LF line endings: a stray CR in the file would break the same way


def test_a_missing_owner_url_stops_before_any_command_runs(world):
    result = world.run(OWNER_DATABASE_URL="")
    assert result.returncode != 0
    assert "OWNER_DATABASE_URL" in result.stdout + result.stderr
    assert world.raw_log == ""


# -- stop at the first failure ---------------------------------------------------------------------------------------------

FAILURES = [
    (1, {"STUB_FAIL": r"^git pull"}),
    (2, {"STUB_FAIL": r"^podman tag "}),
    (3, {"STUB_OLD_HEAD": "deadbeef0000"}),  # the live database is not at the expected 003 head
    (4, {"STUB_FAIL": r"^podman-compose .* build backend"}),
    (5, {"STUB_FAIL": r"alembic upgrade head"}),
    (6, {"STUB_CURRENT_NEW": "not-the-head"}),  # `alembic current` does not equal `alembic heads`
    (7, {"STUB_FAIL": r"^psql "}),
    (7, {"STUB_PSQL_OUT": BAD_PSQL}),  # the printed role flags changed
    (8, {"STUB_FAIL": r"^podman rm scholarship-ai-assistant_backend_1"}),
    (9, {"STUB_FAIL": r"^curl "}),
    (10, {"STUB_LOGS_OUT": "INFO starting up"}),  # no `scheduler configuration` line
    (10, {"STUB_LOGS_OUT": "INFO scheduler configuration\nWARNING database credentials have owner-level rights"}),
]


@pytest.mark.parametrize(("step", "env"), FAILURES, ids=[f"step{s}-{list(e)[0]}" for s, e in FAILURES])
def test_a_failing_step_stops_the_run_and_prints_the_rollback(world, step, env):
    result = world.run(**env)
    output = result.stdout + result.stderr
    assert result.returncode != 0, output

    lines = _step_lines(result.stdout)
    assert re.search(r"\bFAIL\b", lines[-1]) and lines[-1].startswith(f"[{step}/{STEPS}]"), lines
    assert len(lines) == step  # no later step printed anything

    for number, pattern in MARKERS:
        if number > step:
            ran = [cmd for cmd in world.commands if re.search(pattern, cmd)]
            assert not ran, f"step {number} command ran after step {step} failed: {ran}"

    assert "ROLLBACK" in output
    for fragment in (".env.pre-004", ":pre-004", "alembic downgrade -1", "podman-compose", "up -d"):
        assert fragment in output, fragment
    assert SECRET not in output + world.raw_log


# -- the script text -------------------------------------------------------------------------------------------------------


def _text() -> str:
    return SCRIPT.read_text(encoding="utf-8")


def test_the_script_starts_with_strict_mode():
    code = [ln for ln in _text().splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    assert code[0] == "set -euo pipefail"
    assert _text().startswith("#!/usr/bin/env bash")


def test_the_script_never_runs_down_v_or_build_after_the_build_step():
    text = _text()
    assert not re.search(r"\bdown\s+-v\b", text), "`down -v` would delete the volumes (runbook section 10)"
    assert "--build" not in text, "the recreate step must not rebuild (runbook section 10 step 3)"
    assert "docker compose" not in text and "podman-compose down" not in text


def test_the_script_never_echoes_or_passes_a_secret_on_a_command_line():
    text = _text()
    assert not re.search(r"(echo|printf|cat)\b[^\n]*\$\{?(OWNER_DATABASE_URL|MIGRATION_DATABASE_URL|PGPASSWORD)", text)
    assert not re.search(r"psql\b[^\n]*\$\{?(OWNER_DATABASE_URL|MIGRATION_DATABASE_URL)", text)
    assert not re.search(r"-e\s+MIGRATION_DATABASE_URL=", text)  # `-e NAME` only, never `-e NAME=value`


def test_the_script_passes_bash_n():
    result = subprocess.run([_bash(), "-n", SCRIPT.as_posix()], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_the_script_passes_shellcheck():
    shellcheck = require_tool("shellcheck")
    result = subprocess.run([shellcheck, SCRIPT.as_posix()], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
