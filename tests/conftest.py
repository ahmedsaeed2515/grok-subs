"""Shared test helpers."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from grok_subs.models import Transcript, Word

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> dict[str, object]:
    """Load a synthetic STT response."""
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def words(*items: tuple[str, float, float]) -> list[Word]:
    """Build words from ``(text, start, end)`` tuples."""
    return [Word(text=t, start=s, end=e) for t, s, e in items]


@pytest.fixture(autouse=True)
def _no_real_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("XAI_API_KEY", raising=False)


@pytest.fixture
def arabic() -> Transcript:
    return Transcript.model_validate(load_fixture("synthetic_egyptian_arabic.json"))


@pytest.fixture
def english() -> Transcript:
    return Transcript.model_validate(load_fixture("synthetic_diarized_english.json"))
