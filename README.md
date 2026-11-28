# Toolsmith

**Feature flags for your AI agent's tools.**

The model proposes a tool call. Toolsmith asks Flagsmith whether that tool is
allowed for this identity, right now — and keeps the answer. No new policy
language, no new control plane. The flags you already run are the boundary.

## Why this exists

A tool-calling agent can turn a bad instruction into an irreversible action:
a refund, a bulk email, a deleted record. Most guardrail projects solve that by
asking you to deploy another service and learn another rules engine.

Toolsmith is deliberately smaller:

- **One decorator** puts a tool behind a flag.
- **One CLI** tells you what an identity may do, and revokes a capability.
- **One dashboard** shows live tool authority and lets you flip it from the keyboard.
- **One Docker command** brings up self-hosted Flagsmith, seeds it, and runs a sample agent.

The policy lives in Flagsmith: flags, segments and identity traits you already
understand. Removing Flagsmith removes the enforcement.

## Install

```bash
pip install -e .
```

## First check in 60 seconds (no Flagsmith needed)

```python
from toolsmith import Toolsmith, RepeatedWriteGuardrail, MemoryRecorder
from toolsmith.backends import StaticBackend

backend = StaticBackend({
    "agent_enabled": True,
    "agent_tool_write_access": True,
    "agent_autonomy": "execute",
})
ts = Toolsmith(backend, recorder=MemoryRecorder())

write_guard = RepeatedWriteGuardrail(threshold=2, window_seconds=60)

@ts.tool(write=True, flag="agent_tool_write_access", guardrail=write_guard)
def issue_refund(amount: float) -> str:
    return f"sandbox refund of {amount}"

with ts.as_user("beta-user", beta=True):
    print(issue_refund(49))   # allowed
    print(issue_refund(49))   # allowed, guardrail trips, flag flips off
    print(issue_refund(49))   # CapabilityDenied: flag_off
```

Every decision, tool call, guardrail check and revocation goes to the recorder.

## Against a real Flagsmith

```python
from toolsmith import FlagsmithBackend, JsonlRecorder, Toolsmith

backend = FlagsmithBackend(
    api_url="http://127.0.0.1:8009/api/v1/",
    server_key="ser.xxx",
    admin_token="...",
    environment_key="...",
    feature_id=2,
    segment_id=1,
    segment_name="beta-testers",
)
ts = Toolsmith(backend, recorder=JsonlRecorder("toolsmith.jsonl"))
```

Reads use the Flagsmith server SDK for the identity's traits. Revocation PATCHes
the segment override through the admin API, then reads the feature back to
confirm the change before it is reported. No deploy, no restart, no retrain.

## Command line

```bash
toolsmith doctor                      # check SDK reads and admin write config
toolsmith status  --user beta-user --trait beta=true
toolsmith check   --user beta-user --trait beta=true --tool issue_refund
toolsmith revoke  --segment beta-testers
toolsmith restore
toolsmith replay  toolsmith.jsonl
```

`check` exits `1` on a denial, so it works in CI and scripts. All commands read
the same `FLAGSMITH_*` environment variables as the library.

## Dashboard

```bash
toolsmith dashboard
```

A terminal board of tool → flag → live value → source. Arrow keys select a
tool, `r` revokes its segment override, `u` restores it, `q` quits. This is an
agent-authority board, not a general-purpose flag manager: it only shows tools
registered in your code and the flags that gate them.

## Concepts

- **Identity** — `with ts.as_user("beta-user", beta=True)`, bound by contextvar.
- **Tool** — a Python callable plus a flag name and a `write` marker.
- **Decision** — `allowed` or a reason: `flag_off` or `approval_required`.
- **Guardrail** — reports a trip; Toolsmith performs and records the revoke.
- **Audit** — JSONL events that replay the chain from decision to revocation.

## Run the whole thing

```bash
docker compose up --build
```

That starts self-hosted Flagsmith, creates the demo flags and segments, and
runs the sample agent in `examples/support_agent.py`.

## What it does not do

- It is not a general policy engine. There is no rules language; the flag is the policy.
- It enforces in-process. A compromised agent process can bypass it — use scoped credentials too.
- It does not govern raw HTTP or MCP tool calls in this version.
- Flag reads use remote evaluation, so a verified override is visible on the next call. Local-evaluation SDKs poll and can lag; Flagsmith's real-time updates need an Enterprise plan.

Flagsmith's `/api/__future__/` update endpoints are documented as experimental
but intended to become canonical. Toolsmith uses the consolidated `PATCH`
surface, not the older `create-segment-override` endpoint, which fails on
environments with v2 feature versioning.

## Tests

```bash
pip install -e '.[dev]'
python -m pytest
```

## License

MIT
