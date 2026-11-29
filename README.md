# Toolsmith

**The flag is the policy.** Toolsmith puts every side-effecting AI agent tool
behind a Flagsmith flag — and that flag carries both the on/off state and a JSON
policy with limits. The model proposes a tool call; Flagsmith decides whether
it may run and under what conditions.

Without Flagsmith, Toolsmith has no policy, no identity, no revocation and no
decision. There is no local fallback in production.

---

## 1. What it is

| Surface | Purpose |
|---|---|
| `@ts.tool(...)` | Wrap any Python callable in a Flagsmith-governed tool |
| `toolsmith` CLI | Inspect authority, revoke it, replay the causal audit chain |
| `toolsmith dashboard` | Live terminal board of tool authority and flag policy |

The policy lives in Flagsmith, not in a separate rules engine:

```json
{"max_amount": 50, "require_approval": false}
```

Put that JSON in a flag's value, give a segment a different value, and the
agent's behaviour changes without a code change or deploy.

## 2. Why it is useful

- **Runtime authority.** Turn a write tool off for a segment and the next call
  is refused. Nothing is restarted or retrained.
- **Identity-aware.** Flags are evaluated with the user's traits, so beta users
  get one policy and free users another.
- **Limits from the flag.** `max_amount` is enforced before the tool runs;
  `require_approval` blocks a write until a human has approved it elsewhere.
- **Verified revocation.** A guardrail trip PATCHes the segment override, reads
  the feature back, and only then reports success.
- **Explainable audit.** Every decision records the flag value, the limit and
  the flag's source (`segment:beta-testers`), so an incident can be replayed.
- **Fails closed.** If Flagsmith is unreachable, the reason is `backend_error`
  and the tool never runs.

The audience is teams shipping agents with side-effecting tools who already
run Flagsmith. Integration is about ten lines.

## 3. Architecture

```text
   agent loop
       | proposes tool(amount=49)
       v
  +-------------------------------------------------------+
  | @ts.tool wrapper                                      |
  |   identity from contextvar: user_id + traits          |
  +-----------------------------+-------------------------+
                                |
                                v
                    Flagsmith server SDK
                    get_identity_flags(user, traits)
                                |
              +-----------------+-----------------+
              |                                   |
        enabled = true                     enabled = false
              |                                   |
              v                                   v
     flag.value -> JSON policy          CapabilityDenied(flag_off)
     {"max_amount":50,                          no tool execution
      "require_approval":false}
              |
      +-------+--------+
      |                |
  require_approval   amount > max_amount
      |                |
      v                v
  approval_required  limit_exceeded
      |
      v
   tool function runs
      |
   write tool -> guardrail.observe(segment) -> trip
      |
      v
   PATCH /api/__future__/environments/{key}/features/{id}/
   GET same URL to verify read-back -> revoke event
      |
      v
   JSONL audit: decision · tool_call · policy_decision
                guardrail_check · revoke
```

### Flagsmith features doing real work

| Feature | Job in Toolsmith |
|---|---|
| Server SDK + identity traits | Per-user flag evaluation with segment targeting |
| Flag enabled state | Global kill switch and per-tool authority |
| Flag string value | JSON policy (`max_amount`, `require_approval`) |
| Flag reason | Provenance in the audit record (`segment:beta-testers`) |
| Segment override Admin API | Instant capability revocation, verified by read-back |

### Components

| Module | Responsibility |
|---|---|
| `core.py` | Tool registry, identity context, policy enforcement, audit |
| `flagsmith_backend.py` | The production backend: SDK reads, Admin API writes, `from_env()` |
| `backends.py` | `OfflineBackend` — test double only, never a production peer |
| `guardrails.py` | `RepeatedWriteGuardrail` — reports trips, never revokes |
| `recorder.py` | `MemoryRecorder` and `JsonlRecorder` |
| `cli.py` | CLI commands |
| `tui.py` | Live authority board |

### Decision reasons

| Reason | Meaning |
|---|---|
| `allowed` | Flag on, policy present, no approval required, within limits |
| `flag_off` | The flag is off for this identity |
| `policy_missing` | Write tool enabled but its flag carries no JSON policy |
| `approval_required` | `require_approval` is true in the flag value |
| `limit_exceeded` | The `amount` argument exceeds `max_amount` from the flag value |
| `backend_error` | Flagsmith unreachable; fail closed |

## 4. Install

```bash
pip install -e .
pip install -e '.[dashboard]'   # optional terminal dashboard
```

Python 3.10+.

## 5. Run it

### One command (recommended)

```bash
docker compose up --build
```

This starts self-hosted Flagsmith on port 8009, seeds the project with two
flags and two segments, and runs `examples/support_agent.py` against the live
instance. Expected output:

```text
[beta-user] order 1042 is in transit
[beta-user] sandbox refund 49 for 1042
[beta-user] sandbox refund 49 for 1042
[beta-user] 49 denied: flag_off
[beta-user] 500 denied: limit_exceeded
[free-user] 49 denied: flag_off
```

### Manual

```bash
docker compose -f infra/flagsmith/docker-compose.yml up -d
FLAGSMITH_URL=http://127.0.0.1:8009 \
FLAGSMITH_EMAIL=you@example.com \
FLAGSMITH_PASSWORD=your-password \
python scripts/seed_flagsmith.py
```

Then set the printed `FLAGSMITH_*` values in your environment:

```bash
export FLAGSMITH_API_URL=http://127.0.0.1:8009/api/v1/
export FLAGSMITH_SERVER_KEY=ser.xxx
export FLAGSMITH_ADMIN_TOKEN=...
export FLAGSMITH_ENVIRONMENT_KEY=...
export FLAGSMITH_WRITE_FEATURE_ID=2
export FLAGSMITH_BETA_SEGMENT_ID=1

toolsmith doctor
python examples/support_agent.py
```

### Dry run (tests and demos only)

```bash
python examples/support_agent.py --dry-run
```

This uses `OfflineBackend` and prints a warning. It is a test seam, not a
second way to run Toolsmith in production.

## 6. Wire it into an agent

```python
from toolsmith import (
    Toolsmith, JsonlRecorder, RepeatedWriteGuardrail,
)

# No backend argument: Toolsmith() requires live Flagsmith configuration.
ts = Toolsmith(recorder=JsonlRecorder("toolsmith.jsonl"))

guard = RepeatedWriteGuardrail(threshold=2, window_seconds=60)

@ts.tool(flag="agent_enabled")
def lookup_order(order_id: str) -> str:
    return f"order {order_id} is in transit"

@ts.tool(
    write=True,
    flag="agent_tool_write_access",   # enabled state + JSON policy live here
    guardrail=guard,
)
def issue_refund(order_id: str, amount: float) -> str:
    return f"sandbox refund {amount} for {order_id}"

with ts.as_user("beta-user", beta=True):
    issue_refund("1042", 49)
```

Use one flag per side-effecting tool when you need separate policies. The
decorator checks the flag, the policy and the limit before your function runs.

## 7. CLI

```bash
toolsmith doctor                       # health, SDK read, admin-write config
toolsmith status  --user beta-user --trait beta=true
toolsmith check   --user beta-user --trait beta=true --tool issue_refund
toolsmith revoke  --segment beta-testers
toolsmith restore
toolsmith replay  toolsmith.jsonl
toolsmith dashboard
```

`status` prints the policy and flag source next to each tool:

```text
tool               flag                       authority                policy (from flag value)
lookup_order       agent_enabled              allowed                  {}  [segment:beta-testers]
issue_refund       agent_tool_write_access    allowed                  {"max_amount": 50, "require_approval": false}  [segment:beta-testers]
```

`check` exits `1` on a denial, so it works in CI. `--json` gives
machine-readable output. `--dry-run` uses offline test state and warns.

### Dashboard

`toolsmith dashboard` shows tool, flag, authority, flag source and the live
JSON policy. `j`/`k` select, `r` revokes the segment override, `u` restores it,
`q` quits. It uses the same backend as the agent.

## 8. API reference

### `Toolsmith(backend=None, recorder=None)`

`backend` defaults to `FlagsmithBackend.from_env()`, which raises if
`FLAGSMITH_SERVER_KEY` is missing. There is no silent local fallback.

| Method | Description |
|---|---|
| `as_user(user_id, **traits)` | Bind an identity for tool calls |
| `tool(name=None, *, write=False, flag=None, segment="beta-testers", guardrail=None, require_policy=True)` | Gate a callable |
| `authorize(spec, identity)` | Return a `Decision` without running the tool |
| `specs()` | List registered tools |

`flag` defaults to `agent_tool_write_access` for write tools and
`agent_enabled` for read tools.

### Backends

- `FlagsmithBackend` — production. `from_env()` reads `FLAGSMITH_*`.
- `OfflineBackend` — tests and `--dry-run` only. Not exported as a public API.

Both implement `flag()`, `policy()`, `revoke()` and `restore()`.

### Other objects

- `RepeatedWriteGuardrail(threshold=2, window_seconds=60, name=..., clock=...)`
- `JsonlRecorder(path)` / `MemoryRecorder()`
- `CapabilityDenied` — raised before a denied tool runs; `.decision` has the reason, policy and flag source.

## 9. Tests and limits

```bash
pip install -e '.[dev]'
python -m pytest
```

The suite uses `OfflineBackend`, so it needs no Docker or credentials.

- **In-process enforcement.** A compromised agent process can bypass it; keep tool credentials scoped.
- **Remote evaluation.** Each read goes to Flagsmith, so a verified override is visible on the next call. Local-evaluation SDKs poll; real-time SSE needs an Enterprise plan.
- **Experimental API surface.** Flagsmith documents `/api/__future__/` update endpoints as experimental but intended to become canonical. Toolsmith uses the consolidated `PATCH`, not the older `create-segment-override` endpoint, which fails on v2 feature versioning.
- **No HTTP/MCP proxy in this version.** Only decorated Python callables are gated.
- **`require_policy=True` by default for write tools.** No JSON policy means no execution.

## 10. References

Flagsmith:

- [Server-side SDKs](https://docs.flagsmith.com/integrating-with-flagsmith/sdks/server-side)
- [API overview: Flags API vs Management API](https://docs.flagsmith.com/integrating-with-flagsmith/flagsmith-api-overview)
- [Experimental flag update endpoints](https://docs.flagsmith.com/managing-flags/updating-flags)
- [Real-time flag updates](https://docs.flagsmith.com/performance/real-time-flags)
- [MCP server](https://docs.flagsmith.com/integrating-with-flagsmith/mcp-server)

Agent tooling:

- [OpenAI Agents SDK — tool guardrails](https://openai.github.io/openai-agents-python/guardrails/)
- [LangChain — `wrap_tool_call` middleware](https://reference.langchain.com/python/langchain/agents/middleware/types/wrap_tool_call)
- [Feature flags for AI agent tools (Featureflow)](https://www.featureflow.com/blog/feature-flags-ai-agent-tools)

Related approaches (not dependencies):

- [Veto](https://github.com/PlawIO/veto)
- [ToolBoundary](https://github.com/Jaycubic/toolboundary)
- [OLO ToolGate](https://github.com/olo-labs/olo-toolgate)

## 11. License

MIT
