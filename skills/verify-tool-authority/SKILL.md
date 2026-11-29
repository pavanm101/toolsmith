---
name: verify-tool-authority
description: Inspect what an identity may do through Toolsmith, safely revoke and restore a segment capability, and replay the audit chain. Use when checking a tool's live authority or responding to an agent incident.
---

# Verify tool authority

## Safety first

`revoke` changes a live Flagsmith segment override. Get explicit confirmation
from the user before running it. Prefer the MCP tool `toolsmith_revoke`, which
requires `confirm=true`.

## 1. Health

```bash
toolsmith doctor
```

Expect HTTP 200, a working SDK read, and admin writes configured. If the SDK
read fails, do not continue — Toolsmith fails closed.

## 2. Inspect

```bash
toolsmith status --user beta-user --trait beta=true
toolsmith check  --user beta-user --trait beta=true --tool issue_refund
```

Record the decision, the flag source, and the JSON policy. A `policy_missing`
or `backend_error` is a configuration problem, not a tool problem.

## 3. Revoke (only with confirmation)

```bash
toolsmith revoke --segment beta-testers
toolsmith check  --user beta-user --trait beta=true --tool issue_refund
```

The second call must deny with `flag_off`. The revoke is verified by read-back;
if it reports "no change", stop.

## 4. Restore

```bash
toolsmith restore
toolsmith check --user beta-user --trait beta=true --tool issue_refund
```

## 5. Replay

```bash
toolsmith replay toolsmith.jsonl
```

The chain should read like
`issue_refund:allowed -> revoke:beta-testers -> issue_refund:flag_off`.

Report the decision, who it applied to, which segment supplied the flag, and
whether the revoke was verified.
