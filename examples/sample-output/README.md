# Sample output

`sample.ar.srt` and `sample.en.srt` show the shape of grok-subs output. **They were generated
offline and do not come from a real transcription or translation.**

How they were generated (see [`generate.py`](generate.py), which needs no network or API key):

1. The word list comes from the synthetic fixture
   [`tests/fixtures/synthetic_egyptian_arabic.json`](../../tests/fixtures/synthetic_egyptian_arabic.json),
   which was written by hand to follow the response schema in the xAI docs.
2. `sample.ar.srt` is that word list run through grok-subs' own segmenter, RTL fix and SRT writer.
3. `sample.en.srt` runs the same cues through `translate_cues` with a stand-in backend that
   returns English lines written by hand. No model was called. The timestamps are copied from the
   cues by the translation code, as they would be for a real translation.

Arabic lines start with an invisible U+200F (RLM) mark.

Regenerate with `uv run python examples/sample-output/generate.py`.
