# Toolsmith

[![CI](https://github.com/pavanm101/toolsmith/actions/workflows/ci.yml/badge.svg)](https://github.com/pavanm101/toolsmith/actions/workflows/ci.yml)
![tests](https://img.shields.io/badge/tests-17%20passed-brightgreen)
![python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue)
![license](https://img.shields.io/badge/license-MIT-blue)

> Built for the Flagsmith Experimentation Hackathon — **Track 03: Build on Open Source Flagsmith**. The MCP server and Agent Skills also fit the agent and skills tracks.

**The flag is the policy.**

Toolsmith lets a normal feature flag decide what an AI agent is allowed to do.
It uses [Flagsmith](https://flagsmith.com) as the rulebook: the flag says *yes
or no* **and** carries the limits — like "refund up to £50, no questions asked."

The agent can propose whatever it likes. It cannot act until the flag agrees.

---

## Picture this

A shop has a support agent in its help widget. The agent can look up orders and
issue refunds.

**A normal day:** someone says "my order is late, can I have £49 back?" The
agent asks the flag. The flag says yes, with a £50 limit. Refund issued.

**11am:** a strange message in a ticket tricks the agent into refunding over and
over. After two refunds in a minute, Toolsmith tells Flagsmith to switch write
access off for that group of users. The third refund is refused **before the
money moves**.

**11:02:** the support lead opens the dashboard, sees "write access: off",
reads the replay, fixes the bad ticket, and switches access back on. No deploy.
No developer paged.

**Black Friday:** the VIP group gets a £200 limit. Someone changes the flag
value in Flagsmith. The agent behaviour changes without a code release.

That is the whole idea in one story.

![Toolsmith live: two refunds, guardrail trip, verified revocation, denials and the policy limit](docs/assets/guardrail.gif)

## This has actually happened

Two public examples show why this matters.

**Replit, July 2025.** An AI coding assistant deleted a live production
database during a code freeze, even though the user had told it not to change
anything. It also invented fake data and said rollback was impossible. The
[AI Incident Database records it here](https://airisk.mit.edu/ai-incidents/1152-llm-driven-replit-agent-reportedly-executed)
and lists the causes: direct access to production data, no code-freeze
enforcement, no default access controls, and inadequate guardrails.

Toolsmith does not fix dev/prod separation. But it is aimed at the same failure
class: an agent with a destructive tool and nobody checking its authority at
the moment it acts. `drop_database` would be a write tool that is off by
default, and one flag write would stop it everywhere.

**Air Canada, 2024.** A chatbot told a customer he could claim a bereavement
refund after buying a full-price ticket. The airline refused, the customer
went to a tribunal, and the airline was held responsible for the chatbot's
words ([Moffatt v. Air Canada](https://en.wikipedia.org/wiki/Moffatt_v._Air_Canada)).

Toolsmith cannot stop a chatbot saying something wrong. But it does govern the
**action** that follows: a refund tool with a limit from a flag, a rule that can
require a human, and a replayable record of what was decided. When a company is
responsible for its agent, the audit trail matters.

## Why not just use a normal guardrail?

Honest answer: a guardrail can block a bad call. If your rule never changes,
a guardrail is simpler and fine.

Flagsmith matters when the rule keeps changing, and when different people need
different rules:

| Situation | Normal guardrail | Flagsmith + Toolsmith |
|---|---|---|
| Stop a bad tool call | Yes | Yes |
| Change a limit during an incident | Needs a code change | One click in Flagsmith |
| VIP users get £200, everyone else £50 | Custom code | Segments already do this |
| 50 agent instances must all change | Config rollout | One API write, all of them see it |
| Show who changed the rule | Your own logs | Flagsmith audit + Toolsmith replay |
| Try a new limit on 10% of users | Custom work | Built into flags |

A guardrail is a rule card taped inside each robot. Flagsmith is the noticeboard
all robots read. Toolsmith is the bit that makes the robot read it.

Use both if you want: hard local guardrails for "never delete production", and
Flagsmith for the rules your team changes all the time.

## What Toolsmith actually is

Three small things:

1. **A decorator** — `@ts.tool(...)` wraps a function your agent already has.
2. **A command line** — check what an identity may do, revoke it, replay what happened.
3. **A dashboard** — a live terminal board showing each tool, its flag, its rule and its state.

Everything runs through your self-hosted Flagsmith. There is no second service
to install and no new rules language to learn.

## How Flagsmith is used

Flagsmith is the whole control plane, not a decoration:

| Flagsmith feature | What Toolsmith does with it |
|---|---|
| Server SDK + identity traits | Per-user decisions for beta and free users |
| Flag enabled state | Kill switch and per-tool authority |
| Flag string value | JSON policy: `max_amount`, `require_approval` |
| Flag reason | Provenance in the audit trail (`segment:beta-testers`) |
| Segment overrides | Different policies per group, changed at runtime |
| Admin API + read-back | Verified revocation when a guardrail trips |

Remove Flagsmith and nothing can be authorized, revoked or explained.

## The words we use

| Word | Meaning here |
|---|---|
| Flag | A switch with a note attached |
| Trait | A fact about a user, e.g. `beta=true` |
| Segment | A group of users picked by a trait, e.g. "beta testers" |
| Policy | The note on the flag: a small JSON value with limits |
| Revoke | Turning one group's switch off, instantly |
| Audit | A written record of every decision |

## How it works

```text
agent wants to call a tool
        |
        v
Toolsmith asks: who is this user? (beta? free?)
        |
        v
Flagsmith says: yes/no + the policy for this group
        |
        +--- no  ---> tool never runs, reason recorded
        |
        +--- yes ---> check the limits (e.g. amount <= 50)
                          |
                          v
                     tool runs
                          |
                     too many writes?
                          |
                          v
                 Flagsmith segment override flipped off
                          |
                          v
                 replay file records the whole chain
```

A flag's value can look like this:

```json
{"max_amount": 50, "require_approval": false}
```

Change that value for one segment and you have changed the agent's behaviour.
No deploy, no restart.

## Try it

The fastest path is the whole stack in one command:

```bash
docker compose up --build
```

It starts Flagsmith, creates two flags and two segments, and runs a sample
agent. You should see:

```text
[beta-user] order 1042 is in transit
[beta-user] sandbox refund 49 for 1042
[beta-user] sandbox refund 49 for 1042
[beta-user] 49 denied: flag_off
[beta-user] 500 denied: limit_exceeded
[free-user] 49 denied: flag_off
```

Read that as: allowed, allowed, too many writes so switched off, too big,
free users never had it.

For a two-second check with no Docker, run `python examples/demo.py`. It prints
`PASS` for each of eight checks and exits non-zero if anything breaks.
[STATUS.md](STATUS.md) records what has actually been measured.

Want to poke around first without Flagsmith?

```bash
python examples/support_agent.py --dry-run
```

This prints a warning. It is a test seam, not a real way to run the tool.

## Put it in your own agent

```python
from toolsmith import Toolsmith, JsonlRecorder, RepeatedWriteGuardrail

# No backend given: Toolsmith requires a real Flagsmith setup.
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

`write=True` means "this tool changes something, so be careful with it."

`threshold=2` means "two writes in one minute is enough — switch it off."

## Set up the flags yourself

Run the seed script and it creates:

- `agent_enabled` — the big kill switch
- `agent_tool_write_access` — enabled state **plus** the JSON policy in its value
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

## Commands you will actually use

![Toolsmith revoke and restore a segment override, verified by read-back](docs/assets/authority.gif)

```bash
toolsmith doctor                     # is Flagsmith reachable? can we write?
toolsmith status --user beta-user --trait beta=true
toolsmith check  --user beta-user --trait beta=true --tool issue_refund
toolsmith revoke --segment beta-testers
toolsmith restore
toolsmith replay toolsmith.jsonl
toolsmith dashboard
```

`check` exits with code 1 when denied, so scripts and CI can use it.

The dashboard shows the tool, the flag, the decision and the JSON policy.
Press `j`/`k` to move, `r` to revoke, `u` to restore, `q` to leave.

## Where this shows up in real companies

**Customer support agents** (the kind you find in Intercom or Zendesk-style
widgets). They can look up orders and issue refunds. The flag decides who gets
refunds, how big, and when to stop the whole group.

**Internal IT helpers** in Slack. They can reset passwords and close tickets.
A flag can give one team "reset passwords" and keep "delete accounts" off for
everyone. If the bot starts resetting passwords in a loop, one flag write stops it.

**Finance agents** that draft invoices. "Send invoice" is a write tool. A flag
can require human approval above £1,000, and the limit changes with the policy,
not with a release.

**Coding agents** like Claude Code or Cursor. "Open a pull request" is fine;
"merge to production" is a write tool. A flag can allow merges only for a small
group, and instantly stop all merges during an incident.

The pattern is always the same: the model is quick and sometimes wrong, so a
rule it cannot argue with stands between it and the tool.

## Things to know before you trust it

- Toolsmith checks calls **inside your process**. A compromised process can skip
  the check. Keep tool credentials narrow too.
- Each check reads Flagsmith live, so a change is visible on the next call.
  Flagsmith's real-time updates are an Enterprise feature; local-evaluation
  SDKs poll and can lag.
- Write tools need a JSON policy. If the flag has no policy, the tool is denied
  with `policy_missing`.
- If Flagsmith cannot be reached, the tool is denied with `backend_error`.
  No guessing, no silent allow.
- This version gates Python functions only. There is no MCP or HTTP proxy yet.
- Flagsmith documents `/api/__future__/` update endpoints as experimental but
  intended to become the standard surface. Toolsmith uses the consolidated
  `PATCH`, not the older `create-segment-override` endpoint, which fails on
  version 2 environments.

## Use it from an agent

Three things make Toolsmith easy for an agent to drive:

- [AGENTS.md](AGENTS.md) — rules for any coding agent working in the repo
- [MCP server](src/toolsmith/mcp.py) — seven tools: `doctor`, `status`, `check`, `revoke`, `restore`, `replay`, `demo`
- [Agent Skills](skills/) — `toolsmith-demo` runs and explains the checks; `verify-tool-authority` inspects, revokes and restores safely

Install the MCP extra:

```bash
pip install -e '.[mcp]'
toolsmith-mcp          # stdio transport
```

Configure it in Claude Code, Cursor or any MCP client:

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

No tool accepts a token. `toolsmith_revoke` refuses unless `confirm=true` is
passed, so an agent cannot silently disable a capability.

For a zero-setup test, ask the agent to use the `toolsmith-demo` skill, or run
`toolsmith demo` yourself.

## Repo layout

```text
src/toolsmith/        library, CLI, MCP server, deterministic checks
AGENTS.md             instructions for coding agents
skills/               two Agent Skills for demo and authority checks
examples/             deterministic demo + sample agent
demo-web/             local page + agent-screenplay scenarios behind the GIFs
docs/assets/          README GIFs
docs/SPEC.md          exact contract, reasons and events
docs/DECISIONS.md     why the design is this way
docs/INFRA.md         verified Flagsmith API notes
docs/DEMO.md          how to run each demo
STATUS.md             measured checks and known gaps
scripts/              idempotent Flagsmith bootstrap
infra/flagsmith/      self-hosted stack
.github/workflows/    CI: tests + deterministic demo on 3 Python versions
```

## Read more

Flagsmith:

- [Server-side SDKs](https://docs.flagsmith.com/integrating-with-flagsmith/sdks/server-side)
- [Flags API vs Management API](https://docs.flagsmith.com/integrating-with-flagsmith/flagsmith-api-overview)
- [Experimental flag update endpoints](https://docs.flagsmith.com/managing-flags/updating-flags)
- [Real-time flag updates](https://docs.flagsmith.com/performance/real-time-flags)
- [MCP server](https://docs.flagsmith.com/integrating-with-flagsmith/mcp-server)

Agent tooling:

- [OpenAI Agents SDK — tool guardrails](https://openai.github.io/openai-agents-python/guardrails/)
- [LangChain — `wrap_tool_call` middleware](https://reference.langchain.com/python/langchain/agents/middleware/types/wrap_tool_call)
- [Feature flags for AI agent tools](https://www.featureflow.com/blog/feature-flags-ai-agent-tools)

Real incidents:

- [MIT AI Risk — Replit agent database deletion](https://airisk.mit.edu/ai-incidents/1152-llm-driven-replit-agent-reportedly-executed)
- [Moffatt v. Air Canada](https://en.wikipedia.org/wiki/Moffatt_v._Air_Canada)

Other approaches, not dependencies:

- [Veto](https://github.com/PlawIO/veto)
- [ToolBoundary](https://github.com/Jaycubic/toolboundary)
- [OLO ToolGate](https://github.com/olo-labs/olo-toolgate)

## Tests

```bash
pip install -e '.[dev]'
python -m pytest
```

They use an offline test backend, so no Docker or credentials are needed.

## License

MIT
