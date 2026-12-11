from __future__ import annotations

import re
from typing import Any

import pytest

from grok_subs import translate as tr
from grok_subs.errors import TranslationError
from grok_subs.models import Cue
from grok_subs.rtl import RLM

CUES = [Cue(start=i * 2.0, end=i * 2.0 + 1.5, text=f"line {i}") for i in range(5)]


def echo_backend(prefix: str = "T") -> tr.Backend:
    """A backend that 'translates' by prefixing each requested (non-context) cue."""

    def call(_system: str, user: str) -> tr.TranslationBatch:
        items = [
            tr.TranslatedCue(index=int(m.group(1)), text=f"{prefix} {m.group(2)}")
            for m in re.finditer(r"^(\d+): (.*)$", user, re.MULTILINE)
        ]
        return tr.TranslationBatch(cues=items)

    return call


def test_timings_identical_and_text_translated() -> None:
    out = tr.translate_cues(CUES, "en", backend=echo_backend())
    assert [(c.start, c.end) for c in out] == [(c.start, c.end) for c in CUES]
    assert [c.text for c in out] == [f"T line {i}" for i in range(5)]


def test_batches_and_context() -> None:
    prompts: list[str] = []
    inner = echo_backend()

    def spy(system: str, user: str) -> tr.TranslationBatch:
        prompts.append(user)
        return inner(system, user)

    seen: list[tuple[int, int]] = []
    tr.translate_cues(
        CUES, "en", backend=spy, batch_size=2, on_progress=lambda a, b: seen.append((a, b))
    )
    assert len(prompts) == 3
    assert "CONTEXT (next) 2: line 2" in prompts[0]
    assert "CONTEXT (previous) 1: line 1" in prompts[1]
    assert seen[-1] == (5, 5)


def test_retry_once_on_mismatch_then_ok() -> None:
    calls = {"n": 0}
    good = echo_backend()

    def flaky(system: str, user: str) -> tr.TranslationBatch:
        calls["n"] += 1
        if calls["n"] == 1:
            return tr.TranslationBatch(cues=[tr.TranslatedCue(index=0, text="only one")])
        return good(system, user)

    out = tr.translate_cues(CUES, "en", backend=flaky)
    assert calls["n"] == 2
    assert len(out) == 5


def test_fails_loudly_after_second_mismatch() -> None:
    def bad(_s: str, _u: str) -> tr.TranslationBatch:
        return tr.TranslationBatch(cues=[])

    with pytest.raises(TranslationError, match="do not match"):
        tr.translate_cues(CUES, "en", backend=bad)


def test_empty_translation_rejected() -> None:
    def empty(_s: str, user: str) -> tr.TranslationBatch:
        idx = [int(m) for m in re.findall(r"^(\d+):", user, re.MULTILINE)]
        return tr.TranslationBatch(cues=[tr.TranslatedCue(index=i, text="  ") for i in idx])

    with pytest.raises(TranslationError, match="empty"):
        tr.translate_cues(CUES, "en", backend=empty)


def test_rewrap_respects_limits_without_retiming() -> None:
    cue = Cue(start=0, end=2, text="x")
    long = " ".join(["word"] * 20)

    def one(_s: str, _u: str) -> tr.TranslationBatch:
        return tr.TranslationBatch(cues=[tr.TranslatedCue(index=0, text=long)])

    out = tr.translate_cues([cue], "en", backend=one, max_chars=20, max_lines=2)[0]
    assert (out.start, out.end) == (0, 2)
    assert all(len(line) <= 20 for line in out.text.split("\n"))


def test_arabic_target_gets_rtl_fix_and_can_be_disabled() -> None:
    fixed = tr.translate_cues(CUES, "ar-EG", backend=echo_backend())
    assert all(c.text.startswith(RLM) for c in fixed)
    raw = tr.translate_cues(CUES, "ar-EG", backend=echo_backend(), rtl_fix=False)
    assert not any(RLM in c.text for c in raw)
    assert not any(RLM in c.text for c in tr.translate_cues(CUES, "en", backend=echo_backend()))


def test_rlm_stripped_from_source_prompt() -> None:
    cues = [Cue(start=0, end=1, text=f"{RLM}مرحبا\n{RLM}بك")]
    prompt = tr.build_user_prompt(cues, 0, 1)
    assert RLM not in prompt
    assert "0: مرحبا بك" in prompt


def test_prompts_and_names() -> None:
    assert "Egyptian Arabic" in tr.system_prompt("ar-EG", "natural")
    assert "literally" in tr.system_prompt("en", "literal")
    assert tr.language_name("xx") == "xx"
    assert tr.language_name("EN") == "English"


def test_cost_estimate_positive() -> None:
    assert tr.estimate_translate_cost(CUES) > 0


def test_default_backend_uses_sdk_structured_output(monkeypatch: pytest.MonkeyPatch) -> None:
    import xai_sdk

    calls: dict[str, Any] = {}

    class FakeChat:
        def append(self, message: Any) -> None:
            calls["appended"] = message

        def parse(self, shape: type[tr.TranslationBatch]) -> tuple[None, tr.TranslationBatch]:
            calls["shape"] = shape
            return None, tr.TranslationBatch(cues=[tr.TranslatedCue(index=0, text="ok")])

    class FakeChatApi:
        def create(self, **kwargs: Any) -> FakeChat:
            calls["create"] = kwargs
            return FakeChat()

    class FakeClient:
        chat = FakeChatApi()

    monkeypatch.setattr(xai_sdk, "Client", FakeClient)
    result = tr.default_backend("grok-4.7")("sys", "usr")
    assert result.cues[0].text == "ok"
    assert calls["create"]["model"] == "grok-4.7"
    assert calls["shape"] is tr.TranslationBatch
