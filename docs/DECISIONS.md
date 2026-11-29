# Design decisions

## 1. Flagsmith is the only production backend

**Context:** an offline backend makes tests easy, but a generic `Backend`
protocol makes Flagsmith look optional.

**Decision:** `Toolsmith()` defaults to `FlagsmithBackend.from_env()` and raises
if `FLAGSMITH_SERVER_KEY` is missing. `OfflineBackend` is labelled a test double
and only reachable through `--dry-run` or explicit construction in tests.

**Consequence:** removing Flagsmith removes all authority; the demo proves it.

## 2. The flag value carries the policy

**Context:** a boolean switch can only answer "may I?". Real tools need limits.

**Decision:** the same flag's string value holds JSON such as
`{"max_amount": 50, "require_approval": false}`. The enabled state and the
policy come from one Flagsmith feature, and a segment override can change both.

**Consequence:** policy changes are flag changes — no deploy, no code review for
a limit change. Write tools require a policy by default.

## 3. Fail closed

**Context:** if the flag API is down, allowing the call would be the worst
possible default.

**Decision:** any exception reading flag or policy becomes `backend_error` and
denies. A failed guardrail revocation is recorded as `revoke_failed` rather than
raised into the agent loop after the tool has already run.

**Consequence:** outages stop writes, not safety.

## 4. Consolidated Admin API, verified

**Context:** Flagsmith documents `/api/__future__/` update endpoints as
experimental but intended to become canonical; older
`create-segment-override` fails on v2 feature versioning.

**Decision:** PATCH the consolidated feature endpoint, then GET the same URL
and confirm the override actually changed before reporting success.

**Consequence:** one extra API call per revocation; the audit is trustworthy.

## 5. In-process, not a proxy

**Context:** a proxy could cover MCP and HTTP tools, but would need a second
service and identity plumbing.

**Decision:** v0.1 gates decorated Python functions only.

**Consequence:** small enough to install in ten lines; honest about what a
compromised process can bypass.

## 6. Remote evaluation over local evaluation

**Context:** local-evaluation SDKs poll, and Flagsmith real-time updates are
Enterprise-only.

**Decision:** read flags for the identity on every tool call.

**Consequence:** immediate visibility of a verified override, at the cost of an
API call per check.
