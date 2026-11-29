# AGENTS.md

Instructions for coding agents working in this repo.

## What this is

Toolsmith puts AI agent tools behind self-hosted Flagsmith flags. A flag's
enabled state says whether a tool may run; its JSON value carries the policy
(`max_amount`, `require_approval`). Removing Flagsmith removes all authority.

## Non-negotiable rules

1. **Flagsmith is the only production backend.** `Toolsmith()` defaults to
   `FlagsmithBackend.from_env()` and must raise when config is missing.
2. **Never add a silent local fallback that allows a tool call.** Fail closed
   with `backend_error`.
3. `OfflineBackend` is a test double. It is reachable only through tests,
   `toolsmith demo`, `toolsmith --dry-run` and the MCP `toolsmith_demo` tool.
4. Every denied tool must be denied **before** its function runs.
5. Every revocation must be verified by reading the feature back.
6. No credentials, tokens or generated `.env` files in commits.
7. Every behaviour change needs a test and an update to `docs/SPEC.md`.
   Flagsmith API changes also need `docs/INFRA.md` and `STATUS.md` updates.
8. Keep the README human-friendly. Keep the short hackathon track note at
   the top.

## Commands

```bash
pip install -e '.[dev,dashboard,mcp]'
python -m pytest -q          # 17 tests
python examples/demo.py      # 8 deterministic checks
toolsmith demo               # same checks via the CLI
docker compose up --build    # fresh Flagsmith + seed + sample agent
toolsmith doctor             # verify the live connection
```

## Layout

- `src/toolsmith/core.py` — gate, policy checks, audit
- `src/toolsmith/flagsmith_backend.py` — the production backend
- `src/toolsmith/cli.py` — CLI
- `src/toolsmith/mcp.py` — MCP server (optional `mcp>=2`)
- `src/toolsmith/demo.py` — deterministic checks shared by CLI/demo/MCP
- `skills/` — Agent Skills for running the demo and checking authority
- `demo-web/` — local page and scenarios behind the README GIFs
- `docs/` — SPEC, DECISIONS, INFRA, DEMO
- `STATUS.md` — measured results and known gaps

## Review checklist

- Does the change keep Flagsmith core?
- Does it fail closed?
- Is there a test and a deterministic demo check?
- Are docs and STATUS still truthful?
- Does the README still read like a human wrote it?
