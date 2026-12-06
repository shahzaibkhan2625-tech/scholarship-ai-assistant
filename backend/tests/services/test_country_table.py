"""004 T541 (FR-DATA-1, decision R-4): the ISO 3166-1 alpha-2 table with aliases and `lookup_alias`.

Pure data and one lookup: importable by other features (005 alias matching) without any storage code."""

import pytest

from app.data.reference import countries


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        ("Pakistan", "PK"), ("Afghanistan", "AF"), ("Azerbaijan", "AZ"), ("China", "CN"), ("France", "FR"),
        ("Hungary", "HU"), ("Bangladesh", "BD"), ("USA", "US"), ("usa", "US"), ("UK", "GB"), ("Sri Lanka", "LK"),
    ],
)
def test_every_value_seen_in_the_2026_12_04_production_check_has_a_code(raw, code):
    assert countries.lookup_alias(raw) == code


def test_matching_is_case_insensitive_and_ignores_surrounding_spaces():
    assert countries.lookup_alias("  pAkIsTaN ") == "PK"
    assert countries.lookup_alias("\tSri   Lanka\n") == "LK"  # inner whitespace collapses too


def test_usa_and_usa_lowercase_are_one_code_and_uk_is_gb():
    assert countries.lookup_alias("usa") == countries.lookup_alias("USA") == countries.lookup_alias("United States") == "US"
    assert countries.lookup_alias("UK") == countries.lookup_alias("United Kingdom") == "GB"


def test_a_two_letter_code_and_common_aliases_resolve():
    assert countries.lookup_alias("de") == "DE"
    assert countries.lookup_alias("Germany") == "DE"
    assert countries.lookup_alias("Turkey") == countries.lookup_alias("Türkiye") == "TR"
    assert countries.lookup_alias("UAE") == "AE"


@pytest.mark.parametrize("raw", ["", "   ", None, "Commonwealth countries", "OIC Least Developed Countries", "Central Asia", "Atlantis", "xx"])
def test_groups_and_unknown_names_are_not_countries(raw):
    assert countries.lookup_alias(raw) is None


def test_the_table_is_complete_unique_and_well_formed():
    table = countries.COUNTRIES
    assert 240 <= len(table) <= 260
    assert all(len(code) == 2 and code.isupper() for code in table)
    assert all(name.strip() for name in table.values())
    assert countries.is_country_code("PK") and not countries.is_country_code("ZZ")


def test_every_alias_points_at_a_real_code():
    assert all(code in countries.COUNTRIES for code in countries.ALIASES.values())


def test_the_module_has_no_storage_dependency():
    import ast
    import inspect

    tree = ast.parse(inspect.getsource(countries))
    imported = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {
        a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names
    }
    assert not any(name.startswith(("app.models", "app.data.repositories", "sqlalchemy")) for name in imported)
