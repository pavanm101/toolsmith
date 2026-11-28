# Toolsmith

**Feature flags for your AI agent's tools.**

The model proposes a tool call. Toolsmith asks Flagsmith whether that tool is
allowed for this identity, right now — and records the answer. No new policy
language and no new control plane: the flags, segments and traits you already
run in Flagsmith are the boundary.

---

## 1. What it is

Toolsmith is a small Python tool with three surfaces:

| Surface | Purpose |
|---|---|
| `@ts.tool(...)` | Put any Python callable behind a Flagsmith flag |
| `toolsmith` CLI | Inspect an identity's tool authority, revoke it, replay the audit trail |
| `toolsmith dashboard` | Keyboard-first terminal board of live tool authority |

It ships with an offline backend so you can try it before running Flagsmith,
and a one-command Docker stack that runs a fresh self-hosted Flagsmith plus a
sample agent.

## 2. Why it is useful

A tool-calling agent turns a bad instruction into a real action: a refund, a
bulk email, a deleted record. The model's own judgement is not a security
boundary. Toolsmith makes the flag the boundary:

- **Runtime control, no deploy.** Turn a write tool off for a segment and the
  next call is refused. Nothing is restarted or retrained.
- **Identity-aware.** Authority is evaluated with the user's traits, so beta
  users can execute a tool while free users cannot.
- **Small surface.** One decorator around the tool you already wrote. There is
  no separate policy service to run and no YAML rules language to learn.
- **Verifiable.** Revocation writes a segment override through the Flagsmith
  admin API, reads the feature back, and only then reports success.
- **Explainable.** Every decision, call, guardrail check and revocation goes to
  a JSONL audit file. `toolsmith replay` prints the causal chain.
- **Fails closed.** If Flagsmith cannot be reached, the tool call is denied with
  reason `backend_error` instead of being silently allowed.

Teams shipping agents with side-effecting tools are the audience. If you already
use Flagsmith, Toolsmith is roughly ten lines of integration.

## 3. Architecture

```text
  agent loop
      |  proposes tool("issue_refund", amount=49)
      v
  +---------------------------------------------------+
  | @ts.tool wrapper                                  |
  |   identity from contextvar: user_id + traits      |
  +---------------------------+-----------------------+
                              |
                              v
                  Backend.flag(user, traits, flag)
                              |
                    Flagsmith server SDK
                    (remote evaluation, per identity)
                              |
              +---------------+---------------+
              |                               |
          allowed                          denied
              |                               |
              v                               v
     tool function runs            CapabilityDenied(reason)
              |                               |
    write tool -> guardrail          no tool execution
              |                               |
        trip -> Backend.revoke()
              |                               |
     PATCH /api/__future__/.../features/{id}/
     GET same URL to verify read-back
              |                               |
              +---------------+---------------+
                              v
                     JSONL audit trail
          decision · tool_call · guardrail_check · revoke
                              ^
                              |
                    toolsmith dashboard (TUI)
```

### Components

| Module | Responsibility |
|---|---|
| `core.py` | `Toolsmith` registry, identity context, tool wrapper, authorization |
| `flagsmith_backend.py` | SDK reads, Admin API writes, verified read-back, `doctor` data |
| `backends.py` | `StaticBackend` for offline use and tests |
| `guardrails.py` | `RepeatedWriteGuardrail` — reports trips, never revokes |
| `recorder.py` | `MemoryRecorder` and `JsonlRecorder` event sinks |
| `cli.py` | `doctor`, `status`, `check`, `revoke`, `restore`, `replay`, `dashboard` |
| `tui.py` | Rich-based live authority board with keyboard actions |

### Decision reasons

| Reason | Meaning |
|---|---|
| `allowed` | The flag is on and no approval is required |
| `flag_off` | The gating flag is off for this identity |
| `approval_required` | `agent_autonomy` is `suggest`; a human must approve the write |
| `backend_error` | Flagsmith was unreachable; the call is denied (fail closed) |

## 4. Install

```bash
pip install -e .
# optional, for the dashboard:
pip install -e '.[dashboard]'
```

Python 3.10+.

## 5. Quickstart — no Flagsmith needed

```python
from toolsmith import Toolsmith, RepeatedWriteGuardrail, MemoryRecorder
from toolsmith.backends import StaticBackend

ts = Toolsmith(
    StaticBackend({
        "agent_enabled": True,
        "agent_tool_write_access": True,
        "agent_autonomy": "execute",
    }),
    recorder=MemoryRecorder(),
)

write_guard = RepeatedWriteGuardrail(threshold=2, window_seconds=60)

@ts.tool(flag="agent_enabled")
def lookup_order(order_id: str) -> str:
    return f"order {order_id} is in transit"

@ts.tool(write=True, flag="agent_tool_write_access", guardrail=write_guard)
def issue_refund(amount: float) -> str:
    return f"sandbox refund of {amount}"

with ts.as_user("beta-user", beta=True):
    print(issue_refund(49))   # allowed
    print(issue_refund(49))   # allowed, guardrail trips, flag flips off
    print(issue_refund(49))   # CapabilityDenied: flag_off
```

Run the fuller version:

```bash
python examples/support_agent.py --local
```

## 6. Run against self-hosted Flagsmith

### One command

```bash
docker compose up --build
```

This starts self-hosted Flagsmith on port 8009, creates the organisation,
project, environment, flags and segments, writes the generated keys to a shared
volume, and runs `examples/support_agent.py` against the live instance.

### Manual

Start Flagsmith and seed it:

```bash
docker compose -f infra/flagsmith/docker-compose.yml up -d
FLAGSMITH_URL=http://127.0.0.1:8009 \
FLAGSMITH_EMAIL=you@example.com \
FLAGSMITH_PASSWORD=your-password \
python scripts/seed_flagsmith.py
```

Copy the printed values into your environment, then:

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

### CLI

```bash
toolsmith doctor                       # check Flagsmith health, SDK read, admin config
toolsmith status  --user beta-user --trait beta=true
toolsmith check   --user beta-user --trait beta=true --tool issue_refund
toolsmith revoke  --segment beta-testers
toolsmith restore
toolsmith replay  toolsmith.jsonl
toolsmith dashboard
```

`check` exits `1` on a denial, so it works in CI. `--local` switches any command
to the offline backend. `--json` gives machine-readable output for `status` and
`check`.

### Dashboard

`toolsmith dashboard` opens a live board of tool, flag, authority and flag
source. `j`/`k` select, `r` revokes the segment override, `u` restores it, `q`
quits. It reads the same backend as your agent, so what you see is what the
agent enforces.

## 7. API reference

### `Toolsmith(backend, recorder=None)`

| Method | Description |
|---|---|
| `as_user(user_id, **traits)` | Context manager binding an identity for tool calls |
| `tool(name=None, *, write=False, flag=None, segment="beta-testers", guardrail=None)` | Decorator that gates a callable |
| `authorize(spec, identity)` | Returns a `Decision` without executing the tool |
| `specs()` | Lists registered tools |

`flag` defaults to `agent_tool_write_access` for write tools and
`agent_enabled` for read tools.

### Backends

- `FlagsmithBackend(api_url, server_key, admin_token, environment_key, feature_id, segment_id, segment_name)` — real Flagsmith.
- `StaticBackend(flags, segment_name)` — in-memory, for tests and examples.

Both implement `flag(user_id, traits, name)`, `revoke(segment)` and `restore()`.

### Guardrails and recorders

- `RepeatedWriteGuardrail(threshold=2, window_seconds=60, name=..., clock=...)` — `observe(subject)` returns an `Observation` with an optional `GuardrailTrip`.
- `JsonlRecorder(path)` and `MemoryRecorder()` — `record(event_type, actor, payload)`.

### Exceptions

`CapabilityDenied` is raised before a denied tool runs. It carries the full
`Decision` on `.decision`.

## 8. Tests

```bash
pip install -e '.[dev]'
python -m pytest
```

The suite uses `StaticBackend`, so it needs no Docker or credentials.

## 9. Design decisions and limits

- **In-process enforcement.** Toolsmith stops mistakes and bad model output. A
  compromised agent process can bypass it; keep tool credentials scoped.
- **Remote evaluation.** Each read goes to the Flagsmith API for the identity,
  so a verified override is visible on the next call. Local-evaluation SDKs
  poll and can lag; real-time SSE updates are an Enterprise feature.
- **Experimental API surface.** Flagsmith documents `/api/__future__/` update
  endpoints as experimental but intended to become canonical. Toolsmith uses
  the consolidated `PATCH`, not the older `create-segment-override` endpoint,
  which fails on environments with v2 feature versioning.
- **No HTTP/MCP proxy in this version.** Only Python callables decorated with
  `@ts.tool` are gated.
- **One gating flag per tool.** There is no rules engine. If you need argument
  limits or approvals, express them in your tool or in a segment override value.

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

- [Veto — policy runtime for tool calls](https://github.com/PlawIO/veto)
- [ToolBoundary — local tool-call authorization](https://github.com/Jaycubic/toolboundary)
- [OLO ToolGate — MCP governance gateway](https://github.com/olo-labs/olo-toolgate)

## 11. License

MIT
