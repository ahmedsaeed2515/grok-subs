from __future__ import annotations

import json

import pytest

from grok_subs.errors import SubtitleParseError
from grok_subs.formats import (
    format_timestamp,
    parse_subtitles,
    parse_timestamp,
    read_subtitles,
    render,
    to_json,
    to_srt,
    to_txt,
    to_vtt,
)
from grok_subs.models import Cue, Transcript

CUES = [Cue(start=1.5, end=3.25, text="Hello\nworld"), Cue(start=62.345, end=65, text="Bye")]


def test_timestamp_formats() -> None:
    assert format_timestamp(62.345) == "00:01:02,345"
    assert format_timestamp(62.345, ".") == "00:01:02.345"
    assert format_timestamp(3661.9996) == "01:01:02,000"
    assert format_timestamp(-1) == "00:00:00,000"


def test_parse_timestamp() -> None:
    assert parse_timestamp("00:01:02,345") == pytest.approx(62.345)
    assert parse_timestamp("01:02.5") == pytest.approx(62.5)
    with pytest.raises(SubtitleParseError):
        parse_timestamp("nope")


def test_srt_roundtrip() -> None:
    parsed = parse_subtitles(to_srt(CUES))
    assert [(c.start, c.end, c.text) for c in parsed] == [(c.start, c.end, c.text) for c in CUES]


def test_vtt_roundtrip_and_header() -> None:
    out = to_vtt(CUES)
    assert out.startswith("WEBVTT\n\n")
    assert "00:01:02.345 --> 00:01:05.000" in out
    parsed = parse_subtitles(out)
    assert [c.text for c in parsed] == ["Hello\nworld", "Bye"]


def test_empty_outputs() -> None:
    assert to_srt([]) == ""
    assert to_vtt([]) == "WEBVTT\n"


def test_parse_handles_crlf_bom_settings_and_notes() -> None:
    raw = "﻿WEBVTT\r\n\r\nNOTE hi\r\n\r\nid1\r\n00:00:01.000 --> 00:00:02.000 align:start\r\nHi\r\n"
    cues = parse_subtitles(raw)
    assert len(cues) == 1
    assert cues[0].text == "Hi"


def test_parse_no_cues() -> None:
    with pytest.raises(SubtitleParseError):
        parse_subtitles("just text")


def test_txt_and_json() -> None:
    assert to_txt(CUES) == "Hello world\nBye\n"
    payload = json.loads(to_json(Transcript(language="en", duration=5), CUES))
    assert payload["language"] == "en"
    assert len(payload["cues"]) == 2


def test_render_dispatch(tmp_path) -> None:
    t = Transcript()
    assert render("srt", t, CUES) == to_srt(CUES)
    assert render("vtt", t, CUES) == to_vtt(CUES)
    assert render("txt", t, CUES) == to_txt(CUES)
    assert json.loads(render("json", t, CUES))["cues"]
    with pytest.raises(ValueError, match="Unsupported"):
        render("ass", t, CUES)
    path = tmp_path / "a.srt"
    path.write_text(to_srt(CUES), encoding="utf-8")
    assert len(read_subtitles(path)) == 2
