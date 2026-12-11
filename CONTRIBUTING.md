# Contributing

## Development setup

```bash
git clone https://github.com/ahmedsaeed2515/grok-subs
cd grok-subs
uv sync
uv run pre-commit install
```

## Checks (the same ones CI runs)

```bash
uv run ruff format --check
uv run ruff check
uv run pyright
uv run pytest --cov
```

Tests must not use the network: mock HTTP with `respx` and use the synthetic JSON in
`tests/fixtures` (shaped after the API docs, not captured from the service). Never commit real audio or video, or any API key.

## Commit style

Use [Conventional Commits](https://www.conventionalcommits.org/), for example
`feat(segment): ...`, `fix(stt): ...`, `test: ...`, `docs: ...`. Keep commits small and logical.

## Recording the demo GIF

`docs/demo.gif` is referenced from the README. Record it with [vhs](https://github.com/charmbracelet/vhs):

```bash
vhs demo.tape   # write a tape that runs: grok-subs transcribe sample.mp4 --lang ar-EG --dry-run
```

or with [asciinema](https://asciinema.org/) and [agg](https://github.com/asciinema/agg):

```bash
asciinema rec demo.cast
agg demo.cast docs/demo.gif
```

Use `--dry-run` or a short clip you own so no private media or keys appear in the recording.
