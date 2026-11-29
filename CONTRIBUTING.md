# Contributing

```bash
pip install -e '.[dev,dashboard]'
python -m pytest -q
python examples/demo.py
```

Keep changes small and add a test for every behaviour change. If you change the
decision rules, update `docs/SPEC.md` in the same commit. If you change how we
talk to Flagsmith, update `docs/INFRA.md` and `STATUS.md`.

The offline backend is for tests only. Never add a production fallback that
allows a tool call without a Flagsmith decision.
