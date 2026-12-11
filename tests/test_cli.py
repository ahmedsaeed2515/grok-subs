from __future__ import annotations

import re
from pathlib import Path

import httpx
import pytest
import respx
from typer.testing import CliRunner

from grok_subs import cli, stt, translate
from grok_subs.cli import app
from grok_subs.rtl import RLM

from .conftest import load_fixture

runner = CliRunner()


@pytest.fixture
def media(tmp_path: Path) -> Path:
    path = tmp_path / "video.mp4"
    path.write_bytes(b"fake")
    return path


@pytest.fixture
def key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XAI_API_KEY", "test-key")


@pytest.fixture
def fake_translation(monkeypatch: pytest.MonkeyPatch) -> None:
    def backend(_model: str) -> translate.Backend:
        def call(_s: str, user: str) -> translate.TranslationBatch:
            items = [
                translate.TranslatedCue(index=int(m.group(1)), text=f"EN {m.group(1)}")
                for m in re.finditer(r"^(\d+): ", user, re.MULTILINE)
            ]
            return translate.TranslationBatch(cues=items)

        return call

    monkeypatch.setattr(translate, "default_backend", backend)


def test_help_and_version() -> None:
    assert "transcribe" in runner.invoke(app, ["--help"]).output
    assert "grok-subs" in runner.invoke(app, ["--version"]).output


@respx.mock
def test_transcribe_happy_path_multiple_formats(media: Path, key: None) -> None:
    respx.post(stt.STT_URL).mock(
        return_value=httpx.Response(200, json=load_fixture("synthetic_egyptian_arabic.json"))
    )
    result = runner.invoke(
        app, ["transcribe", str(media), "--lang", "ar-EG", "--format", "srt", "--format", "vtt"]
    )
    assert result.exit_code == 0, result.output
    srt = (media.parent / "video.srt").read_text(encoding="utf-8")
    assert RLM in srt
    assert (media.parent / "video.vtt").read_text(encoding="utf-8").startswith("WEBVTT")
    assert "cues=" in result.output


@respx.mock
def test_no_rtl_fix_and_json_is_clean(media: Path, key: None) -> None:
    respx.post(stt.STT_URL).mock(
        return_value=httpx.Response(200, json=load_fixture("synthetic_egyptian_arabic.json"))
    )
    out = media.parent / "custom.srt"
    args = ["transcribe", str(media), "--no-rtl-fix", "--out", str(out)]
    assert runner.invoke(app, [*args, "--format", "json"]).exit_code == 0
    assert (media.parent / "custom.json").exists()
    assert RLM not in (media.parent / "custom.json").read_text(encoding="utf-8")


@respx.mock
def test_diarize_labels_speakers(media: Path, key: None) -> None:
    respx.post(stt.STT_URL).mock(
        return_value=httpx.Response(200, json=load_fixture("synthetic_diarized_english.json"))
    )
    result = runner.invoke(app, ["transcribe", str(media), "--lang", "en", "--diarize"])
    assert result.exit_code == 0, result.output
    text = (media.parent / "video.srt").read_text(encoding="utf-8")
    assert "[S1]" in text
    assert "[S2]" in text


@respx.mock
def test_url_input_names_output_from_url(
    tmp_path: Path, key: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    respx.post(stt.STT_URL).mock(
        return_value=httpx.Response(200, json=load_fixture("synthetic_diarized_english.json"))
    )
    result = runner.invoke(app, ["transcribe", "--url", "https://example.com/path/talk.mp3"])
    assert result.exit_code == 0, result.output
    assert (tmp_path / "talk.srt").exists()


def test_errors_are_readable(media: Path, tmp_path: Path, key: None) -> None:
    missing = runner.invoke(app, ["transcribe", str(tmp_path / "nope.mp4")])
    assert missing.exit_code == 1
    assert "not found" in missing.output
    both = runner.invoke(app, ["transcribe", str(media), "--url", "https://x.test/a.mp3"])
    assert both.exit_code == 1
    neither = runner.invoke(app, ["transcribe"])
    assert neither.exit_code == 1
    bad_format = runner.invoke(app, ["transcribe", str(media), "--format", "ass"])
    assert "Unsupported format" in bad_format.output
    too_many = runner.invoke(app, ["transcribe", str(media), *["--keyterm", "x" * 51]])
    assert "longer than" in too_many.output


def test_missing_api_key(media: Path) -> None:
    result = runner.invoke(app, ["transcribe", str(media)])
    assert result.exit_code == 1
    assert "XAI_API_KEY" in result.output


@respx.mock
def test_api_error_exit(media: Path, key: None) -> None:
    respx.post(stt.STT_URL).mock(return_value=httpx.Response(401, json={"error": "bad"}))
    result = runner.invoke(app, ["transcribe", str(media)])
    assert result.exit_code == 1
    assert "401" in result.output


def test_500mb_guard_in_cli(tmp_path: Path, key: None, monkeypatch: pytest.MonkeyPatch) -> None:
    big = tmp_path / "big.mp4"
    big.write_bytes(b"x" * 10)
    monkeypatch.setattr(stt, "MAX_FILE_BYTES", 5)
    result = runner.invoke(app, ["transcribe", str(big)])
    assert result.exit_code == 1
    assert "--url" in result.output


@respx.mock
def test_dry_run_makes_no_network_call(media: Path) -> None:
    route = respx.post(stt.STT_URL)
    result = runner.invoke(app, ["transcribe", str(media), "--lang", "ar-EG", "--dry-run"])
    assert result.exit_code == 0
    assert not route.called
    assert "per audio hour" in result.output
    assert not (media.parent / "video.srt").exists()


def test_translate_command_keeps_timings(tmp_path: Path, fake_translation: None, key: None) -> None:
    src = tmp_path / "video.ar.srt"
    src.write_text(
        "1\n00:00:01,000 --> 00:00:02,500\nمرحبا\n\n2\n00:00:03,000 --> 00:00:04,000\nشكرا\n",
        encoding="utf-8",
    )
    result = runner.invoke(app, ["translate", str(src), "--to", "en"])
    assert result.exit_code == 0, result.output
    out = (tmp_path / "video.en.srt").read_text(encoding="utf-8")
    assert "00:00:01,000 --> 00:00:02,500" in out
    assert "EN 0" in out


def test_translate_vtt_to_arabic_and_dry_run(tmp_path: Path, fake_translation: None) -> None:
    src = tmp_path / "talk.vtt"
    src.write_text("WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nhi\n", encoding="utf-8")
    dry = runner.invoke(app, ["translate", str(src), "--to", "ar", "--dry-run"])
    assert dry.exit_code == 0
    assert "talk.ar.vtt" in dry.output
    assert not (tmp_path / "talk.ar.vtt").exists()
    real = runner.invoke(app, ["translate", str(src), "--to", "ar"])
    assert real.exit_code == 0, real.output
    assert RLM in (tmp_path / "talk.ar.vtt").read_text(encoding="utf-8")


def test_translate_errors(tmp_path: Path) -> None:
    assert runner.invoke(app, ["translate", str(tmp_path / "x.srt"), "--to", "en"]).exit_code == 1
    src = tmp_path / "a.srt"
    src.write_text("1\n00:00:01,000 --> 00:00:02,000\nhi\n", encoding="utf-8")
    bad = runner.invoke(app, ["translate", str(src), "--to", "en", "--style", "fancy"])
    assert "natural" in bad.output
    src.write_text("garbage", encoding="utf-8")
    assert runner.invoke(app, ["translate", str(src), "--to", "en"]).exit_code == 1


@respx.mock
def test_run_writes_both_files(media: Path, key: None, fake_translation: None) -> None:
    respx.post(stt.STT_URL).mock(
        return_value=httpx.Response(200, json=load_fixture("synthetic_egyptian_arabic.json"))
    )
    result = runner.invoke(app, ["run", str(media), "--lang", "ar-EG", "--translate", "en"])
    assert result.exit_code == 0, result.output
    assert RLM in (media.parent / "video.ar.srt").read_text(encoding="utf-8")
    assert "EN 0" in (media.parent / "video.en.srt").read_text(encoding="utf-8")


@respx.mock
def test_run_dry_run_and_validation(media: Path) -> None:
    route = respx.post(stt.STT_URL)
    dry = runner.invoke(
        app, ["run", str(media), "--lang", "ar-EG", "--translate", "en", "--dry-run"]
    )
    assert dry.exit_code == 0
    assert "video.ar" in dry.output
    assert "video.en" in dry.output
    assert not route.called
    missing = runner.invoke(app, ["run", str(media), "--lang", "ar-EG"])
    assert missing.exit_code == 1
    assert "--translate" in missing.output
    assert runner.invoke(app, ["run", "--lang", "ar", "--translate", "en"]).exit_code == 1


def test_helpers() -> None:
    assert cli._base_lang("ar_EG") == "ar"
    assert cli._base_lang(None) is None
