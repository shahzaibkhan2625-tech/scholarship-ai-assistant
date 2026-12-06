"""004 T542 (FR-DATA-1, decision R-4, SC-011): `normalize_country_value`.

Split on commas; each part to an ISO code; the single `scholarships.country` value only when exactly one code results;
group names stay raw and `conditional` (never expanded); an unrecognised part stays raw and `unknown`. No LLM."""

import pytest

from app.services.country import normalize_country_value


def test_one_country_gives_one_code_and_the_column_value():
    result = normalize_country_value("France")
    assert result.codes == ["FR"] and result.column == "FR"
    assert result.value_status == "inferred"  # from a listing
    assert result.groups == [] and result.groups_status is None


def test_two_countries_give_two_codes_and_a_null_column():
    result = normalize_country_value("Pakistan, UK")
    assert result.codes == ["PK", "GB"] and result.column is None


def test_usa_in_any_case_is_one_code_and_a_repeated_country_counts_once():
    assert normalize_country_value("usa").codes == ["US"] == normalize_country_value("USA").codes
    both = normalize_country_value("USA, usa")
    assert both.codes == ["US"] and both.column == "US"


def test_order_of_appearance_is_kept():
    assert normalize_country_value("USA, Pakistan").codes == ["US", "PK"]


def test_known_only_when_the_caller_says_it_was_grounded():
    assert normalize_country_value("France", grounded=True).value_status == "known"
    assert normalize_country_value("France", grounded=False).value_status == "inferred"
    assert normalize_country_value("France").value_status == "inferred"


@pytest.mark.parametrize("group", ["Commonwealth countries", "OIC Least Developed Countries", "Central Asia"])
def test_a_group_name_is_kept_raw_conditional_and_never_expanded(group):
    result = normalize_country_value(group)
    assert result.codes == [] and result.column is None
    assert result.groups == [group] and result.groups_status == "conditional"


def test_a_group_next_to_a_country_does_not_leak_into_the_codes():
    result = normalize_country_value("Pakistan, Commonwealth countries")
    assert result.codes == ["PK"] and result.column == "PK"
    assert result.groups == ["Commonwealth countries"] and result.groups_status == "conditional"


def test_an_unrecognised_part_is_kept_raw_and_unknown():
    result = normalize_country_value("Narnia")
    assert result.codes == [] and result.column is None
    assert result.groups == ["Narnia"] and result.groups_status == "unknown"


def test_a_group_status_is_conditional_when_any_part_is_a_group():
    result = normalize_country_value("Narnia, Central Asia")
    assert result.groups == ["Narnia", "Central Asia"] and result.groups_status == "conditional"


@pytest.mark.parametrize("raw", [None, "", "   ", ",", " , "])
def test_nothing_in_gives_nothing_out(raw):
    result = normalize_country_value(raw)
    assert result.codes == [] and result.column is None and result.groups == [] and result.groups_status is None
    assert result.is_empty


def test_a_list_input_is_treated_like_its_parts():
    assert normalize_country_value(["Pakistan", "UK"]).codes == ["PK", "GB"]


def test_the_function_does_not_touch_a_database_or_the_network():
    import ast
    import inspect

    import app.services.country as module

    imported = {n.module or "" for n in ast.walk(ast.parse(inspect.getsource(module))) if isinstance(n, ast.ImportFrom)}
    assert not any(name.startswith(("app.models", "app.data.repositories", "app.core.llm", "app.tools")) for name in imported)
