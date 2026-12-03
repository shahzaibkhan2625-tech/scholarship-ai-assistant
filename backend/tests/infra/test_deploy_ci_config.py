"""004 T492 (R-3): the CI workflow lints the deploy scripts and can never skip those checks silently.

Parses `.github/workflows/ci.yml` as YAML only. The deploy-script tests skip with a reason on a machine without bash,
shellcheck or pwsh, but in CI `REQUIRE_INFRA_TOOLS=1` turns a missing tool into a failure, and the workflow installs
shellcheck and PowerShell when the runner image does not have them (it is not assumed that it does)."""

from pathlib import Path

import yaml

CI_PATH = Path(__file__).resolve().parents[3] / ".github" / "workflows" / "ci.yml"


def _job() -> dict:
    return yaml.safe_load(CI_PATH.read_text(encoding="utf-8"))["jobs"]["backend-tests"]


def _steps() -> list[dict]:
    return _job()["steps"]


def _index(name_part: str) -> int:
    for i, step in enumerate(_steps()):
        if name_part.lower() in str(step.get("name", "")).lower():
            return i
    raise AssertionError(f"no CI step whose name contains {name_part!r}")


def test_ci_requires_the_infra_tools_so_a_missing_tool_fails_instead_of_skipping():
    assert str(_job()["env"].get("REQUIRE_INFRA_TOOLS")) == "1"


def test_ci_installs_shellcheck_and_powershell_when_the_runner_lacks_them():
    step = _steps()[_index("shellcheck and powershell")]
    script = step["run"]
    assert "command -v shellcheck" in script and "apt-get install -y shellcheck" in script
    assert "command -v pwsh" in script and "powershell" in script.lower() and "packages-microsoft-prod" in script
    assert "shellcheck --version" in script and "pwsh --version" in script  # a missing tool is obvious in the log


def test_ci_lints_the_deploy_scripts_before_the_test_run():
    lint = _steps()[_index("lint the deploy scripts")]["run"]
    assert "shellcheck scripts/deploy/vm_deploy.sh" in lint
    assert "bash -n scripts/deploy/vm_deploy.sh" in lint
    parse = _steps()[_index("parse deploy.ps1")]["run"]
    assert "ParseFile" in parse and "scripts/deploy/deploy.ps1" in parse
    assert _index("shellcheck and powershell") < _index("lint the deploy scripts") < _index("Run tests")
    assert _index("parse deploy.ps1") < _index("Run tests")
