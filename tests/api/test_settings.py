"""006 T1: settings come from the environment, so a new host needs no code change."""

from pathlib import Path

import pytest

from policylens.api.settings import Limits, SettingProblem, Settings, read_settings

KEY = "sk-made-up-1234567890"


def test_nothing_set_gives_the_values_in_the_spec():
    settings = read_settings({})
    assert settings == Settings()
    assert settings.limits == Limits(5, 30, 300, 0.25, 500, 3)
    assert (settings.host, settings.port, settings.trusted_proxies) == ("127.0.0.1", 8000, 0)


def test_every_setting_can_be_changed():
    settings = read_settings({
        "OPENAI_API_KEY": KEY, "POLICYLENS_DATA": "/somewhere", "POLICYLENS_HOST": "0.0.0.0", "PORT": "9000",
        "POLICYLENS_ALLOWED_ORIGINS": "https://one.example/, https://two.example", "POLICYLENS_TRUSTED_PROXIES": "1",
        "POLICYLENS_VISITOR_PER_MINUTE": "6", "POLICYLENS_VISITOR_PER_DAY": "31", "POLICYLENS_EVERYONE_PER_DAY": "301",
        "POLICYLENS_COST_PER_DAY_USD": "0.5", "POLICYLENS_QUESTION_CHARACTERS": "501", "POLICYLENS_AT_ONCE": "4",
    })  # fmt: skip
    assert settings == Settings(
        KEY, Path("/somewhere"), "0.0.0.0", 9000, ("https://one.example", "https://two.example"), 1,
        Limits(6, 31, 301, 0.5, 501, 4),
    )  # fmt: skip


@pytest.mark.parametrize("name", ["PORT", "POLICYLENS_AT_ONCE", "POLICYLENS_COST_PER_DAY_USD", "POLICYLENS_TRUSTED_PROXIES"])
@pytest.mark.parametrize("value", ["many", "-1", "nan", "inf"])
def test_a_bad_number_is_named_and_refused(name, value):
    with pytest.raises(SettingProblem, match=name):
        read_settings({name: value})


def test_every_website_at_once_is_refused():
    with pytest.raises(SettingProblem, match="ALLOWED_ORIGINS"):
        read_settings({"POLICYLENS_ALLOWED_ORIGINS": "*"})


def test_the_key_is_never_printed():
    assert KEY not in repr(read_settings({"OPENAI_API_KEY": KEY}))
