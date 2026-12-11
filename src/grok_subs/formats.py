"""Subtitle writers (SRT, VTT, JSON, TXT) and an SRT/VTT parser."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from pathlib import Path

from .errors import SubtitleParseError
from .models import Cue, Transcript

SUPPORTED_FORMATS = ("srt", "vtt", "json", "txt")


def format_timestamp(seconds: float, sep: str = ",") -> str:
    """Format seconds as ``HH:MM:SS,mmm`` (SRT) or ``HH:MM:SS.mmm`` (VTT, ``sep='.'``)."""
    total_ms = round(max(seconds, 0.0) * 1000)
    hours, rest = divmod(total_ms, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    secs, millis = divmod(rest, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}{sep}{millis:03d}"


def parse_timestamp(value: str) -> float:
    """Parse ``[HH:]MM:SS(,|.)mmm`` into seconds."""
    match = re.fullmatch(r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})", value.strip())
    if not match:
        raise SubtitleParseError(f"Invalid timestamp: {value!r}")
    hours, minutes, secs, frac = match.groups()
    millis = int(frac.ljust(3, "0"))
    return int(hours or 0) * 3600 + int(minutes) * 60 + int(secs) + millis / 1000


def to_srt(cues: Sequence[Cue]) -> str:
    """Render cues as SRT."""
    blocks = [
        f"{i}\n{format_timestamp(c.start)} --> {format_timestamp(c.end)}\n{c.text}"
        for i, c in enumerate(cues, start=1)
    ]
    return "\n\n".join(blocks) + "\n" if blocks else ""


def to_vtt(cues: Sequence[Cue]) -> str:
    """Render cues as WebVTT."""
    blocks = [
        f"{format_timestamp(c.start, '.')} --> {format_timestamp(c.end, '.')}\n{c.text}"
        for c in cues
    ]
    return "WEBVTT\n\n" + "\n\n".join(blocks) + "\n" if blocks else "WEBVTT\n"


def to_txt(cues: Sequence[Cue]) -> str:
    """Render cues as plain text, one cue per paragraph line."""
    return "".join(c.text.replace("\n", " ") + "\n" for c in cues)


def to_json(transcript: Transcript, cues: Sequence[Cue]) -> str:
    """Render the transcript and cues as pretty-printed JSON."""
    payload = {
        "language": transcript.language,
        "duration": transcript.duration,
        "text": transcript.text,
        "cues": [c.model_dump(exclude_none=True) for c in cues],
        "words": [w.model_dump(exclude_none=True) for w in transcript.words],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def render(fmt: str, transcript: Transcript, cues: Sequence[Cue]) -> str:
    """Render ``cues`` in the named format."""
    if fmt == "srt":
        return to_srt(cues)
    if fmt == "vtt":
        return to_vtt(cues)
    if fmt == "txt":
        return to_txt(cues)
    if fmt == "json":
        return to_json(transcript, cues)
    raise ValueError(f"Unsupported format: {fmt}")


def parse_subtitles(content: str) -> list[Cue]:
    """Parse SRT or WebVTT text into cues."""
    text = content.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
    cues: list[Cue] = []
    for block in re.split(r"\n{2,}", text.strip()):
        lines = block.split("\n")
        arrow = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if arrow is None:
            continue
        left, _, right = lines[arrow].partition("-->")
        start = parse_timestamp(left)
        end = parse_timestamp(right.strip().split()[0])
        body = "\n".join(lines[arrow + 1 :])
        cues.append(Cue(start=start, end=end, text=body))
    if not cues:
        raise SubtitleParseError("No cues found. Is this an SRT or VTT file?")
    return cues


def read_subtitles(path: Path) -> list[Cue]:
    """Read and parse an SRT/VTT file."""
    return parse_subtitles(path.read_text(encoding="utf-8"))
