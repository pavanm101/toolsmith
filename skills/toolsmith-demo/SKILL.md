---
name: toolsmith-demo
description: Run Toolsmith's deterministic demo, interpret each PASS check, and optionally show the live Flagsmith scenario. Use when validating an installation or demonstrating that Flagsmith controls an agent's tools.
---

# Toolsmith demo

Goal: prove the gate works, then explain what each check means.

## 1. Deterministic check (no Docker, no credentials)

From the repository root:

```bash
python examples/demo.py
```

or:

```bash
toolsmith demo
```

Expected output:

```text
PASS  read tool works
PASS  guardrail revoked beta write
PASS  decision sequence
PASS  audit contains decision
PASS  audit contains tool_call
PASS  audit contains guardrail_check
PASS  audit contains revoke
PASS  audit contains policy_decision

13 audit events
```

A `FAIL` line or exit code 1 means stop and investigate. Check that the
package is installed (`pip install -e .`) and Python is 3.10+.

## 2. Explain the sequence

The expected decisions are:

`allowed, allowed, flag_off, limit_exceeded, flag_off`

- first two refunds: alpha users have write access with a £50 limit
- third: two writes in 60s tripped the guardrail, so the flag is off
- £500: flag restored, but the flag's JSON policy says `max_amount: 50`
- free user: never had write access

## 3. Optional live demo

```bash
docker compose down -v
docker compose up --build
```

Watch the agent container log. It should print the same sequence against a
fresh self-hosted Flagsmith. Then:

```bash
toolsmith doctor
toolsmith status --user beta-user --trait beta=true
```

`status` must show the policy coming from `segment:beta-testers`.

## 4. Report

State which checks passed, what the sequence means, and one sentence on why
Flagsmith is essential: no Flagsmith means no policy and no decision.
