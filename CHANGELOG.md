# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0a2] - 2026-12-11

### Fixed

- Pin `httpx<1`. Installing with `--prerelease allow` or `--pre` resolved httpx 1.0 development
  builds, which have a different API, and the CLI failed on import. `0.1.0a1` is affected.

### Added

- CI smoke test that installs the built wheel with pre-releases allowed and runs the CLI.

## [0.1.0a1] - 2026-12-11

### Added

- `grok-subs transcribe`: speech-to-text with Grok Voice Transcribe 2.0 and SRT, VTT, JSON and TXT output.
- Segmentation of word timestamps into balanced cues (pauses, punctuation, speaker changes, limits).
- `grok-subs translate`: Grok 4.7 translation with structured outputs that keeps every timestamp.
- `grok-subs run`: transcribe and translate in one command.
- Right-to-left display fix for Arabic and other RTL languages.
- `--dry-run` with cost estimates on every command.
- Grok Build plugin with a `subtitles` skill and `/subtitle` command.
