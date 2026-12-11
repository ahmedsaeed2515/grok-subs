# grok-subs

**Accurate, well-timed subtitles from any video or audio file with xAI's Grok Voice Transcribe 2.0, plus timestamp-preserving translation with Grok 4.7. First-class Egyptian Arabic.**

[![CI](https://github.com/ahmedsaeed2515/grok-subs/actions/workflows/ci.yml/badge.svg)](https://github.com/ahmedsaeed2515/grok-subs/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/grok-subs.svg)](https://pypi.org/project/grok-subs/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/pypi/pyversions/grok-subs.svg)](https://pypi.org/project/grok-subs/)

![Demo](docs/demo.gif)

[العربية](README.ar.md)

## Why grok-subs

- **Grok Voice Transcribe 2.0** returns word-level timestamps, which `grok-subs` turns into
  readable cues: balanced two-line captions, breaks on pauses, sentence ends and speaker
  changes, and a minimum gap between cues.
- **Egyptian Arabic** (`ar-EG`) is supported by the model, and Arabic output gets the right-to-left
  display fix so punctuation renders correctly in players.
- **Direct video upload.** MP4, MKV, MOV, WebM, M4A, MP3, WAV, OGG, Opus, FLAC, AAC and AVI
  are accepted by the API, so no ffmpeg step is needed.
- **Translation that never re-times.** Grok 4.7 translates cues in batches with structured
  outputs, so the output aligns 1:1 with the input. Timestamps stay byte-identical.

## Install

`grok-subs` is currently an alpha pre-release (`0.1.0a1`), so pre-releases must be allowed:

```bash
uv tool install --prerelease allow grok-subs
# or
pipx install --pip-args=--pre grok-subs
```

Set your key once (it is only ever read from this variable):

```bash
export XAI_API_KEY="..."        # PowerShell: $env:XAI_API_KEY = "..."
```

## Quickstart

```bash
grok-subs transcribe talk.mp4 --lang ar-EG          # -> talk.srt
grok-subs translate talk.srt --to en                # -> talk.en.srt
grok-subs run talk.mp4 --lang ar-EG --translate en  # -> talk.ar.srt + talk.en.srt
```

Add `--dry-run` to any command to see what would be sent and the estimated cost, without
any network call.

## Input, language and speakers

- **Input formats.** Container formats are auto-detected by the API: MP4, MKV, MOV, WebM, M4A,
  MP3, WAV, OGG, Opus, FLAC, AAC and AVI. MKV files are accepted only when their audio codec is
  MP3, AAC or FLAC. Maximum size is 500 MB; use `--url` for larger hosted files.
- **`--lang` is sent as you give it.** For example `ar-EG` selects Egyptian Arabic. `grok-subs`
  turns on the API's text formatting (`format=true`, inverse text normalisation) only when the
  base language is one the API supports for it: `ar`, `de`, `en`, `es`, `fr`, `ja`, `pt`, `ru`,
  `sv`, `vi`, `zh`. For other languages `format` is left off.
- **Speaker labels.** With `--diarize`, cues start with `[S1]`, `[S2]`, ... where `[S1]` is
  speaker 0 as numbered by the API, and a new cue starts whenever the speaker changes.

## CLI reference

### `grok-subs transcribe [INPUT] [options]`

| Option | Description |
| --- | --- |
| `INPUT` / `--url URL` | Local file, or a URL the server downloads. Exactly one is required. |
| `--lang TEXT` | Spoken language, e.g. `ar-EG`, `ar`, `en`. Recommended: it biases recognition and enables formatting where supported. |
| `--format srt\|vtt\|json\|txt` | Output format, repeatable. Default `srt`. |
| `--out PATH` | Output path; the stem is reused. Default: next to the input. |
| `--diarize` | Label speakers (`[S1] ...`) and force a cue break on speaker change. |
| `--keyterm TEXT` | Names or brands to bias recognition. Repeatable, max 100 terms of 50 characters. |
| `--max-chars INT` | Max characters per line. Default 42. |
| `--max-lines INT` | Max lines per cue. Default 2. |
| `--max-duration FLOAT` | Max seconds per cue. Default 7.0. |
| `--min-duration FLOAT` | Min seconds per cue. Default 1.0. |
| `--no-rtl-fix` | Do not prefix RTL lines with U+200F. |
| `--dry-run` | Show the plan and estimated cost; no network call. |

### `grok-subs translate SUBS_FILE --to LANG [options]`

Parses SRT/VTT and translates in batches of 40 cues with neighbouring context. Options:
`--model` (default `grok-4.7`), `--style natural|literal`, `--max-chars`, `--max-lines`,
`--no-rtl-fix`, `--dry-run`. `video.ar.srt --to en` writes `video.en.srt`.

### `grok-subs run INPUT --lang LANG --translate LANG [options]`

Transcribe then translate in one go. Accepts the options of both commands (`--format` is
limited to `srt`/`vtt`).

## Sample output

The files in [`examples/sample-output`](examples/sample-output) were generated offline from a
synthetic fixture; see the README there for exactly how. An Arabic transcription excerpt:

```srt
1
00:00:00,400 --> 00:00:02,300
إزيك يا أحمد، عامل إيه النهارده؟

2
00:00:02,360 --> 00:00:03,580
أنا كويس الحمد لله.

3
00:00:03,640 --> 00:00:04,640
تعالى نروح

4
00:00:05,340 --> 00:00:08,200
السوق نشتري شوية حاجات
وبعدين نرجع البيت نتغدى سوا
```

Translation keeps every timestamp; only the text changes. Arabic lines start with an invisible
U+200F mark (see `--no-rtl-fix`).

## Grok Build plugin

This repo is also a Grok Build plugin marketplace:

```bash
grok plugin marketplace add ahmedsaeed2515/grok-subs
grok plugin install grok-subs@grok-subs --trust
```

(`@grok-subs` pins the marketplace, which avoids ambiguity when other marketplaces are configured.)

The plugin ships one skill (`subtitles`) and a `/subtitle` command that teach Grok Build to
check the CLI is installed, ask for the language, show a `--dry-run` cost estimate first and
never print your key. It has no hooks and no MCP servers. It needs the `grok-subs` CLI.

## Costs and privacy

- **Endpoints called:** `POST https://api.x.ai/v1/stt` (transcription) and the xAI chat API
  through the official `xai-sdk` (translation, model `grok-4.7`). Nothing else.
- **What leaves your machine:** the media file (or the URL you pass) to the STT endpoint;
  subtitle text of the cues being translated, with a few neighbouring cues as context, to the
  chat API. No telemetry.
- **API key:** read only from the `XAI_API_KEY` environment variable. It is never logged,
  printed or written to disk.
- **Pricing:** REST speech-to-text is listed at $0.10 per audio hour and grok-4.7 at
  $2.00 / $6.00 per million input / output tokens (prompts under 200k tokens). Check the
  [xAI models and pricing page](https://docs.grok.com/developers/models) for current values;
  `--dry-run` uses the constants in `stt.py` and `translate.py`.

## Limitations and roadmap

- Files are limited to 500 MB (use `--url` for larger hosted files).
- Cue quality follows the model's word timestamps.
- Roadmap: live captions over the WebSocket STT, burning subtitles into video with ffmpeg, and
  per-channel SRT for multichannel audio.

## Development

The offline test suite has 69 tests and 99% line coverage. It mocks the HTTP API with `respx`
and uses synthetic fixtures shaped after the API documentation. Run it with:

```bash
uv sync
uv run pytest --cov
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for the full checks. MIT licensed.
