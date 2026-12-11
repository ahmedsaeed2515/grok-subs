from __future__ import annotations

import re
from pathlib import Path

import httpx
import pytest
import respx

from grok_subs import stt
from grok_subs.errors import ApiError, InputError, MissingApiKeyError

from .conftest import load_fixture

OK = load_fixture("synthetic_egyptian_arabic.json")


@pytest.fixture
def audio(tmp_path: Path) -> Path:
    path = tmp_path / "clip.mp4"
    path.write_bytes(b"not real media")
    return path


def _no_sleep(_: float) -> None:
    return None


@respx.mock
def test_upload_sends_file_last_and_parses(audio: Path) -> None:
    route = respx.post(stt.STT_URL).mock(return_value=httpx.Response(200, json=OK))
    result = stt.transcribe(
        path=audio, language="ar-EG", diarize=True, keyterms=["Grok"], api_key="test-key"
    )
    assert result.language == "ar-EG"
    request = route.calls[0].request
    assert request.headers["authorization"] == "Bearer test-key"
    body = request.content.decode("utf-8", errors="replace")
    names = re.findall(r'; name="([^"]+)"', body)
    assert names[-1] == "file"
    assert names.count("keyterm") == 1
    assert 'name="format"' in body
    assert 'name="diarize"' in body


@respx.mock
def test_url_mode_is_multipart() -> None:
    route = respx.post(stt.STT_URL).mock(return_value=httpx.Response(200, json=OK))
    stt.transcribe(url="https://example.com/a.mp3", api_key="k")
    request = route.calls[0].request
    assert request.headers["content-type"].startswith("multipart/form-data")
    assert b'name="url"' in request.content
    assert b'name="format"' not in request.content


@respx.mock
def test_retries_then_succeeds(audio: Path) -> None:
    route = respx.post(stt.STT_URL).mock(
        side_effect=[httpx.Response(429), httpx.Response(503), httpx.Response(200, json=OK)]
    )
    delays: list[float] = []
    stt.transcribe(path=audio, api_key="k", sleep=delays.append)
    assert route.call_count == 3
    assert delays == [1.0, 2.0]


@respx.mock
def test_gives_up_after_max_retries(audio: Path) -> None:
    route = respx.post(stt.STT_URL).mock(return_value=httpx.Response(500))
    with pytest.raises(ApiError) as info:
        stt.transcribe(path=audio, api_key="k", sleep=_no_sleep)
    assert route.call_count == stt.MAX_RETRIES + 1
    assert info.value.status == 500


@respx.mock
def test_transport_error_retried_then_raised(audio: Path) -> None:
    respx.post(stt.STT_URL).mock(side_effect=httpx.ConnectError("boom"))
    with pytest.raises(ApiError, match="Network error"):
        stt.transcribe(path=audio, api_key="k", sleep=_no_sleep)


@respx.mock
@pytest.mark.parametrize(
    ("status", "needle"),
    [(400, "rejected"), (401, "XAI_API_KEY"), (413, "500 MB")],
)
def test_readable_client_errors(audio: Path, status: int, needle: str) -> None:
    respx.post(stt.STT_URL).mock(
        return_value=httpx.Response(status, json={"error": {"message": "nope"}})
    )
    with pytest.raises(ApiError, match=needle) as info:
        stt.transcribe(path=audio, api_key="k", sleep=_no_sleep)
    assert "nope" in str(info.value)


@respx.mock
def test_error_body_variants(audio: Path) -> None:
    respx.post(stt.STT_URL).mock(return_value=httpx.Response(400, text="plain text"))
    with pytest.raises(ApiError, match="plain text"):
        stt.transcribe(path=audio, api_key="k")
    respx.post(stt.STT_URL).mock(return_value=httpx.Response(400, json=["x"]))
    with pytest.raises(ApiError, match="x"):
        stt.transcribe(path=audio, api_key="k")
    respx.post(stt.STT_URL).mock(return_value=httpx.Response(400, json={"message": "flat"}))
    with pytest.raises(ApiError, match="flat"):
        stt.transcribe(path=audio, api_key="k")


def test_api_key_required(audio: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(MissingApiKeyError):
        stt.transcribe(path=audio)
    monkeypatch.setenv("XAI_API_KEY", " abc ")
    assert stt.get_api_key() == "abc"


def test_input_validation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(InputError, match="not found"):
        stt.validate_input_file(tmp_path / "missing.mp4")
    empty = tmp_path / "e.mp3"
    empty.write_bytes(b"")
    with pytest.raises(InputError, match="empty"):
        stt.validate_input_file(empty)
    big = tmp_path / "big.mp4"
    big.write_bytes(b"x" * 10)
    monkeypatch.setattr(stt, "MAX_FILE_BYTES", 5)
    with pytest.raises(InputError, match="--url"):
        stt.validate_input_file(big)
    with pytest.raises(InputError, match="exactly one"):
        stt.transcribe(api_key="k")


def test_500mb_guard_uses_sparse_size(tmp_path: Path) -> None:
    path = tmp_path / "huge.mp4"
    with path.open("wb") as handle:
        handle.truncate(stt.MAX_FILE_BYTES + 1)
    with pytest.raises(InputError, match="500 MB"):
        stt.validate_input_file(path)


def test_keyterm_limits() -> None:
    assert stt.validate_keyterms([" Grok ", ""]) == ["Grok"]
    with pytest.raises(InputError, match="At most"):
        stt.validate_keyterms([f"t{i}" for i in range(101)])
    with pytest.raises(InputError, match="longer than"):
        stt.validate_keyterms(["x" * 51])


def test_fields_and_cost() -> None:
    assert "format" not in stt.build_fields(language="ko", diarize=False, keyterms=[])
    assert stt.build_fields(language="ar-EG", diarize=False, keyterms=[])["format"] == "true"
    assert stt.estimate_stt_cost(3600) == pytest.approx(stt.STT_PRICE_PER_HOUR_USD)
