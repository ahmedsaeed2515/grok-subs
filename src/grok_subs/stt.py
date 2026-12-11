"""Client for the xAI speech-to-text REST endpoint (``POST /v1/stt``)."""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import cast

import httpx

from .errors import ApiError, InputError, MissingApiKeyError
from .models import Transcript

STT_URL = "https://api.x.ai/v1/stt"
STT_MODEL = "grok-voice-transcribe-2.0"
#: REST speech-to-text price in USD per audio hour. Source: models page below (2026-12).
STT_PRICE_PER_HOUR_USD = 0.10
PRICING_DOCS_URL = "https://docs.grok.com/developers/models"
#: The API accepts files up to 500 MB. Decimal megabytes are used to stay on the safe side.
MAX_FILE_BYTES = 500_000_000
MAX_KEYTERMS = 100
MAX_KEYTERM_CHARS = 50
#: Base language codes for which the API supports ``format=true`` (inverse text normalisation).
FORMAT_LANGUAGES = frozenset({"ar", "de", "en", "es", "fr", "ja", "pt", "ru", "sv", "vi", "zh"})
MAX_RETRIES = 3
_RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
_TIMEOUT = httpx.Timeout(connect=15.0, read=900.0, write=900.0, pool=15.0)

_STATUS_HINTS = {
    400: "The request was rejected (unsupported format, bad option or missing language).",
    401: "The API key is missing or invalid. Check XAI_API_KEY.",
    413: "The file is larger than 500 MB. Compress it or pass a URL with --url.",
    429: "Rate limited by the API. Wait a moment and try again.",
}


def get_api_key() -> str:
    """Read the API key from ``XAI_API_KEY`` or raise :class:`MissingApiKeyError`."""
    key = os.environ.get("XAI_API_KEY", "").strip()
    if not key:
        raise MissingApiKeyError
    return key


def validate_input_file(path: Path) -> int:
    """Check that ``path`` is an uploadable file and return its size in bytes."""
    if not path.is_file():
        raise InputError(f"Input file not found: {path}")
    size = path.stat().st_size
    if size == 0:
        raise InputError(f"Input file is empty: {path}")
    if size > MAX_FILE_BYTES:
        raise InputError(
            f"{path.name} is {size / 1e6:.0f} MB, above the 500 MB limit. "
            "Compress it (e.g. extract the audio) or host it and use --url."
        )
    return size


def validate_keyterms(terms: Sequence[str]) -> list[str]:
    """Validate keyterms against the API limits and return them cleaned."""
    cleaned = [t.strip() for t in terms if t.strip()]
    if len(cleaned) > MAX_KEYTERMS:
        raise InputError(f"At most {MAX_KEYTERMS} keyterms are allowed (got {len(cleaned)}).")
    for term in cleaned:
        if len(term) > MAX_KEYTERM_CHARS:
            raise InputError(f"Keyterm longer than {MAX_KEYTERM_CHARS} characters: {term[:20]}...")
    return cleaned


def build_fields(
    *,
    language: str | None,
    diarize: bool,
    keyterms: Sequence[str],
    url: str | None = None,
) -> dict[str, str | list[str]]:
    """Build the non-file form fields. ``format`` is enabled only where the API supports it."""
    fields: dict[str, str | list[str]] = {"model": STT_MODEL}
    if language:
        fields["language"] = language
        if language.replace("_", "-").split("-")[0].lower() in FORMAT_LANGUAGES:
            fields["format"] = "true"
    if diarize:
        fields["diarize"] = "true"
    if keyterms:
        fields["keyterm"] = list(keyterms)
    if url:
        fields["url"] = url
    return fields


def form_parts(fields: dict[str, str | list[str]]) -> list[tuple[str, tuple[None, str]]]:
    """Flatten fields into ordered multipart parts (repeated for list values)."""
    parts: list[tuple[str, tuple[None, str]]] = []
    for name, value in fields.items():
        for item in value if isinstance(value, list) else [value]:
            parts.append((name, (None, str(item))))
    return parts


def estimate_stt_cost(duration_seconds: float) -> float:
    """Estimated STT cost in USD for ``duration_seconds`` of audio."""
    return duration_seconds / 3600 * STT_PRICE_PER_HOUR_USD


def _error_message(response: httpx.Response) -> str:
    hint = _STATUS_HINTS.get(response.status_code, "The API returned an error.")
    detail = ""
    try:
        body: object = response.json()
    except ValueError:
        detail = response.text[:200]
    else:
        if isinstance(body, dict):
            data = cast("dict[str, object]", body)
            err = data.get("error", data)
            source = cast("dict[str, object]", err) if isinstance(err, dict) else data
            detail = str(source.get("message", ""))
        else:
            detail = str(body)
    suffix = f" Server said: {detail}" if detail else ""
    return f"HTTP {response.status_code}: {hint}{suffix}"


def transcribe(
    *,
    path: Path | None = None,
    url: str | None = None,
    language: str | None = None,
    diarize: bool = False,
    keyterms: Sequence[str] = (),
    api_key: str | None = None,
    client: httpx.Client | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> Transcript:
    """Transcribe a local file or a URL and return the parsed :class:`Transcript`.

    Retries up to ``MAX_RETRIES`` times with exponential backoff on 429/5xx responses
    and transport errors. The ``file`` form field is always sent last, as required.
    """
    if (path is None) == (url is None):
        raise InputError("Provide exactly one of a file path or --url.")
    if path is not None:
        validate_input_file(path)
    key = api_key or get_api_key()
    fields = build_fields(
        language=language, diarize=diarize, keyterms=validate_keyterms(keyterms), url=url
    )
    headers = {"Authorization": f"Bearer {key}"}
    owns_client = client is None
    http = client or httpx.Client(timeout=_TIMEOUT)
    try:
        for attempt in range(MAX_RETRIES + 1):
            try:
                if path is not None:
                    with path.open("rb") as handle:
                        parts = [*form_parts(fields), ("file", (path.name, handle))]
                        response = http.post(STT_URL, headers=headers, files=parts)
                else:
                    response = http.post(STT_URL, headers=headers, files=form_parts(fields))
            except httpx.TransportError as exc:
                if attempt == MAX_RETRIES:
                    raise ApiError(0, f"Network error talking to api.x.ai: {exc}") from exc
                sleep(2.0**attempt)
                continue
            if response.status_code in _RETRY_STATUSES and attempt < MAX_RETRIES:
                sleep(2.0**attempt)
                continue
            if response.status_code != 200:
                raise ApiError(response.status_code, _error_message(response))
            return Transcript.model_validate(response.json())
    finally:
        if owns_client:
            http.close()
    raise AssertionError("unreachable")  # pragma: no cover
