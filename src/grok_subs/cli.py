"""Command line interface for grok-subs."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated
from urllib.parse import urlparse

import typer
from rich.console import Console

from . import __version__
from .errors import GrokSubsError, InputError
from .formats import SUPPORTED_FORMATS, read_subtitles, render
from .models import Cue, Transcript
from .rtl import fix_cues
from .segment import SegmentOptions, segment_words
from .stt import (
    PRICING_DOCS_URL,
    STT_MODEL,
    STT_PRICE_PER_HOUR_USD,
    transcribe,
    validate_input_file,
    validate_keyterms,
)
from .translate import (
    CHAT_PRICING_DOCS_URL,
    TRANSLATE_MODEL,
    Style,
    estimate_translate_cost,
    translate_cues,
)

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Accurate subtitles from any video or audio file with Grok Voice Transcribe 2.0.",
)
console = Console()
err_console = Console(stderr=True)

_KNOWN_SUFFIXES = {f".{f}" for f in SUPPORTED_FORMATS}
_LANG_TAG = re.compile(r"\.[a-z]{2,3}(-[a-z0-9]{2,4})?$", re.IGNORECASE)

InputArg = Annotated[Path | None, typer.Argument(help="Local video/audio file.")]
UrlOpt = Annotated[str | None, typer.Option("--url", help="Let the server download this URL.")]
LangOpt = Annotated[
    str | None,
    typer.Option(
        "--lang",
        help="Language, e.g. ar-EG, ar, en. Sent as given; text formatting is enabled "
        "only for ar, de, en, es, fr, ja, pt, ru, sv, vi, zh.",
    ),
]
FormatOpt = Annotated[
    list[str] | None, typer.Option("--format", help="srt, vtt, json or txt (repeatable).")
]
OutOpt = Annotated[Path | None, typer.Option("--out", help="Output path (stem is reused).")]
DiarizeOpt = Annotated[
    bool, typer.Option("--diarize", help="Label speakers ([S1] = speaker 0); break on change.")
]
KeytermOpt = Annotated[
    list[str] | None, typer.Option("--keyterm", help="Names/brands to bias recognition.")
]
MaxCharsOpt = Annotated[int, typer.Option("--max-chars", min=10, help="Max characters per line.")]
MaxLinesOpt = Annotated[int, typer.Option("--max-lines", min=1, help="Max lines per cue.")]
MaxDurOpt = Annotated[float, typer.Option("--max-duration", min=1.0, help="Max cue seconds.")]
MinDurOpt = Annotated[float, typer.Option("--min-duration", min=0.1, help="Min cue seconds.")]
NoRtlOpt = Annotated[bool, typer.Option("--no-rtl-fix", help="Do not add RLM marks to RTL text.")]
DryRunOpt = Annotated[bool, typer.Option("--dry-run", help="Show plan and cost; no network.")]
StyleOpt = Annotated[str, typer.Option("--style", help="natural or literal.")]
ModelOpt = Annotated[str, typer.Option("--model", help="Chat model used for translation.")]


def _version(value: bool) -> None:
    if value:
        console.print(f"grok-subs {__version__}")
        raise typer.Exit


@app.callback()
def main(
    version: Annotated[
        bool, typer.Option("--version", callback=_version, is_eager=True, help="Show version.")
    ] = False,
) -> None:
    """Accurate subtitles from any video or audio file with Grok Voice Transcribe 2.0."""


def _fail(error: Exception) -> typer.Exit:
    err_console.print(f"[bold red]Error:[/] {error}")
    return typer.Exit(1)


def _base_path(input_path: Path | None, url: str | None, out: Path | None) -> Path:
    """Output path without extension."""
    if out is not None:
        return out.with_suffix("") if out.suffix.lower() in _KNOWN_SUFFIXES else out
    if input_path is not None:
        return input_path.with_suffix("")
    stem = Path(urlparse(url or "").path).stem
    return Path(stem or "transcript")


def _tagged(base: Path, tag: str | None) -> Path:
    return base.with_name(f"{base.name}.{tag}") if tag else base


def _formats(values: list[str] | None) -> list[str]:
    chosen = [v.lower() for v in values] if values else ["srt"]
    bad = [v for v in chosen if v not in SUPPORTED_FORMATS]
    if bad:
        raise InputError(
            f"Unsupported format {bad[0]!r}. Choose from: {', '.join(SUPPORTED_FORMATS)}."
        )
    return list(dict.fromkeys(chosen))


def _base_lang(lang: str | None) -> str | None:
    return lang.replace("_", "-").split("-")[0].lower() if lang else None


def _write_outputs(
    base: Path, formats: list[str], transcript: Transcript, cues: list[Cue], lang: str, rtl: bool
) -> list[Path]:
    fixed = fix_cues(cues, lang, rtl)
    written: list[Path] = []
    for fmt in formats:
        target = base.with_name(f"{base.name}.{fmt}")
        shown = cues if fmt == "json" else fixed
        target.write_text(render(fmt, transcript, shown), encoding="utf-8", newline="\n")
        written.append(target)
    return written


def _validate_style(style: str) -> Style:
    if style not in ("natural", "literal"):
        raise InputError("--style must be 'natural' or 'literal'.")
    return style


def _stt_plan(input_path: Path | None, url: str | None, size: int | None, **opts: object) -> None:
    console.print("[bold]Dry run[/]: no network call will be made.")
    console.print(f"  endpoint : POST https://api.x.ai/v1/stt ({STT_MODEL})")
    source = f"{input_path} ({(size or 0) / 1e6:.1f} MB)" if input_path else f"{url} (server fetch)"
    console.print(f"  source   : {source}")
    for key, value in opts.items():
        console.print(f"  {key:<9}: {value}")
    per_min = STT_PRICE_PER_HOUR_USD / 60
    console.print(
        f"  est. cost: ${STT_PRICE_PER_HOUR_USD:.2f} per audio hour (~${per_min:.4f}/min); "
        f"depends on duration. Pricing: {PRICING_DOCS_URL}"
    )


def _do_transcribe(
    input_path: Path | None,
    url: str | None,
    lang: str | None,
    diarize: bool,
    keyterm: list[str] | None,
    options: SegmentOptions,
) -> tuple[Transcript, list[Cue]]:
    with console.status("Transcribing with Grok Voice Transcribe 2.0..."):
        transcript = transcribe(
            path=input_path, url=url, language=lang, diarize=diarize, keyterms=keyterm or []
        )
    cues = segment_words(transcript.words, options)
    return transcript, cues


def _options(
    max_chars: int, max_lines: int, max_duration: float, min_duration: float, diarize: bool
) -> SegmentOptions:
    return SegmentOptions(
        max_chars=max_chars,
        max_lines=max_lines,
        max_duration=max_duration,
        min_duration=min_duration,
        label_speakers=diarize,
    )


def _summary(transcript: Transcript, cues: list[Cue], paths: list[Path]) -> None:
    console.print(
        f"[green]Done.[/] language={transcript.language or '?'} "
        f"duration={transcript.duration:.1f}s cues={len(cues)}"
    )
    for path in paths:
        console.print(f"  wrote {path}")


@app.command("transcribe")
def transcribe_cmd(
    input_path: InputArg = None,
    url: UrlOpt = None,
    lang: LangOpt = None,
    format: FormatOpt = None,
    out: OutOpt = None,
    diarize: DiarizeOpt = False,
    keyterm: KeytermOpt = None,
    max_chars: MaxCharsOpt = 42,
    max_lines: MaxLinesOpt = 2,
    max_duration: MaxDurOpt = 7.0,
    min_duration: MinDurOpt = 1.0,
    no_rtl_fix: NoRtlOpt = False,
    dry_run: DryRunOpt = False,
) -> None:
    """Transcribe INPUT (or --url) into subtitles."""
    try:
        formats = _formats(format)
        if (input_path is None) == (url is None):
            raise InputError("Provide exactly one of INPUT or --url.")
        size = validate_input_file(input_path) if input_path else None
        terms = validate_keyterms(keyterm or [])
        base = _base_path(input_path, url, out)
        if dry_run:
            _stt_plan(
                input_path, url, size, lang=lang or "auto", formats=",".join(formats),
                diarize=diarize, keyterms=len(terms), output=f"{base}.<{'|'.join(formats)}>",
            )  # fmt: skip
            return
        options = _options(max_chars, max_lines, max_duration, min_duration, diarize)
        transcript, cues = _do_transcribe(input_path, url, lang, diarize, terms, options)
        language = lang or transcript.language
        paths = _write_outputs(base, formats, transcript, cues, language, not no_rtl_fix)
        _summary(transcript, cues, paths)
    except GrokSubsError as error:
        raise _fail(error) from error


def _translated_base(subs: Path, to: str) -> Path:
    stem = subs.with_suffix("")
    if _LANG_TAG.search(stem.name):
        stem = stem.with_name(_LANG_TAG.sub("", stem.name))
    return _tagged(stem, to)


@app.command("translate")
def translate_cmd(
    subs_file: Annotated[Path, typer.Argument(help="SRT or VTT file to translate.")],
    to: Annotated[str, typer.Option("--to", help="Target language, e.g. en, ar, ar-EG.")],
    model: ModelOpt = TRANSLATE_MODEL,
    style: StyleOpt = "natural",
    max_chars: MaxCharsOpt = 42,
    max_lines: MaxLinesOpt = 2,
    no_rtl_fix: NoRtlOpt = False,
    dry_run: DryRunOpt = False,
) -> None:
    """Translate SUBS_FILE into another language, keeping every timestamp."""
    try:
        chosen_style = _validate_style(style)
        if not subs_file.is_file():
            raise InputError(f"Subtitle file not found: {subs_file}")
        cues = read_subtitles(subs_file)
        suffix = subs_file.suffix.lower().lstrip(".")
        fmt = suffix if suffix in ("srt", "vtt") else "srt"
        base = _translated_base(subs_file, to)
        target = base.with_name(f"{base.name}.{fmt}")
        if dry_run:
            console.print("[bold]Dry run[/]: no network call will be made.")
            console.print(f"  model    : {model} ({len(cues)} cues, batches of 40)")
            console.print(f"  output   : {target}")
            console.print(
                f"  est. cost: ~${estimate_translate_cost(cues):.4f} "
                f"(rough, token based). Pricing: {CHAT_PRICING_DOCS_URL}"
            )
            return
        with console.status(f"Translating {len(cues)} cues to {to} with {model}..."):
            result = translate_cues(
                cues, to, model=model, style=chosen_style, max_chars=max_chars,
                max_lines=max_lines, rtl_fix=not no_rtl_fix,
            )  # fmt: skip
        target.write_text(
            render(fmt, Transcript(language=to), result), encoding="utf-8", newline="\n"
        )
        console.print(f"[green]Done.[/] {len(result)} cues translated. wrote {target}")
    except GrokSubsError as error:
        raise _fail(error) from error


@app.command("run")
def run_cmd(
    input_path: InputArg = None,
    url: UrlOpt = None,
    lang: Annotated[str, typer.Option("--lang", help="Spoken language, e.g. ar-EG.")] = "",
    translate: Annotated[str, typer.Option("--translate", help="Target language, e.g. en.")] = "",
    format: FormatOpt = None,
    out: OutOpt = None,
    diarize: DiarizeOpt = False,
    keyterm: KeytermOpt = None,
    model: ModelOpt = TRANSLATE_MODEL,
    style: StyleOpt = "natural",
    max_chars: MaxCharsOpt = 42,
    max_lines: MaxLinesOpt = 2,
    max_duration: MaxDurOpt = 7.0,
    min_duration: MinDurOpt = 1.0,
    no_rtl_fix: NoRtlOpt = False,
    dry_run: DryRunOpt = False,
) -> None:
    """Transcribe INPUT, then translate it: writes video.ar.srt and video.en.srt."""
    try:
        if not lang or not translate:
            raise InputError("run needs both --lang and --translate.")
        chosen_style = _validate_style(style)
        formats = [f for f in _formats(format) if f in ("srt", "vtt")] or ["srt"]
        if (input_path is None) == (url is None):
            raise InputError("Provide exactly one of INPUT or --url.")
        size = validate_input_file(input_path) if input_path else None
        terms = validate_keyterms(keyterm or [])
        base = _base_path(input_path, url, out)
        src_base = _tagged(base, _base_lang(lang))
        dst_base = _tagged(base, _base_lang(translate))
        if dry_run:
            _stt_plan(
                input_path, url, size, lang=lang, formats=",".join(formats), diarize=diarize,
                keyterms=len(terms), output=f"{src_base}.* and {dst_base}.*",
            )  # fmt: skip
            console.print(
                f"  then     : translate to {translate} with {model} "
                f"(cost depends on transcript length; pricing: {CHAT_PRICING_DOCS_URL})"
            )
            return
        options = _options(max_chars, max_lines, max_duration, min_duration, diarize)
        transcript, cues = _do_transcribe(input_path, url, lang, diarize, terms, options)
        paths = _write_outputs(src_base, formats, transcript, cues, lang, not no_rtl_fix)
        with console.status(f"Translating {len(cues)} cues to {translate} with {model}..."):
            result = translate_cues(
                cues, translate, model=model, style=chosen_style, max_chars=max_chars,
                max_lines=max_lines, rtl_fix=not no_rtl_fix,
            )  # fmt: skip
        paths += _write_outputs(
            dst_base, formats, Transcript(language=translate), result, translate, False
        )
        _summary(transcript, cues, paths)
    except GrokSubsError as error:
        raise _fail(error) from error
