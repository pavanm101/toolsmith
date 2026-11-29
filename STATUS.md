# Status and measured checks

Last updated: 29 Nov 2026.

| Check | Command | Result |
|---|---|---|
| Unit tests | `python -m pytest -q` | 17 passed |
| Deterministic demo | `python examples/demo.py` | 8 checks passed, 13 audit events |
| Live one-command stack | `docker compose down -v && docker compose up --build` | fresh Flagsmith, seed and agent all completed |
| Live scenario | agent container log | `allowed, allowed, flag_off, limit_exceeded, flag_off` |
| Live flags | `toolsmith status --user beta-user --trait beta=true` | policy `{"max_amount": 50, "require_approval": false}` from `segment:beta-testers` |
| Health | `toolsmith doctor` | HTTP 200, SDK read OK, admin writes configured |
| Compose config | `docker compose config --quiet` | exit 0 |
| MCP tools | `asyncio.run(server.list_tools())` | 7 tools registered |
| MCP safety | `toolsmith_revoke` without confirm | refused with `confirm=true` hint |
| Agent surface | `AGENTS.md` + `skills/` | 2 skills, MCP extra, stdio entry point |
| README GIFs | `agent-screenplay check` on both scenarios | both play to the end |

## Measured scope

Verified: SDK identity reads, segment overrides, JSON policy values, numeric
limits, fail-closed errors, guardrail revocation with read-back, CLI, TUI
import, JSONL audit.

Not measured: MCP/HTTP tool gating (not implemented), multi-region
deployments, local-evaluation SDK polling, high-concurrency write races.

## Known gaps

- One control-process design; no distributed policy cache.
- `require_approval` denies but does not itself route to an approver.
- Policy supports only `max_amount` and `require_approval`.

See [docs/SPEC.md](docs/SPEC.md) for the exact contract and
[docs/DECISIONS.md](docs/DECISIONS.md) for the reasoning.
