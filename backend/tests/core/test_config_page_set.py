"""006 T631 (FR-PAGES-2, decision P-3 / N-8): `CONFIRM_MAX_PAGES`, the cap of a record's page set, counting the intro.
Also the start-up configuration line that names it."""

import logging

import pytest
from pydantic import ValidationError

from app.core.config import Settings, settings


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://app:pw@localhost/db")  # allow-secret
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-0123456789abcdef-0123456789")  # allow-secret
    monkeypatch.delenv("CONFIRM_MAX_PAGES", raising=False)
    return monkeypatch


def _settings() -> Settings:
    return Settings(_env_file=None)


def test_the_default_is_five_pages_counting_the_intro(env):
    assert _settings().confirm_max_pages == 5


@pytest.mark.parametrize("value", [1, 3, 10])
def test_values_from_one_to_ten_are_accepted(env, value):
    env.setenv("CONFIRM_MAX_PAGES", str(value))  # 1 means the intro only, which is the behaviour before 006
    assert _settings().confirm_max_pages == value


@pytest.mark.parametrize("value", ["0", "11", "-1", "many"])
def test_values_outside_the_bounds_are_a_start_up_error(env, value):
    env.setenv("CONFIRM_MAX_PAGES", value)
    with pytest.raises(ValidationError):
        _settings()


def test_the_start_up_configuration_line_names_the_cap(monkeypatch, caplog):
    from app.scheduling import scheduler as sched_mod

    monkeypatch.setattr(sched_mod, "_source_overrides", lambda: [])
    monkeypatch.setattr(settings, "confirm_max_pages", 4)
    with caplog.at_level(logging.INFO):
        sched_mod._log_configuration(360)
    [record] = [r for r in caplog.records if r.getMessage() == "scheduler configuration"]
    assert record.confirm_max_pages == 4
