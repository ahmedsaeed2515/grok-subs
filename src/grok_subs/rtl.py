"""Display helpers for right-to-left languages."""

from __future__ import annotations

from .models import Cue

RLM = "‏"
_RTL_LANGUAGES = frozenset({"ar", "fa", "he", "iw", "ur", "ps", "sd", "ug", "yi", "ckb", "dv"})


def is_rtl_language(language: str | None) -> bool:
    """Return True if the BCP-47 ``language`` code is written right to left."""
    if not language:
        return False
    base = language.replace("_", "-").split("-")[0].lower()
    return base in _RTL_LANGUAGES


def apply_rtl_fix(text: str) -> str:
    """Prefix every non-empty line with U+200F so punctuation renders correctly."""
    lines = [line if not line or line.startswith(RLM) else RLM + line for line in text.split("\n")]
    return "\n".join(lines)


def strip_rtl_marks(text: str) -> str:
    """Remove U+200F marks, e.g. before sending text to a translator."""
    return text.replace(RLM, "")


def fix_cues(cues: list[Cue], language: str | None, enabled: bool = True) -> list[Cue]:
    """Apply the RTL fix to ``cues`` when ``language`` is RTL and ``enabled``."""
    if not enabled or not is_rtl_language(language):
        return cues
    return [cue.model_copy(update={"text": apply_rtl_fix(cue.text)}) for cue in cues]
