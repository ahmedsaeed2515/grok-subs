"""Data models shared across grok-subs."""

from __future__ import annotations

from pydantic import BaseModel, Field


class Word(BaseModel):
    """A single transcribed word with timing in seconds."""

    text: str
    start: float
    end: float
    speaker: int | None = None


class Transcript(BaseModel):
    """Response of the speech-to-text endpoint."""

    text: str = ""
    language: str = ""
    duration: float = 0.0
    words: list[Word] = Field(default_factory=list[Word])


class Cue(BaseModel):
    """A subtitle cue. ``text`` may contain newlines (one per displayed line)."""

    start: float
    end: float
    text: str
    speaker: int | None = None
