from __future__ import annotations

from grok_subs.models import Cue
from grok_subs.rtl import RLM, apply_rtl_fix, fix_cues, is_rtl_language, strip_rtl_marks


def test_is_rtl_language() -> None:
    assert is_rtl_language("ar-EG")
    assert is_rtl_language("ar")
    assert is_rtl_language("fa")
    assert not is_rtl_language("en")
    assert not is_rtl_language(None)


def test_apply_is_per_line_and_idempotent() -> None:
    once = apply_rtl_fix("سلام\nعالم")
    assert once == f"{RLM}سلام\n{RLM}عالم"
    assert apply_rtl_fix(once) == once
    assert strip_rtl_marks(once) == "سلام\nعالم"


def test_fix_cues_only_for_rtl_and_when_enabled() -> None:
    cues = [Cue(start=0, end=1, text="مرحبا")]
    assert fix_cues(cues, "ar-EG")[0].text.startswith(RLM)
    assert fix_cues(cues, "ar-EG", enabled=False) is cues
    english = [Cue(start=0, end=1, text="hi")]
    assert fix_cues(english, "en") is english
