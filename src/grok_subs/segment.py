"""Turn word-level timestamps into well-formed subtitle cues."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from .models import Cue, Word

#: Sentence-ending punctuation (Latin, Arabic question mark, Urdu full stop, ellipsis).
HARD_BREAKS = (".", "?", "!", "؟", "۔", "…", "。", "！", "？")  # noqa: RUF001
#: Soft break characters (Latin and Arabic comma, semicolons).
SOFT_BREAKS = (",", "،", ";", "؛")
_TRAILING_WRAPPERS = "\"'”’»)]}"  # noqa: RUF001


@dataclass(frozen=True)
class SegmentOptions:
    """Tunable limits for cue construction."""

    max_chars: int = 42
    max_lines: int = 2
    max_duration: float = 7.0
    min_duration: float = 1.0
    pause: float = 0.6
    min_gap: float = 0.04
    label_speakers: bool = False


def _strip_wrappers(text: str) -> str:
    return text.rstrip(_TRAILING_WRAPPERS)


def ends_sentence(text: str) -> bool:
    """Return True if ``text`` ends with sentence-ending punctuation."""
    return _strip_wrappers(text).endswith(HARD_BREAKS)


def ends_clause(text: str) -> bool:
    """Return True if ``text`` ends with a comma-like punctuation mark."""
    return _strip_wrappers(text).endswith(SOFT_BREAKS)


def greedy_line_count(tokens: Sequence[str], max_chars: int) -> int:
    """Number of lines a greedy wrap of ``tokens`` needs (a long word gets its own line)."""
    lines = 1
    width = 0
    for token in tokens:
        needed = len(token) if width == 0 else width + 1 + len(token)
        if width and needed > max_chars:
            lines += 1
            width = len(token)
        else:
            width = needed
    return lines


def wrap_balanced(tokens: Sequence[str], max_chars: int, max_lines: int) -> list[str]:
    """Wrap ``tokens`` into at most ``max_lines`` visually balanced lines.

    Words are never split. The partition minimises the sum of squared line widths
    among partitions using the fewest lines possible, which keeps lines close in length.
    """
    if not tokens:
        return []
    lines_needed = min(greedy_line_count(tokens, max_chars), max_lines)
    count = len(tokens)
    prefix = [0]
    for token in tokens:
        prefix.append(prefix[-1] + len(token))

    def width(i: int, j: int) -> int:
        return prefix[j] - prefix[i] + (j - i - 1)

    inf = math.inf
    cost = [[inf] * (count + 1) for _ in range(lines_needed + 1)]
    back = [[0] * (count + 1) for _ in range(lines_needed + 1)]
    cost[0][0] = 0
    for k in range(1, lines_needed + 1):
        for j in range(k, count + 1):
            for i in range(k - 1, j):
                w = width(i, j)
                if w > max_chars and j - i > 1:
                    continue
                total = cost[k - 1][i] + w * w
                if total < cost[k][j]:
                    cost[k][j] = total
                    back[k][j] = i
    if cost[lines_needed][count] == inf:
        return [" ".join(tokens)]
    bounds: list[int] = []
    j = count
    for k in range(lines_needed, 0, -1):
        bounds.append(j)
        j = back[k][j]
    bounds.reverse()
    lines: list[str] = []
    start = 0
    for end in bounds:
        lines.append(" ".join(tokens[start:end]))
        start = end
    return lines


def _speaker_label(speaker: int) -> str:
    return f"[S{speaker + 1}]"


def segment_words(words: Sequence[Word], options: SegmentOptions | None = None) -> list[Cue]:
    """Group timed words into subtitle cues.

    A cue ends when the next word would overflow the line budget or max duration, when
    there is a pause of at least ``options.pause`` seconds, when the speaker changes, or
    after sentence-ending punctuation (and after a comma once a full line is filled).
    """
    opts = options or SegmentOptions()
    cues: list[Cue] = []
    group: list[Word] = []
    prev_speaker: int | None = None

    def flush() -> None:
        nonlocal prev_speaker
        if not group:
            return
        speaker = group[0].speaker
        tokens = [w.text for w in group]
        if opts.label_speakers and speaker is not None and speaker != prev_speaker:
            tokens.insert(0, _speaker_label(speaker))
        lines = wrap_balanced(tokens, opts.max_chars, opts.max_lines)
        cues.append(
            Cue(start=group[0].start, end=group[-1].end, text="\n".join(lines), speaker=speaker)
        )
        prev_speaker = speaker
        group.clear()

    for word in words:
        if not word.text.strip():
            continue
        if group:
            last = group[-1]
            tokens = [w.text for w in group] + [word.text]
            if opts.label_speakers and group[0].speaker is not None:
                tokens.insert(0, _speaker_label(group[0].speaker))
            overflow = greedy_line_count(tokens, opts.max_chars) > opts.max_lines
            too_long = word.end - group[0].start > opts.max_duration
            paused = word.start - last.end >= opts.pause
            changed = word.speaker != last.speaker
            if overflow or too_long or paused or changed:
                flush()
        group.append(word)
        text_len = sum(len(w.text) for w in group) + len(group) - 1
        if ends_sentence(word.text) or (ends_clause(word.text) and text_len >= opts.max_chars):
            flush()
    flush()
    return enforce_timing(cues, opts)


def enforce_timing(cues: list[Cue], options: SegmentOptions) -> list[Cue]:
    """Extend short cues and guarantee a minimum gap without overlaps."""
    result: list[Cue] = []
    for index, cue in enumerate(cues):
        end = max(cue.end, cue.start + options.min_duration)
        if index + 1 < len(cues):
            limit = cues[index + 1].start - options.min_gap
            end = min(end, limit)
        if end <= cue.start:
            end = cue.start + 0.001
        result.append(cue.model_copy(update={"end": round(end, 3)}))
    return result
