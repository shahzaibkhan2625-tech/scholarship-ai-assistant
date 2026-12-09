"""004 T527 (FR-VERIFY-1, ADR-0017 decision 5): `verified` has ONE writer.

A source scan of every module under `backend/app`: the scholarship enum member `VerificationStatus.VERIFIED` may be READ
(compared with `==`, `!=`, `in`, `is`) anywhere, but it may be WRITTEN (assigned, passed as a keyword argument such as
`verification_status=` or `.values(...)`, used as a conditional result, put in a collection) only inside
`scholarship_repo.promote_to_verified` or as an argument of a `ScholarshipSource(...)` provenance row. Every alias the file gives
the enum (`import ... as`, `X = VerificationStatus`) counts as the enum (T587, 2026-12-05). The migration and the tests are outside `backend/app` and may set it. The scan
also looks for the string forms (`"verified"` / `"VERIFIED"` assigned to a `verification_status`, and raw SQL that sets
it). The scanner is itself tested against synthetic bad sources so the guard cannot pass vacuously."""

import ast
import hashlib
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[2] / "app"
ALLOWED = {("data/repositories/scholarship_repo.py", "promote_to_verified")}
_ENUM = "VerificationStatus"


def _parents(tree: ast.AST) -> dict[int, ast.AST]:
    parents: dict[int, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[id(child)] = parent
    return parents


def _enclosing_function(parents: dict[int, ast.AST], node: ast.AST) -> str | None:
    current = parents.get(id(node))
    while current is not None:
        if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return current.name
        current = parents.get(id(current))
    return None


def _is_read(node: ast.AST, parents: dict[int, ast.AST]) -> bool:
    """A comparison operand (`x == M`, `x != M`, `x in (M, N)`, `x is M`) is a read."""
    parent = parents.get(id(node))
    while isinstance(parent, (ast.Tuple, ast.List, ast.Set)):
        parent = parents.get(id(parent))
    return isinstance(parent, ast.Compare)


def _enum_names(tree: ast.AST) -> set[str]:
    """Every name this file gives the enum: `VerificationStatus`, `from ... import VerificationStatus as X`, and `X = <alias>`."""
    names = {_ENUM}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            names.update(a.asname for a in node.names if a.name == _ENUM and a.asname)
    changed = True
    while changed:  # plain reassignments (`Foo = VerificationStatus`), to a fixed point
        changed = False
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Name) and node.value.id in names:
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id not in names:
                        names.add(target.id)
                        changed = True
    return names


def _names_the_enum(node: ast.AST, names: set[str]) -> bool:
    """`Alias`, or a module attribute such as `models.VerificationStatus` (a module imported under any name)."""
    return (isinstance(node, ast.Name) and node.id in names) or (isinstance(node, ast.Attribute) and node.attr in names)


def _in_provenance_row(node: ast.AST, parents: dict[int, ast.AST]) -> bool:
    """The nearest enclosing call is the `ScholarshipSource(...)` constructor: a provenance row, not a record's status."""
    current = parents.get(id(node))
    while current is not None:
        if isinstance(current, ast.Call):
            func = current.func
            return (isinstance(func, ast.Name) and func.id == "ScholarshipSource") or (
                isinstance(func, ast.Attribute) and func.attr == "ScholarshipSource"
            )
        current = parents.get(id(current))
    return False


def find_writes(source: str) -> list[tuple[int, str | None, str]]:
    """(line, enclosing function, what) for every WRITE of `VerificationStatus.VERIFIED` or of a string `verified`
    to a `verification_status`."""
    tree = ast.parse(source)
    parents = _parents(tree)
    aliases = _enum_names(tree)
    writes: list[tuple[int, str | None, str]] = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Attribute)
            and node.attr == "VERIFIED"
            and _names_the_enum(node.value, aliases)
            and not _is_read(node, parents)
            and not _in_provenance_row(node, parents)
        ):
            writes.append((node.lineno, _enclosing_function(parents, node), ast.unparse(node)))
        if isinstance(node, ast.keyword) and node.arg == "verification_status" and isinstance(node.value, ast.Constant):
            if str(node.value.value).lower() == "verified":
                writes.append((node.value.lineno, _enclosing_function(parents, node), "verification_status='verified'"))
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and str(node.value.value).lower() == "verified":
            for target in node.targets:
                if isinstance(target, ast.Attribute) and target.attr == "verification_status":
                    writes.append((node.lineno, _enclosing_function(parents, node), ".verification_status = 'verified'"))
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            text = " ".join(node.value.lower().split())
            if "verification_status" in text and ("= 'verified'" in text or '= "verified"' in text) and "where" not in text.split("verification_status")[0]:
                writes.append((node.lineno, _enclosing_function(parents, node), "raw SQL sets verification_status"))
    return writes


def _scan_app() -> list[str]:
    offenders = []
    for path in sorted(APP_DIR.rglob("*.py")):
        relative = path.relative_to(APP_DIR).as_posix()
        for line, function, what in find_writes(path.read_text(encoding="utf-8")):
            if (relative, function) not in ALLOWED:
                offenders.append(f"app/{relative}:{line} ({function or 'module level'}): {what}")
    return offenders


def test_no_module_other_than_promote_to_verified_writes_verified():
    assert _scan_app() == []


def test_the_allowed_writer_exists_and_does_write_verified():
    path = APP_DIR / "data" / "repositories" / "scholarship_repo.py"
    writes = find_writes(path.read_text(encoding="utf-8"))
    assert [w for w in writes if w[1] == "promote_to_verified"], "promote_to_verified must be the place that sets verified"


# -- the scanner against synthetic bad sources (it must not pass vacuously) -----------------------------------------------


def test_the_scanner_flags_an_attribute_assignment():
    source = "def f(row):\n    row.verification_status = VerificationStatus.VERIFIED\n"
    assert [w[2] for w in find_writes(source)] == ["VerificationStatus.VERIFIED"]


def test_the_scanner_flags_a_keyword_argument_and_a_values_call():
    source = (
        "def f(db):\n"
        "    Scholarship(verification_status=VerificationStatus.VERIFIED)\n"
        "    db.execute(update(Scholarship).values(verification_status=VerificationStatus.VERIFIED))\n"
    )
    assert len(find_writes(source)) == 2


def test_the_scanner_flags_a_conditional_result_and_a_collection():
    source = (
        "def f(flag):\n"
        "    x = VerificationStatus.VERIFIED if flag else VerificationStatus.UNVERIFIED\n"
        "    y = [VerificationStatus.VERIFIED]\n"
    )
    assert len(find_writes(source)) == 2


def test_the_scanner_flags_string_forms_and_raw_sql():
    source = (
        "def f(row, db):\n"
        "    row.verification_status = 'verified'\n"
        "    Scholarship(verification_status='VERIFIED')\n"
        "    db.execute(text(\"UPDATE scholarships SET verification_status = 'VERIFIED'\"))\n"
    )
    assert len(find_writes(source)) == 3


def test_the_scanner_allows_reads_in_comparisons():
    source = (
        "def f(row):\n"
        "    a = row.verification_status == VerificationStatus.VERIFIED\n"
        "    b = row.verification_status != VerificationStatus.VERIFIED\n"
        "    c = row.verification_status in (VerificationStatus.VERIFIED, VerificationStatus.LISTED)\n"
        "    return a, b, c\n"
    )
    assert find_writes(source) == []  # `in (A, B)` puts the member in a tuple that is a comparison operand: a read


def test_the_scanner_ignores_other_enums_that_share_the_member_name():
    source = "def f(row):\n    row.lifecycle_status = LifecycleStatus.VERIFIED\n"
    assert find_writes(source) == []


# -- T587: the enum under another name is the same enum (2026-12-05) -------------------------------------------------------


def test_an_alias_of_the_enum_is_flagged_like_the_enum_itself():
    source = (
        "from app.models.source import VerificationStatus as Foo\n"
        "def f(row):\n"
        "    row.verification_status = Foo.VERIFIED\n"
    )
    assert [w[2] for w in find_writes(source)] == ["Foo.VERIFIED"]


def test_an_aliased_module_import_is_flagged():
    source = (
        "import app.models.scholarship as m\n"
        "from app.models import source as src\n"
        "def f(row):\n"
        "    row.verification_status = m.VerificationStatus.VERIFIED\n"
        "    row.x = src.VerificationStatus.VERIFIED\n"
    )
    assert len(find_writes(source)) == 2


def test_a_plain_reassignment_alias_is_flagged():
    source = "Foo = VerificationStatus\ndef f(row):\n    row.verification_status = Foo.VERIFIED\n"
    assert len(find_writes(source)) == 1


def test_an_alias_in_a_comparison_is_still_a_read():
    source = (
        "from app.models.source import VerificationStatus as Foo\n"
        "def f(row):\n"
        "    return row.verification_status == Foo.VERIFIED or row.verification_status in (Foo.VERIFIED, Foo.LISTED)\n"
    )
    assert find_writes(source) == []


def test_a_write_inside_a_provenance_row_constructor_is_allowed_even_through_an_alias():
    source = (
        "from app.models.source import VerificationStatus as Foo\n"
        "def f(session, confirmed):\n"
        "    session.add(ScholarshipSource(url='x', verification_status=Foo.VERIFIED if confirmed else Foo.UNVERIFIED))\n"
        "    session.add(ScholarshipSource(verification_status=VerificationStatus.VERIFIED))\n"
        "    session.add(models.ScholarshipSource(verification_status=VerificationStatus.VERIFIED))\n"
    )
    assert find_writes(source) == []


def test_the_same_write_inside_a_record_constructor_or_any_other_call_is_flagged():
    source = (
        "from app.models.source import VerificationStatus as Foo\n"
        "def f(session):\n"
        "    session.add(Scholarship(verification_status=Foo.VERIFIED))\n"
        "    other(verification_status=Foo.VERIFIED)\n"
        "    ScholarshipSource(x=Scholarship(verification_status=Foo.VERIFIED))\n"
    )
    assert len(find_writes(source)) == 3


def test_a_provenance_constructor_elsewhere_in_the_file_does_not_excuse_a_plain_write():
    source = (
        "def f(row, session):\n"
        "    session.add(ScholarshipSource(verification_status=VerificationStatus.UNVERIFIED))\n"
        "    row.verification_status = VerificationStatus.VERIFIED\n"
    )
    assert len(find_writes(source)) == 1


# -- 006 T651 (FR-PAGES-5): the page-set modules are inside the scan, and the conflict policy is unchanged -----------------

PAGE_SET_MODULES = (
    "tools/find_sibling_pages.py",
    "data/repositories/record_page_repo.py",
    "services/record_confirmation.py",
    "services/fact_grounding.py",
)
CONFLICT_RESOLUTION_SHA256 = "d2c3e8de60a1631a763c762af3b47acbb4b9143bb81d228b8a5cd87ac7bcde8a"  # of the LF file


def test_the_page_set_modules_are_scanned_and_none_of_them_writes_verified():
    scanned = {p.relative_to(APP_DIR).as_posix() for p in APP_DIR.rglob("*.py")}
    for relative in PAGE_SET_MODULES:
        assert relative in scanned, relative
        assert find_writes((APP_DIR / relative).read_text(encoding="utf-8")) == [], relative


def test_the_conflict_resolution_policy_is_unchanged():
    content = (APP_DIR / "services" / "conflict_resolution.py").read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == CONFLICT_RESOLUTION_SHA256
