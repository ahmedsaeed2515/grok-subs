---
name: subtitles
description: Create or translate subtitles (SRT/VTT) for a video or audio file using the grok-subs CLI and xAI Grok Voice Transcribe 2.0. Supports Egyptian Arabic.
when-to-use: The user asks for subtitles, captions, an SRT or VTT file, a transcript with timestamps, or to translate existing subtitles.
allowed-tools: Bash
argument-hint: <video-or-audio-file> [language]
license: MIT
compatibility: Requires the grok-subs CLI and an XAI_API_KEY environment variable.
---

# Subtitles with grok-subs

Use the `grok-subs` command line tool to turn a media file into subtitles.

## Steps

1. **Check the tool is installed.** Run `grok-subs --version`. If it is missing, tell the
   user to install it with `uv tool install --prerelease allow grok-subs` (or
   `pipx install --pip-args=--pre grok-subs`) and stop. The `--prerelease`/`--pre` flag is needed
   while grok-subs is published as an alpha pre-release.
2. **Check the key is configured without showing it.** Confirm that the `XAI_API_KEY`
   environment variable is set (test for presence only, for example
   `[ -n "$XAI_API_KEY" ]`). Never print, echo, log or write the key. If it is not set, ask
   the user to set it in their own shell.
3. **Ask for the spoken language** if the user did not say (examples: `ar-EG` for Egyptian
   Arabic, `ar`, `en`). Passing `--lang` improves accuracy.
4. **Choose the format.** Use `srt` by default and `vtt` for web players. Several can be
   requested with repeated `--format` options.
5. **Show the plan first.** Run the same command with `--dry-run` and share the estimated
   cost with the user. Real API calls cost money, so ask before running without `--dry-run`.
6. **Run the command**, for example:
   - `grok-subs transcribe video.mp4 --lang ar-EG --format srt`
   - add `--diarize` to label speakers, and `--keyterm "Name"` for names or brands
7. **Offer translation.** Ask whether the user wants a translation. If so, either run
   `grok-subs translate video.srt --to en`, or do both at once with
   `grok-subs run video.mp4 --lang ar-EG --translate en`.
8. **Report the result:** the output paths, detected language, duration and cue count that
   the tool prints.

## Notes

- Video files can be passed directly; no ffmpeg step is needed.
- Files above 500 MB are rejected; suggest `--url` with a hosted copy or compressing the audio.
- Translation keeps every timestamp unchanged.
