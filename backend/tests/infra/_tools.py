"""Shared helper for tests that need a tool the local machine may not have (bash, shellcheck, pwsh).

Locally a missing tool skips the test with a clear reason. In CI the workflow sets `REQUIRE_INFRA_TOOLS=1`, and with
that variable set a missing tool is a test FAILURE, so a deploy-script check can never skip silently in CI."""

import os
import shutil

import pytest


def require_infra_tools() -> bool:
    return os.environ.get("REQUIRE_INFRA_TOOLS") == "1"


def require_tool(name: str) -> str:
    """Path of `name` on PATH. Missing: fail when `REQUIRE_INFRA_TOOLS=1`, otherwise skip with the reason."""
    path = shutil.which(name)
    if path:
        return path
    if require_infra_tools():
        pytest.fail(f"{name} is required (REQUIRE_INFRA_TOOLS=1) but was not found on PATH")
    pytest.skip(f"{name} is not installed on this machine; CI (REQUIRE_INFRA_TOOLS=1) never skips this test")
