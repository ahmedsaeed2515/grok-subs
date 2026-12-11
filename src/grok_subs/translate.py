"""Translate subtitle cues with Grok while keeping every timestamp untouched."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Literal

from pydantic import BaseModel

from .errors import TranslationError
from .models import Cue
from .rtl import fix_cues, strip_rtl_marks
from .segment import greedy_line_count, wrap_balanced

TRANSLATE_MODEL = "grok-4.7"
#: grok-4.7 pricing in USD per million tokens (prompts under 200k tokens).
CHAT_INPUT_PRICE_PER_M = 2.00
CHAT_OUTPUT_PRICE_PER_M = 6.00
CHAT_PRICING_DOCS_URL = "https://docs.grok.com/developers/models"
BATCH_SIZE = 40
CONTEXT_CUES = 2
#: Rough characters-per-token ratio used only for cost estimates.
_CHARS_PER_TOKEN = 3.0

Style = Literal["natural", "literal"]

LANGUAGE_NAMES = {
    "ar": "Arabic",
    "ar-eg": "Egyptian Arabic (colloquial, as spoken in Egypt)",
    "ar-sa": "Saudi Arabic",
    "ar-ae": "Emirati Arabic",
    "en": "English",
    "fr": "French",
    "de": "German",
    "es": "Spanish",
    "pt": "Portuguese",
    "ru": "Russian",
    "tr": "Turkish",
    "zh": "Chinese",
    "ja": "Japanese",
    "ko": "Korean",
    "hi": "Hindi",
    "ur": "Urdu",
    "fa": "Persian",
    "it": "Italian",
}


class TranslatedCue(BaseModel):
    """One translated cue in the structured response."""

    index: int
    text: str


class TranslationBatch(BaseModel):
    """Structured output schema: the translated cues, one per input index."""

    cues: list[TranslatedCue]


#: A backend takes ``(system_prompt, user_prompt)`` and returns the parsed batch.
Backend = Callable[[str, str], TranslationBatch]


def language_name(code: str) -> str:
    """Human-readable language name for a code, falling back to the code itself."""
    return LANGUAGE_NAMES.get(code.lower().replace("_", "-"), code)


def system_prompt(target: str, style: Style) -> str:
    """Build the system prompt for translating subtitles into ``target``."""
    tone = (
        "Translate naturally, the way a native speaker would say it on screen."
        if style == "natural"
        else "Translate as literally as possible while staying grammatical."
    )
    return (
        f"You are a professional subtitle translator. Translate into {language_name(target)}. "
        f"{tone} Keep each cue self-contained and concise. Preserve speaker labels like [S1] "
        "exactly. Do not merge, split, add or drop cues. Return every cue index exactly once. "
        "Cues marked CONTEXT are for reference only and must not be translated or returned."
    )


def build_user_prompt(
    cues: Sequence[Cue], start: int, end: int, context: int = CONTEXT_CUES
) -> str:
    """Build the numbered prompt for ``cues[start:end]`` with neighbouring context cues."""

    def flat(cue: Cue) -> str:
        return strip_rtl_marks(cue.text).replace("\n", " ").strip()

    lines: list[str] = []
    for i in range(max(0, start - context), start):
        lines.append(f"CONTEXT (previous) {i}: {flat(cues[i])}")
    for i in range(start, end):
        lines.append(f"{i}: {flat(cues[i])}")
    for i in range(end, min(len(cues), end + context)):
        lines.append(f"CONTEXT (next) {i}: {flat(cues[i])}")
    return "Translate the numbered cues.\n" + "\n".join(lines)


def validate_batch(batch: TranslationBatch, expected: Sequence[int]) -> dict[int, str]:
    """Check that ``batch`` covers exactly ``expected`` indices and return index -> text."""
    got = [c.index for c in batch.cues]
    if sorted(got) != sorted(expected):
        raise TranslationError(
            f"Model returned indices {sorted(got)[:5]}... that do not match "
            f"the {len(expected)} requested cues."
        )
    result = {c.index: c.text.strip() for c in batch.cues}
    empty = [i for i in expected if not result[i]]
    if empty:
        raise TranslationError(f"Model returned empty translations for cues {empty[:5]}.")
    return result


def rewrap(text: str, max_chars: int, max_lines: int) -> str:
    """Re-wrap translated text into balanced lines without ever changing timing."""
    tokens = text.split()
    lines_needed = max(max_lines, greedy_line_count(tokens, max_chars))
    return "\n".join(wrap_balanced(tokens, max_chars, lines_needed))


def default_backend(model: str) -> Backend:
    """Backend using the official ``xai-sdk`` with structured outputs."""
    from xai_sdk import Client  # pyright: ignore[reportMissingTypeStubs]
    from xai_sdk.chat import system, user  # pyright: ignore[reportMissingTypeStubs]

    client = Client()

    def call(system_text: str, user_text: str) -> TranslationBatch:
        chat = client.chat.create(model=model, messages=[system(system_text)])
        chat.append(user(user_text))
        _, parsed = chat.parse(TranslationBatch)
        return parsed

    return call


def translate_cues(
    cues: Sequence[Cue],
    target: str,
    *,
    model: str = TRANSLATE_MODEL,
    style: Style = "natural",
    max_chars: int = 42,
    max_lines: int = 2,
    batch_size: int = BATCH_SIZE,
    rtl_fix: bool = True,
    backend: Backend | None = None,
    on_progress: Callable[[int, int], None] | None = None,
) -> list[Cue]:
    """Translate ``cues`` into ``target``; start/end times are copied unchanged.

    Each batch is retried once when the structured output does not align 1:1 with the
    request; a second failure raises :class:`TranslationError`.
    """
    call = backend or default_backend(model)
    system_text = system_prompt(target, style)
    translated: list[Cue] = []
    for start in range(0, len(cues), batch_size):
        end = min(start + batch_size, len(cues))
        expected = list(range(start, end))
        prompt = build_user_prompt(cues, start, end)
        try:
            texts = validate_batch(call(system_text, prompt), expected)
        except TranslationError:
            texts = validate_batch(call(system_text, prompt), expected)
        for i in expected:
            source = cues[i]
            translated.append(
                source.model_copy(update={"text": rewrap(texts[i], max_chars, max_lines)})
            )
        if on_progress:
            on_progress(end, len(cues))
    return fix_cues(translated, target, rtl_fix)


def estimate_translate_cost(cues: Sequence[Cue]) -> float:
    """Rough USD estimate for translating ``cues`` (output is assumed ~ input size)."""
    chars = sum(len(c.text) for c in cues)
    tokens = chars / _CHARS_PER_TOKEN + 150 * (len(cues) // BATCH_SIZE + 1)
    return tokens / 1e6 * (CHAT_INPUT_PRICE_PER_M + CHAT_OUTPUT_PRICE_PER_M)
