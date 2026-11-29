# Toolsmith specification (v0.1)

## Scope

Toolsmith gates **Python callables** that an agent may execute. It is not an
HTTP proxy and does not wrap MCP tools in this version.

## Definitions

- **Identity** — `user_id` plus traits, bound with `with ts.as_user(user_id, **traits)`.
- **Tool** — a callable registered with `@ts.tool(...)`, with a name, a `write` marker, a flag name, a segment and an optional guardrail.
- **Policy** — a JSON object in the *value* of the tool's flag.
- **Decision** — `tool`, `user_id`, `flag`, `allowed`, `reason`, `policy`, `source`.

## Backend contract

A backend implements:

```python
flag(user_id: str, traits: dict, name: str) -> FlagValue
policy(user_id: str, traits: dict, name: str) -> dict
revoke(segment: str) -> bool
restore() -> bool
```

`FlagValue` is `enabled: bool`, `value: str | None`, `source: str`.

The production backend is `FlagsmithBackend`. `OfflineBackend` exists only for
tests and `--dry-run`.

## Decision algorithm

```text
1. read flag for (identity, flag name)
2. read JSON policy from that flag's value (write tools only)
3. if read fails                      -> deny: backend_error
4. if flag is off                     -> deny: flag_off
5. if policy["require_approval"]      -> deny: approval_required
6. if write and policy is empty       -> deny: policy_missing
7. otherwise                          -> allow
8. if allowed and write:
      bind the function signature; if "amount" exceeds policy["max_amount"]
                                     -> deny: limit_exceeded (before execution)
9. run the tool
10. if write: observe guardrail; on trip, revoke segment and verify
```

Unknown policy keys are ignored. `max_amount` is compared numerically with the
`amount` argument when the call binds one.

## Event types

| Event | Actor | Payload highlights |
|---|---|---|
| `decision` | gateway | tool, user, flag, allowed, reason, policy, source |
| `tool_call` | agent | tool, user, write |
| `policy_decision` | gateway | tool, reason, max_amount |
| `guardrail_check` | watcher | subject, attempts, threshold |
| `revoke` | watcher | segment, triggered_by, changed |
| `revoke_failed` | watcher | segment, error type |

Recorders append only; IDs increase across recorder instances reading the same file.

## Guarantees

- A denied tool never executes its function.
- Unreachable flag state denies; it never allows.
- A reported `revoke` means the admin API confirmed the override by read-back.
- Audit events are append-only JSONL (or in-memory for tests).

## Non-guarantees

- In-process enforcement only; a compromised process can bypass it.
- No human-approval UI; `require_approval` denies until something external approves.
- No argument policy except `amount` against `max_amount`.
- No MCP/HTTP tool proxy.

## Compatibility

Python 3.10+, `flagsmith` Python SDK 3.x–6.x, self-hosted Flagsmith using the
official Docker image.
