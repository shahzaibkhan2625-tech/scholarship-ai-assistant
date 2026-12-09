"""006 B1: `app.core.llm_usage` imports only the standard library and `app.core.llm_gate`.

The source monitor is allowed to import it (tests/workflows/test_source_monitor_guardrails.py), so it must reach no
provider (`app.core.llm`, google.genai, langchain, agents) and no database (sqlalchemy, `app.data`)."""

import ast
import sys
from pathlib import Path

MODULE = Path(__file__).resolve().parents[2] / "app" / "core" / "llm_usage.py"
ALLOWED_APP_MODULES = {"app.core.llm_gate"}


def disallowed_imports(source: str) -> list[str]:
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            # a relative import keeps its leading dots, so it never matches an allowed name
            names = ["." * node.level + (node.module or "")]
        else:
            continue
        found += [n for n in names if n not in ALLOWED_APP_MODULES and n.split(".")[0] not in sys.stdlib_module_names]
    return found


def test_llm_usage_imports_only_the_standard_library_and_llm_gate():
    assert disallowed_imports(MODULE.read_text(encoding="utf-8")) == []


def test_checker_detects_planted_violations():
    for planted in (
        "import app.core.llm",
        "from app.core.llm import generate_text",
        "from app.core import llm",
        "from google import genai",
        "from google.genai import types",
        "import langchain_core",
        "from app.agents.discovery import agent",
        "import sqlalchemy",
        "from app.data.repositories import source_repo",
        "from . import llm",
    ):
        assert disallowed_imports(planted), planted
    assert disallowed_imports("import uuid\nfrom collections.abc import Iterator") == []
    assert disallowed_imports("from app.core.llm_gate import Priority") == []
