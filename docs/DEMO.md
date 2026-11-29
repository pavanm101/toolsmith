# Demos

## 1. Deterministic, offline, 2 seconds

```bash
python examples/demo.py
# or
toolsmith demo
```

Prints one `PASS` per check and exits non-zero on failure. It verifies the
decision sequence, guardrail revocation, policy limit, free-user denial and the
five audit event types. No Docker or credentials needed.

## 2. Live against a fresh self-hosted Flagsmith

```bash
docker compose down -v      # optional: start from a clean instance
docker compose up --build
```

Expected agent output:

```text
[beta-user] order 1042 is in transit
[beta-user] sandbox refund 49 for 1042
[beta-user] sandbox refund 49 for 1042
[beta-user] 49 denied: flag_off
[beta-user] 500 denied: limit_exceeded
[free-user] 49 denied: flag_off
```

## 3. Inspect the live state

From the repo root with `FLAGSMITH_*` set, or inside the agent container:

```bash
toolsmith doctor
toolsmith status --user beta-user --trait beta=true
toolsmith replay toolsmith.jsonl
```

`status` shows the JSON policy and its source, for example
`{"max_amount": 50, "require_approval": false}  [segment:beta-testers]`.

## 4. Dashboard

```bash
pip install -e '.[dashboard]'
toolsmith dashboard
```

`j`/`k` select, `r` revokes the beta override, `u` restores, `q` quits.

## 5. From an agent (MCP + skills)

```bash
pip install -e '.[mcp]'
toolsmith-mcp
```

Seven tools are exposed: `toolsmith_doctor`, `toolsmith_status`,
`toolsmith_check`, `toolsmith_revoke`, `toolsmith_restore`,
`toolsmith_replay`, `toolsmith_demo`. `revoke` requires `confirm=true`.

Two Agent Skills live in `skills/`:

- `toolsmith-demo` — run the deterministic checks and explain the sequence
- `verify-tool-authority` — inspect, revoke with confirmation, restore and replay

Ask an agent connected to the server to "use the toolsmith-demo skill" to
verify an installation.
