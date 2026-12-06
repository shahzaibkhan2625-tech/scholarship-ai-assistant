"""004 T489 (R-3, SC-015): `scripts/deploy/deploy.ps1` is checked statically, plus a PowerShell parse and a dry run.

The owner's machine runs this script. The static checks prove how it treats secrets: each is read with
`Read-Host -MaskInput` on a line of its own, only the length of the owner URL is ever shown, nothing secret is on the
`ssh` command line (secrets travel on stdin), `post_deploy_check.py` gets them as process environment variables and the
variables are cleared at the end. The parse check and the dry run need `pwsh`; they skip with a reason locally and
FAIL in CI (`REQUIRE_INFRA_TOOLS=1`)."""

import os
import re
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from tests.infra._tools import require_tool

REPO_ROOT = Path(__file__).resolve().parents[3]
PS1 = REPO_ROOT / "scripts" / "deploy" / "deploy.ps1"
VM_SCRIPT = REPO_ROOT / "scripts" / "deploy" / "vm_deploy.sh"
SECRET_VARS = ("ownerUrl", "appUrl", "operatorToken", "checkPassword", "checkEmail")


def _text() -> str:
    return PS1.read_text(encoding="utf-8")


def _code_lines() -> list[str]:
    text = re.sub(r"<#.*?#>", "", _text(), flags=re.DOTALL)  # the comment-based help is documentation, not code
    return [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]


def test_every_secret_prompt_is_a_masked_read_host_on_its_own_line():
    prompts = [ln for ln in _code_lines() if "Read-Host" in ln]
    assert len(prompts) >= len(SECRET_VARS), prompts
    for line in prompts:
        assert "-MaskInput" in line, f"a prompt is not masked: {line.strip()}"
        # on its own line: a single statement, so a multi-line paste can never run it together with the next line
        assert ";" not in line and "|" not in line and "`" not in line, line.strip()
        assert re.match(r"^\s*\$\w+\s*=\s*Read-Host\b", line), line.strip()


def test_every_secret_prompt_is_checked_for_empty_input_before_ssh():
    """Production event 2026-12-07: two masked prompts received empty input, all ten VM steps passed, then the post-deploy check
    failed on missing variables. An empty answer must stop the run BEFORE ssh is called, and never print the value."""
    code = "\n".join(_code_lines())
    first_send = code.index("($exportLine + $vmScript) | ssh")
    for name in ("ownerUrl", "appUrl", "operatorToken", "checkEmail", "checkPassword"):
        needle = f"IsNullOrWhiteSpace(${name})"
        assert needle in code, f"no empty-input check for ${name}"
        assert code.index(needle) < first_send, f"the check for ${name} comes after ssh is called"
    for line in code.splitlines():
        if "IsNullOrWhiteSpace" in line:
            assert "nothing was run" in code[code.index(line) : code.index(line) + 400]  # the refusal says so
    assert code.count("throw ") >= 5  # one refusal per prompt


def test_only_the_length_of_the_owner_url_is_ever_shown():
    shown = [ln for ln in _code_lines() if re.search(r"\b(Write-Host|Write-Output|Write-Verbose|Write-Debug|Write-Warning|Write-Information)\b", ln)]
    for line in shown:
        for var in SECRET_VARS:
            for match in re.finditer(r"\$%s\b(\.\w+)?" % var, line):
                assert match.group(1) == ".Length", f"{match.group(0)} is shown: {line.strip()}"
    assert any("$ownerUrl.Length" in ln for ln in shown), "the length of the owner URL should be shown"
    assert not re.search(r"\$(ownerUrl|appUrl|operatorToken|checkPassword)\s*(\||>)", _text())  # never piped to a file/printer


def test_secrets_travel_on_ssh_stdin_never_on_the_ssh_command_line():
    ssh_lines = [ln for ln in _code_lines() if re.search(r"\bssh\b", ln) and not ln.lstrip().startswith("param")]
    assert ssh_lines, "the script must call ssh"
    for line in ssh_lines:
        for var in SECRET_VARS:
            assert f"${var}" not in line, f"{var} is on an ssh command line: {line.strip()}"
    text = _text()
    assert re.search(r"\|\s*ssh\b", text), "the export lines and vm_deploy.sh must be piped to ssh"
    assert "bash -s" in text
    assert "export OWNER_DATABASE_URL=" in text
    assert "vm_deploy.sh" in text


def test_post_deploy_checks_get_their_secrets_as_environment_variables_and_are_cleared_afterwards():
    text = _text()
    assert "post_deploy_check.py" in text
    for name in ("SITE_URL", "OPERATOR_TOKEN", "CHECK_ACCOUNT_EMAIL", "CHECK_ACCOUNT_PASSWORD", "APP_DATABASE_URL", "OWNER_DATABASE_URL"):
        assert re.search(r"\$env:%s\s*=" % name, text), f"{name} is not set for the check"
        assert re.search(r"Remove-Item\s+Env:%s\b" % name, text) or re.search(r"Env:\\?%s" % name, text), f"{name} is not cleared"
    for var in SECRET_VARS:
        assert re.search(r"Remove-Variable\b[^\n]*\b%s\b" % var, text), f"${var} is not cleared"
    assert "finally" in text.lower()


def test_the_script_declares_its_parameters_and_a_dry_run_switch():
    text = _text()
    assert re.search(r"\[CmdletBinding\(\)\]", text)
    assert re.search(r"\[Parameter\(Mandatory\)\]\s*\[string\]\$SshTarget", text)
    assert re.search(r"\[switch\]\$DryRun", text)
    assert "--dry-run" in text


def test_the_script_never_contains_a_destructive_or_rebuild_command():
    text = _text()
    assert not re.search(r"\bdown\s+-v\b", text) and "--build" not in text


def test_deploy_ps1_parses_in_powershell():
    pwsh = require_tool("pwsh")
    code = "$errors = $null; [void][System.Management.Automation.Language.Parser]::ParseFile($env:PS1_UNDER_TEST, [ref]$null, [ref]$errors); if ($errors) { $errors | ForEach-Object { $_.Message }; exit 1 }"
    result = subprocess.run(
        [pwsh, "-NoProfile", "-NonInteractive", "-Command", code],
        env={**os.environ, "PS1_UNDER_TEST": str(PS1)}, capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_a_dry_run_sends_the_vm_script_over_ssh_stdin_with_no_secret_and_no_prompt(tmp_path):
    pwsh = require_tool("pwsh")
    bash = require_tool("bash")
    # a fake `ssh` that records its arguments and its stdin
    fake = tmp_path / "bin"
    fake.mkdir()
    ssh = fake / "ssh"
    ssh.write_text(
        '#!/usr/bin/env bash\nprintf "%s\\n" "$@" > "$SSH_ARGS_FILE"\ncat > "$SSH_STDIN_FILE"\nexit 0\n', encoding="utf-8"
    )
    ssh.chmod(ssh.stat().st_mode | stat.S_IXUSR)
    # on Windows PowerShell only resolves `ssh.cmd` (PATHEXT), never an extension-less script: shadow the real ssh there too
    (fake / "ssh.cmd").write_text('@echo off\r\nbash "%~dp0ssh" %*\r\n', encoding="utf-8")
    env = dict(os.environ)
    env.update(
        PATH=str(fake) + os.pathsep + env.get("PATH", ""),
        SSH_ARGS_FILE=(tmp_path / "args.txt").as_posix(),
        SSH_STDIN_FILE=(tmp_path / "stdin.txt").as_posix(),
    )
    result = subprocess.run(
        [pwsh, "-NoProfile", "-NonInteractive", "-File", PS1.as_posix(), "-SshTarget", "opc@vm.example.test", "-DryRun"],
        env=env, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    args = (tmp_path / "args.txt").read_text(encoding="utf-8")
    sent = (tmp_path / "stdin.txt").read_text(encoding="utf-8")
    assert "opc@vm.example.test" in args and "bash -s" in args and "--dry-run" in args
    assert "export OWNER_DATABASE_URL=" not in sent  # a dry run asks for no secret and exports none
    assert sent.rstrip().endswith(VM_SCRIPT.read_text(encoding="utf-8").rstrip()) or "set -euo pipefail" in sent
    assert "set -euo pipefail" in sent and "main \"$@\"" in sent
    assert "postgres" not in args
