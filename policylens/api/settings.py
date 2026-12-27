"""Everything that can differ between the laptop and a host, read from the environment.

Changing host should mean changing these values, never the code (006 R2).
"""

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from policylens.search.embeddings import KEY_NAME, ROOT


class SettingProblem(Exception):
    """A setting can't be used. The message names it, and never shows its value."""


@dataclass(frozen=True)
class Limits:
    """How much the app may be used (R12)."""

    per_minute: int = 5  # questions from one visitor
    per_day: int = 30  # questions from one visitor
    everyone_per_day: int = 300
    cost_per_day_usd: float = 0.25
    question_characters: int = 500
    at_once: int = 3  # answers being written


@dataclass(frozen=True)
class Settings:
    openai_key: str = field(default="", repr=False)  # never printed
    data: Path = ROOT / "data/app"
    host: str = "127.0.0.1"
    port: int = 8000
    allowed_origins: tuple[str, ...] = ("http://localhost:5173",)
    trusted_proxies: int = 0  # how many of the host's own servers pass a request on
    limits: Limits = Limits()


def read_settings(environment: Mapping[str, str] = os.environ) -> Settings:
    def number(name: str, default, kind: Callable = int, lowest: float = 1):
        text = environment.get(name, "").strip()
        if not text:
            return default
        try:
            value = kind(text)
        except ValueError:
            value = None
        # Written this way round so that "nan" is refused too.
        if value is None or not lowest <= value < float("inf"):
            raise SettingProblem(f"{name} must be a number, {lowest} or more")
        return value

    def text(name: str, default: str) -> str:
        return environment.get(name, "").strip() or default

    usual, limits = Settings(), Limits()
    origins = text("POLICYLENS_ALLOWED_ORIGINS", ",".join(usual.allowed_origins)).split(",")
    allowed = tuple(origin.strip().rstrip("/") for origin in origins if origin.strip())
    if "*" in allowed:
        raise SettingProblem("POLICYLENS_ALLOWED_ORIGINS must list each web address, not *")
    return Settings(
        openai_key=text(KEY_NAME, ""),
        data=Path(text("POLICYLENS_DATA", str(usual.data))),
        host=text("POLICYLENS_HOST", usual.host),
        port=number("PORT", usual.port),
        allowed_origins=allowed,
        trusted_proxies=number("POLICYLENS_TRUSTED_PROXIES", usual.trusted_proxies, lowest=0),
        limits=Limits(
            per_minute=number("POLICYLENS_VISITOR_PER_MINUTE", limits.per_minute),
            per_day=number("POLICYLENS_VISITOR_PER_DAY", limits.per_day),
            everyone_per_day=number("POLICYLENS_EVERYONE_PER_DAY", limits.everyone_per_day),
            cost_per_day_usd=number("POLICYLENS_COST_PER_DAY_USD", limits.cost_per_day_usd, float, lowest=0),
            question_characters=number("POLICYLENS_QUESTION_CHARACTERS", limits.question_characters),
            at_once=number("POLICYLENS_AT_ONCE", limits.at_once),
        ),
    )
