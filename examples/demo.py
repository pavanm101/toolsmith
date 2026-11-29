"""Deterministic demo with assertions. No Flagsmith required.

Run from the repo root:

    python examples/demo.py

Every line is a check. The script exits 1 if any check fails.
"""

from __future__ import annotations

from toolsmith import CapabilityDenied, MemoryRecorder, RepeatedWriteGuardrail, Toolsmith
from toolsmith.backends import OfflineBackend

EXPECTED = ["allowed", "allowed", "flag_off", "limit_exceeded", "flag_off"]


def check(name: str, condition: bool) -> None:
    print(f"{'PASS' if condition else 'FAIL'}  {name}")
    if not condition:
        raise SystemExit(1)


def main() -> None:
    backend = OfflineBackend(
        {"agent_enabled": True, "agent_tool_write_access": True},
        {"agent_tool_write_access": {"max_amount": 50, "require_approval": False}},
    )
    recorder = MemoryRecorder()
    ts = Toolsmith(backend, recorder=recorder)
    guard = RepeatedWriteGuardrail(threshold=2, window_seconds=60)

    @ts.tool(flag="agent_enabled")
    def lookup_order(order_id: str) -> str:
        return f"order {order_id}"

    @ts.tool(write=True, flag="agent_tool_write_access", guardrail=guard)
    def issue_refund(amount: float) -> str:
        return f"refund {amount}"

    reasons: list[str] = []

    with ts.as_user("beta-user", beta=True):
        check("read tool works", lookup_order("1042") == "order 1042")

        for amount in (49, 49, 49):
            try:
                issue_refund(amount)
                reasons.append("allowed")
            except CapabilityDenied as exc:
                reasons.append(exc.decision.reason)

        check("guardrail revoked beta write", backend.flags["agent_tool_write_access"] is False)
        backend.restore()
        try:
            issue_refund(500)
            reasons.append("allowed")
        except CapabilityDenied as exc:
            reasons.append(exc.decision.reason)

    with ts.as_user("free-user", beta=False):
        try:
            issue_refund(49)
            reasons.append("allowed")
        except CapabilityDenied as exc:
            reasons.append(exc.decision.reason)

    check("decision sequence", reasons == EXPECTED)
    types = {event["type"] for event in recorder.events}
    for event_type in ("decision", "tool_call", "guardrail_check", "revoke", "policy_decision"):
        check(f"audit contains {event_type}", event_type in types)
    print(f"\n{len(recorder.events)} audit events, all checks passed")


if __name__ == "__main__":
    main()
