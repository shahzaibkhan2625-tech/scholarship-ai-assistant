"""004 T518 (plan Technical Context, research R-09, R-12): settings of the official-page confirmation step.

Every setting is optional with a safe default, so `Settings()` loads with none of them set; invalid values are
rejected. The model input limit is the number of page characters the extractor sees: a longer page is recorded as
truncated and can never promote a record (audit P4-EL-3)."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings

NAMES = (
    "CONFIRM_BATCH",
    "CONFIRM_BACKOFF_BASE_MINUTES",
    "CONFIRM_BACKOFF_CAP_MINUTES",
    "EMBED_BATCH_MAX",
    "CONFIRM_MODEL_INPUT_CHARS",
)


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://app:pw@localhost/db")  # allow-secret
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-0123456789abcdef-0123456789")  # allow-secret
    for name in NAMES:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def _settings() -> Settings:
    return Settings(_env_file=None)


def test_defaults_load_with_none_of_the_new_variables_set(env):
    s = _settings()
    assert s.confirm_batch == 10
    assert s.confirm_backoff_base_minutes == 60
    assert s.confirm_backoff_cap_minutes == 1440
    assert s.embed_batch_max == 100
    assert s.confirm_model_input_chars == 20000  # what the extractor sees today (`page_text[:20000]`)


def test_the_variables_are_read_from_the_environment(env):
    env.setenv("CONFIRM_BATCH", "3")
    env.setenv("CONFIRM_BACKOFF_BASE_MINUTES", "30")
    env.setenv("CONFIRM_BACKOFF_CAP_MINUTES", "600")
    env.setenv("EMBED_BATCH_MAX", "50")
    env.setenv("CONFIRM_MODEL_INPUT_CHARS", "8000")
    s = _settings()
    assert (s.confirm_batch, s.confirm_backoff_base_minutes, s.confirm_backoff_cap_minutes) == (3, 30, 600)
    assert (s.embed_batch_max, s.confirm_model_input_chars) == (50, 8000)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("CONFIRM_BATCH", "0"),
        ("CONFIRM_BATCH", "-1"),
        ("CONFIRM_BATCH", "ten"),
        ("CONFIRM_BACKOFF_BASE_MINUTES", "0"),
        ("CONFIRM_BACKOFF_CAP_MINUTES", "0"),
        ("EMBED_BATCH_MAX", "0"),
        ("CONFIRM_MODEL_INPUT_CHARS", "999"),
        ("CONFIRM_MODEL_INPUT_CHARS", "-5"),
    ],
)
def test_invalid_values_are_rejected(env, name, value):
    env.setenv(name, value)
    with pytest.raises(ValidationError):
        _settings()


def test_the_back_off_cap_may_not_be_below_the_base(env):
    env.setenv("CONFIRM_BACKOFF_BASE_MINUTES", "120")
    env.setenv("CONFIRM_BACKOFF_CAP_MINUTES", "60")
    with pytest.raises(ValidationError):
        _settings()
