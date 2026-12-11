"""Typed errors raised by grok-subs."""

from __future__ import annotations


class GrokSubsError(Exception):
    """Base class for all expected, user-facing errors."""


class InputError(GrokSubsError):
    """The input file, URL or option values are invalid."""


class MissingApiKeyError(GrokSubsError):
    """``XAI_API_KEY`` is not set."""

    def __init__(self) -> None:
        super().__init__("XAI_API_KEY is not set. Export your xAI API key and try again.")


class ApiError(GrokSubsError):
    """The xAI API returned an error response."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


class TranslationError(GrokSubsError):
    """Translation output could not be aligned with the input cues."""


class SubtitleParseError(GrokSubsError):
    """A subtitle file could not be parsed."""
