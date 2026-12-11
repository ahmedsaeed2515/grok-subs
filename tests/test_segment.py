from __future__ import annotations

import itertools

from grok_subs.models import Transcript, Word
from grok_subs.segment import (
    SegmentOptions,
    ends_clause,
    ends_sentence,
    greedy_line_count,
    segment_words,
    wrap_balanced,
)

from .conftest import words


def test_sentence_end_breaks_cue() -> None:
    ws = words(("Hello", 0, 0.4), ("world.", 0.5, 0.9), ("Next", 1.0, 1.4), ("one", 1.5, 1.9))
    cues = segment_words(ws)
    assert [c.text for c in cues] == ["Hello world.", "Next one"]


def test_pause_breaks_cue() -> None:
    ws = words(("a", 0, 0.3), ("b", 0.4, 0.7), ("c", 1.5, 1.8))
    assert [c.text for c in segment_words(ws)] == ["a b", "c"]


def test_max_duration_breaks_cue() -> None:
    ws = [Word(text=f"w{i}", start=i * 1.0, end=i * 1.0 + 0.9) for i in range(12)]
    cues = segment_words(ws, SegmentOptions(max_duration=3.0, pause=5.0))
    assert len(cues) > 1
    assert all(c.end - c.start <= 3.0 + 1.0 for c in cues)


def test_never_splits_long_word() -> None:
    long = "x" * 80
    cues = segment_words(words(("hi", 0, 0.3), (long, 0.4, 1.0), ("bye", 1.1, 1.4)))
    assert any(long in c.text.split() for c in cues)
    assert all(w == long or len(w) < 80 for c in cues for w in c.text.split())


def test_line_budget_respected() -> None:
    ws = [Word(text="word", start=i * 0.3, end=i * 0.3 + 0.25) for i in range(30)]
    for cue in segment_words(ws, SegmentOptions(max_chars=20, max_lines=2)):
        lines = cue.text.split("\n")
        assert len(lines) <= 2
        assert all(len(line) <= 20 for line in lines)


def test_balanced_two_lines() -> None:
    tokens = ["one", "two", "three", "four", "five", "six"]
    lines = wrap_balanced(tokens, 42, 2)
    assert lines == ["one two three four five six"]
    lines = wrap_balanced(tokens, 16, 2)
    assert lines == ["one two three", "four five six"]


def test_wrap_empty_and_fallback() -> None:
    assert wrap_balanced([], 10, 2) == []
    assert wrap_balanced(["a" * 30], 10, 2) == ["a" * 30]


def test_greedy_line_count() -> None:
    assert greedy_line_count(["aaa", "bbb"], 7) == 1
    assert greedy_line_count(["aaa", "bbb"], 5) == 2


def test_punctuation_helpers() -> None:
    assert ends_sentence("سلام؟")
    assert ends_sentence('he said."')
    assert not ends_sentence("hello,")
    assert ends_clause("أحمد،")
    assert not ends_clause("plain")


def test_comma_is_soft_break_only_after_full_line() -> None:
    short = words(("hi,", 0, 0.3), ("there", 0.4, 0.7))
    assert len(segment_words(short)) == 1
    ws = words(("a" * 30 + ",", 0, 0.5), ("b" * 5, 0.6, 1.0))
    assert len(segment_words(ws, SegmentOptions(max_chars=30))) == 2


def test_min_duration_extends_without_overlap_and_keeps_gap() -> None:
    ws = words(("Hi.", 0, 0.2), ("There", 0.5, 0.9))
    cues = segment_words(ws)
    assert cues[0].end == round(cues[1].start - 0.04, 3)
    assert cues[1].end - cues[1].start >= 1.0


def test_overlapping_source_never_negative() -> None:
    ws = words(("A.", 0, 1.0), ("B", 0.5, 1.5))
    cues = segment_words(ws)
    assert cues[0].end > cues[0].start


def test_blank_words_skipped() -> None:
    ws = words(("a", 0, 0.2), (" ", 0.3, 0.4), ("b", 0.5, 0.7))
    assert segment_words(ws)[0].text == "a b"


def test_speaker_change_breaks_and_labels(english: Transcript) -> None:
    cues = segment_words(english.words, SegmentOptions(label_speakers=True))
    assert cues[0].text.startswith("[S1]")
    assert any(c.text.startswith("[S2]") for c in cues)
    assert all(c.speaker is not None for c in cues)
    for prev, cur in itertools.pairwise(cues):
        assert cur.start >= prev.end


def test_no_labels_by_default(english: Transcript) -> None:
    assert not any("[S" in c.text for c in segment_words(english.words))


def test_arabic_fixture(arabic: Transcript) -> None:
    cues = segment_words(arabic.words)
    assert len(cues) >= 3
    assert cues[0].text.replace("\n", " ").endswith("النهارده؟") or "؟" in "".join(
        c.text for c in cues
    )
    assert all(len(line) <= 42 for c in cues for line in c.text.split("\n"))
    joined = " ".join(c.text.replace("\n", " ") for c in cues)
    assert joined == arabic.text
    for prev, cur in itertools.pairwise(cues):
        assert cur.start - prev.end >= 0.04 - 1e-9
