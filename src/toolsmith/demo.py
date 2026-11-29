"""Deterministic checks that need no Flagsmith and no Docker."""

from __future__ import annotations

from collections.abc import Callable

from .backends import OfflineBackend
from .core import CapabilityDenied, RepeatedWriteGuardrail, Toolsmith
from .recorder import MemoryRecorder

EXPECTED = ["allowed", "allowed", "flag_off", "limit_exceeded", "flag_off"]


def run_demo(out: Callable[[str], None] = print) -> int:
    """Run the offline scenario. Return 0 when every check passes."""
    backend = OfflineBackend(
        {"agent_enabled": True, "agent_tool_write_access": True},
        {"agent_tool_write_access": {"max_amount": 50, "require_approval": False}},
    )
    recorder = MemoryRecorder()
    ts = Toolsmith(backend, recorder=recorder)
    guard = RepeatedWriteGuardrail(threshold=2, window_seconds=60)

    def check(name: str, condition: bool) -> bool:
        out(f"{'PASS' if condition else 'FAIL'}  {name}")
        return condition

    ok = True

    @ts.tool(flag="agent_enabled")
    def lookup_order(order_id: str) -> str:
        return f"order {order_id}"

    @ts.tool(write=True, flag="agent_tool_write_access", guardrail=guard)
    def issue_refund(amount: float) -> str:
        return f"refund {amount}"

    reasons: list[str] = []
    with ts.as_user("beta-user", beta=True):
        ok &= check("read tool works", lookup_order("1042") == "order 1042")
        for amount in (49, 49, 49):
            try:
                issue_refund(amount)
                reasons.append("allowed")
            except CapabilityDenied as exc:
                reasons.append(exc.decision.reason)
        ok &= check("guardrail revoked beta write", backend.flags["agent_tool_write_access"] is False)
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

    ok &= check("decision sequence", reasons == EXPECTED)
    types = {event["type"] for event in recorder.events}
    for event_type in (
        "decision",
        "tool_call",
        "guardrail_check",
        "revoke",
        "policy_decision",
    ):
        ok &= check(f"audit contains {event_type}", event_type in types)

    out(f"\n{len(recorder.events)} audit events")
    return 0 if ok else 1
