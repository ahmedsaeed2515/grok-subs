"""Regenerate the sample subtitles offline. No network access or API key is used.

Usage: ``uv run python examples/sample-output/generate.py``
"""

from __future__ import annotations

import json
from pathlib import Path

from grok_subs.formats import to_srt
from grok_subs.models import Transcript
from grok_subs.rtl import fix_cues
from grok_subs.segment import segment_words
from grok_subs.translate import TranslatedCue, TranslationBatch, translate_cues

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).parent

# Hand-written English text, one entry per cue, standing in for the translation backend.
ENGLISH = [
    "Hey Ahmed, how are you today?",
    "I'm good, thank God.",
    "Come on, let's go",
    "to the market and buy a few things,\nthen head home and have lunch together",
]


def stand_in_backend(_system: str, user: str) -> TranslationBatch:
    """Return the hand-written English lines instead of calling a model."""
    count = sum(1 for line in user.splitlines() if line.split(":")[0].isdigit())
    return TranslationBatch(cues=[TranslatedCue(index=i, text=ENGLISH[i]) for i in range(count)])


def main() -> None:
    """Write sample.ar.srt and sample.en.srt next to this script."""
    fixture = ROOT / "tests" / "fixtures" / "synthetic_egyptian_arabic.json"
    transcript = Transcript.model_validate(json.loads(fixture.read_text(encoding="utf-8")))
    cues = segment_words(transcript.words)
    arabic = fix_cues(cues, "ar-EG")
    english = translate_cues(cues, "en", backend=stand_in_backend)
    (OUT / "sample.ar.srt").write_text(to_srt(arabic), encoding="utf-8", newline="\n")
    (OUT / "sample.en.srt").write_text(to_srt(english), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
