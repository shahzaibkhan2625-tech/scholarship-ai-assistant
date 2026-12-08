"""006 T600 (FR-TOKEN-4, SC-006): the optional price settings of the cost view.

Prices are configuration, never constants in code. With neither price set the view reports tokens only."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://app:pw@localhost/db")  # allow-secret
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-0123456789abcdef-0123456789")  # allow-secret
    for name in ("LLM_PRICE_INPUT_PER_MTOK", "LLM_PRICE_OUTPUT_PER_MTOK", "LLM_PRICE_CURRENCY"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def _settings() -> Settings:
    return Settings(_env_file=None)


def test_nothing_set_means_no_prices_and_usd_label(env):
    s = _settings()
    assert s.llm_price_input_per_mtok is None and s.llm_price_output_per_mtok is None
    assert s.llm_price_currency == "USD"
    assert s.llm_prices_configured is False


def test_both_prices_set_means_configured(env):
    env.setenv("LLM_PRICE_INPUT_PER_MTOK", "0.30")
    env.setenv("LLM_PRICE_OUTPUT_PER_MTOK", "2.50")
    s = _settings()
    assert s.llm_prices_configured is True
    assert str(s.llm_price_input_per_mtok) == "0.30" and str(s.llm_price_output_per_mtok) == "2.50"


def test_only_one_price_is_not_enough_to_compute_a_cost(env):
    env.setenv("LLM_PRICE_INPUT_PER_MTOK", "0.30")
    assert _settings().llm_prices_configured is False


def test_zero_is_a_valid_price(env):
    env.setenv("LLM_PRICE_INPUT_PER_MTOK", "0")
    env.setenv("LLM_PRICE_OUTPUT_PER_MTOK", "0")
    assert _settings().llm_prices_configured is True


@pytest.mark.parametrize("name", ["LLM_PRICE_INPUT_PER_MTOK", "LLM_PRICE_OUTPUT_PER_MTOK"])
def test_a_negative_price_is_a_start_up_error(env, name):
    env.setenv(name, "-1")
    with pytest.raises(ValidationError):
        _settings()


def test_currency_is_a_free_label(env):
    env.setenv("LLM_PRICE_CURRENCY", "EUR")
    assert _settings().llm_price_currency == "EUR"
