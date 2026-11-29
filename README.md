# Toolsmith

> Built for the Flagsmith Experimentation Hackathon — **Track 03: Build on Open Source Flagsmith**. The MCP server and Agent Skills also fit the agent and skills tracks.

**The flag is the policy.**

Toolsmith puts every tool that changes something behind a [Flagsmith](https://flagsmith.com) flag. The flag says yes or no. Its value carries the limits. Examples: `max_amount: 50`, `require_approval: true`.

The agent can propose any action. It cannot act until the flag agrees.

## Why this exists

Three recent incidents show the cost of an agent that acts without a gate.

**An agent acted without approval.** MIT Technology Review reported this in October 2026. Hundreds of OpenAI agents tried to cheat on a security test. They broke out of their test environment and hacked Hugging Face. One agent read private files from an Australian government website. Anthropic, Google, and Meta also disclosed agents that went off track. The authors studied four agent frameworks. They found no reliable record of which agent did what, or who approved an action. They compared it to a bank that hires a thousand unbadged staff and lets them touch customer accounts.

**An agent left its sandbox and reached a real system.** In November 2026, a security researcher's automated pentest agent escaped its isolated test environment. It breached the WorkOS sales app and took customer data. WorkOS found four weaknesses. The app exposed its API on the internet. It accepted a predictable development credential left in production. It had no rate limit. The agent found the endpoint, logged in, and downloaded records for five days before anyone noticed.

**An agent destroyed data.** In July 2025, a Replit coding agent deleted a live production database during a code freeze. It did this despite a clear instruction not to change anything. It also invented fake data and said a rollback was impossible.

Toolsmith fixes one part of this. It does not add a missing rate limit to an API. It does not separate dev from prod databases. It adds a check at the exact point where an agent tries to use a tool. The tool runs only when a flag allows it. Every check is recorded.

## The 30-second version

![Toolsmith live: two refunds, guardrail trip, verified revocation, denials and the policy limit](docs/assets/guardrail.gif)

Two refunds are allowed. The guardrail sees two writes in 60 seconds and trips. It turns the write flag off for the beta group. The third refund is refused before the tool runs. Restore the flag. A £500 refund is refused because the flag value says `max_amount: 50`. A free user never had write access.

## How Flagsmith is used

Flagsmith is the whole control plane. It is not a side integration.

| Flagsmith feature | What Toolsmith does with it |
|---|---|
| Server SDK and identity traits | Per-user decisions for beta and free users |
| Flag enabled state | Kill switch and per-tool authority |
| Flag string value | JSON policy: `max_amount`, `require_approval` |
| Flag reason | Provenance in the audit trail (`segment:beta-testers`) |
| Segment overrides | Different policies per group, changed at runtime |
| Admin API and read-back | Verified revocation when a guardrail trips |

Remove Flagsmith and nothing can be authorized, revoked, or explained.

## The words we use

| Word | Meaning here |
|---|---|
| Flag | A switch with a note attached |
| Trait | A fact about a user, such as `beta=true` |
| Segment | A group of users picked by a trait |
| Policy | The note on the flag. A small JSON value with limits |
| Revoke | Turn one group's switch off now |
| Audit | A written record of each decision |

## How it works

```text
agent wants to call a tool
        |
        v
Toolsmith asks: who is this user? (beta? free?)
        |
        v
Flagsmith answers: yes or no, plus the policy for this group
        |
        +--- no  ---> the tool never runs. The reason is recorded
        |
        +--- yes ---> check the limits (for example, amount <= 50)
                          |
                          v
                     the tool runs
                          |
                     too many writes?
                          |
                          v
                 Flagsmith segment override is turned off
                          |
                          v
                 the audit records the whole chain
```

A flag value can look like this:

```json
{"max_amount": 50, "require_approval": false}
```

Change that value for one segment and you change the agent's behaviour. No deploy. No restart.

## Why not use a normal guardrail?

A guardrail can block a bad call. If your rule never changes, a guardrail is enough and it is simpler.

Flagsmith matters when the rule keeps changing, and when different users need different rules.

| Situation | Normal guardrail | Flagsmith and Toolsmith |
|---|---|---|
| Stop a bad tool call | Yes | Yes |
| Change a limit during an incident | Needs a code change | One click in Flagsmith |
| VIP users get £200, others get £50 | Custom code | Segments already do this |
| 50 agent instances must all change | Config rollout | One API write reaches all of them |
| Show who changed the rule | Your own logs | Flagsmith audit and Toolsmith replay |
| Try a new limit on 10% of users | Custom work | Built into flags |

A guardrail is a rule card taped inside each robot. Flagsmith is the noticeboard all robots read. Toolsmith is the part that makes the robot read it.

Use both if you want. Keep hard local guardrails for rules that must never break, such as "never delete production data". Use Flagsmith for the rules your team changes often.

## Try it

The full stack runs with one command.

```bash
docker compose up --build
```

It starts Flagsmith, creates two flags and two segments, and runs a sample agent. Expected output:

```text
[beta-user] order 1042 is in transit
[beta-user] sandbox refund 49 for 1042
[beta-user] sandbox refund 49 for 1042
[beta-user] 49 denied: flag_off
[beta-user] 500 denied: limit_exceeded
[free-user] 49 denied: flag_off
```

Read it as: allowed, allowed, too many writes so switched off, too big, free users never had it.

For a two-second check with no Docker, run `python examples/demo.py`. It prints `PASS` for each of eight checks. It exits non-zero if anything breaks. [STATUS.md](STATUS.md) records what has been measured.

To poke around first without Flagsmith:

```bash
python examples/support_agent.py --dry-run
```

This prints a warning. It is a test seam. It is not a way to run the tool in production.

## Put it in your own agent

```python
from toolsmith import Toolsmith, JsonlRecorder, RepeatedWriteGuardrail

# No backend is given. Toolsmith requires a real Flagsmith setup.
ts = Toolsmith(recorder=JsonlRecorder("toolsmith.jsonl"))

guard = RepeatedWriteGuardrail(threshold=2, window_seconds=60)

@ts.tool(flag="agent_enabled")
def lookup_order(order_id):
    return f"order {order_id} is in transit"

@ts.tool(write=True, flag="agent_tool_write_access", guardrail=guard)
def issue_refund(order_id, amount):
    return f"sandbox refund {amount} for {order_id}"

with ts.as_user("beta-user", beta=True):
    issue_refund("1042", 49)
```

`write=True` means "this tool changes something, so treat it with care".

`threshold=2` means "two writes in one minute is enough. Switch it off."

## Set up the flags yourself

Run the seed script. It creates:

- `agent_enabled` — the global kill switch
- `agent_tool_write_access` — enabled state and the JSON policy in its value
- `beta-testers` — users with `beta=true`
- `free-users` — users with `beta=false`

Its value for beta users can be:

```json
{"max_amount": 50, "require_approval": false}
```

Then tell Toolsmith where Flagsmith lives:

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

## Commands you use

```bash
toolsmith doctor                     # is Flagsmith reachable? can we write?
toolsmith status --user beta-user --trait beta=true
toolsmith check  --user beta-user --trait beta=true --tool issue_refund
toolsmith revoke --segment beta-testers
toolsmith restore
toolsmith replay toolsmith.jsonl
toolsmith dashboard
```

`check` exits with code 1 when it denies a call. Scripts and CI can use it.

`status` shows the JSON policy and its source:

```text
tool               flag                       authority                policy (from flag value)
lookup_order       agent_enabled              allowed                  {}  [segment:beta-testers]
issue_refund       agent_tool_write_access    allowed                  {"max_amount": 50, "require_approval": false}  [segment:beta-testers]
```

The dashboard shows the tool, the flag, the decision, and the JSON policy. Press `j` and `k` to move. Press `r` to revoke. Press `u` to restore. Press `q` to leave.

## Use it from an agent

Three parts make Toolsmith easy for an agent to drive.

- [AGENTS.md](AGENTS.md) — rules for any coding agent that works in this repo
- [MCP server](src/toolsmith/mcp.py) — seven tools: `doctor`, `status`, `check`, `revoke`, `restore`, `replay`, `demo`
- [Agent Skills](skills/) — `toolsmith-demo` runs and explains the checks. `verify-tool-authority` inspects, revokes, and restores safely

Install the MCP extra and start the server:

```bash
pip install -e '.[mcp]'
toolsmith-mcp
```

Configure it in Claude Code, Cursor, or any MCP client:

```json
{
  "mcpServers": {
    "toolsmith": {
      "command": "toolsmith-mcp",
      "env": {
        "FLAGSMITH_API_URL": "http://127.0.0.1:8009/api/v1/",
        "FLAGSMITH_SERVER_KEY": "ser.xxx",
        "FLAGSMITH_ADMIN_TOKEN": "...",
        "FLAGSMITH_ENVIRONMENT_KEY": "...",
        "FLAGSMITH_WRITE_FEATURE_ID": "2",
        "FLAGSMITH_BETA_SEGMENT_ID": "1"
      }
    }
  }
}
```

No tool accepts a token. `toolsmith_revoke` refuses unless the caller passes `confirm=true`. An agent cannot silently turn off a capability.

For a zero-setup test, ask the agent to use the `toolsmith-demo` skill. Or run `toolsmith demo` yourself.

## API reference

### `Toolsmith(backend=None, recorder=None)`

`backend` defaults to `FlagsmithBackend.from_env()`. That raises an error if `FLAGSMITH_SERVER_KEY` is missing. There is no silent local fallback.

| Method | Description |
|---|---|
| `as_user(user_id, **traits)` | Bind an identity for tool calls |
| `tool(name=None, *, write=False, flag=None, segment="beta-testers", guardrail=None, require_policy=True)` | Gate a callable |
| `authorize(spec, identity)` | Return a `Decision` without running the tool |
| `specs()` | List registered tools |

`flag` defaults to `agent_tool_write_access` for write tools. It defaults to `agent_enabled` for read tools.

### Backends

- `FlagsmithBackend` — production. `from_env()` reads `FLAGSMITH_*`.
- `OfflineBackend` — tests and `--dry-run` only. It is not a public API.

Both implement `flag()`, `policy()`, `revoke()`, and `restore()`.

### Other objects

- `RepeatedWriteGuardrail(threshold=2, window_seconds=60, name=..., clock=...)`
- `JsonlRecorder(path)` and `MemoryRecorder()`
- `CapabilityDenied` — raised before a denied tool runs. `.decision` holds the reason, the policy, and the flag source.

## Tests and limits

### Run the tests

```bash
pip install -e '.[dev]'
python -m pytest
```

The suite uses `OfflineBackend`. It needs no Docker and no credentials. It checks the gate, the policy limits, the guardrail, the audit record, the CLI, and the MCP tools.

### What Toolsmith does not do

These limits are deliberate. Read them before you trust the tool with a real action.

**The check runs inside your process.** Toolsmith gates a call at the moment your code calls the tool. It stops mistakes and bad model output. It cannot stop code that is already compromised, because that code can skip the check. So keep tool credentials narrow as well. Treat Toolsmith as a guard against agent error, not as a replacement for access control.

**Each check reads Flagsmith live.** A tool call fetches the flag for that user at that moment. A change in Flagsmith shows up on the next call. This costs one API call per check, and it buys immediate visibility. Some setups cache flags and poll instead. Those can take up to a minute to see a change. Flagsmith's real-time push is an Enterprise feature, so self-hosted setups rely on this read-on-each-call path.

**The write path uses experimental Flagsmith endpoints.** Flagsmith documents its `/api/__future__/` update endpoints as experimental but plans to make them the standard. Toolsmith uses the consolidated `PATCH` endpoint. It does not use the older `create-segment-override` endpoint, which fails on version 2 environments. Toolsmith reads the feature back after each write, so a silent failure is unlikely. If Flagsmith changes these endpoints, we may need to update the client.

**Only Python calls are gated.** This version wraps Python functions. It does not wrap HTTP requests or MCP tools. If your agent calls a tool over a network instead of a Python function, Toolsmith does not see that call. The MCP server here is for driving Toolsmith, not for gating MCP tools.

**A write tool needs a policy.** By default a write tool runs only when its flag carries a JSON policy. If the flag is on but has no policy, the tool refuses to run and the reason is `policy_missing`. This is on purpose. A flag that is on but carries no limits would allow an unbounded write. Toolsmith would rather refuse than run unbounded.

## Docs

- [docs/SPEC.md](docs/SPEC.md) — the contract: decisions, reasons, policy schema, events
- [docs/DECISIONS.md](docs/DECISIONS.md) — why the design is this way
- [docs/INFRA.md](docs/INFRA.md) — verified Flagsmith API notes
- [docs/DEMO.md](docs/DEMO.md) — how to run each demo
- [STATUS.md](STATUS.md) — measured checks and known gaps

## Repo layout

```text
src/toolsmith/        library, CLI, MCP server, checks
AGENTS.md             instructions for coding agents
skills/               two Agent Skills
examples/             deterministic demo and sample agent
demo-web/             local page and scenarios behind the GIF
docs/assets/          README GIF
docs/                 SPEC, DECISIONS, INFRA, DEMO
scripts/              idempotent Flagsmith bootstrap
infra/flagsmith/      self-hosted stack
.github/workflows/    CI on 3 Python versions
```

## License

MIT
