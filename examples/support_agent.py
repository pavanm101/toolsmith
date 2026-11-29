"""A support agent whose tool authority and policy come from Flagsmith.

Default: reads live flags from self-hosted Flagsmith (FLAGSMITH_* env vars).
Dry run: python examples/support_agent.py --dry-run
"""

from __future__ import annotations

import argparse
import os
import sys

from toolsmith import (
    CapabilityDenied,
    FlagsmithBackend,
    JsonlRecorder,
    RepeatedWriteGuardrail,
    Toolsmith,
)
from toolsmith.backends import OfflineBackend

DEMO_POLICY = {"max_amount": 50, "require_approval": False}


def build_backend(dry_run: bool):
    if dry_run:
        print("warning: --dry-run uses offline test state, not Flagsmith", file=sys.stderr)
        return OfflineBackend(
            {"agent_enabled": True, "agent_tool_write_access": True},
            {"agent_tool_write_access": DEMO_POLICY},
        )
    return FlagsmithBackend.from_env()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", "--local", dest="dry_run", action="store_true")
    parser.add_argument("--audit", default="toolsmith.jsonl")
    args = parser.parse_args()

    backend = build_backend(args.dry_run)
    ts = Toolsmith(backend, recorder=JsonlRecorder(args.audit))
    guard = RepeatedWriteGuardrail(threshold=2, window_seconds=60)

    @ts.tool(flag="agent_enabled")
    def lookup_order(order_id: str) -> str:
        return f"order {order_id} is in transit"

    @ts.tool(write=True, flag="agent_tool_write_access", guardrail=guard)
    def issue_refund(order_id: str, amount: float) -> str:
        return f"sandbox refund {amount} for {order_id}"

    def ask(user: str, beta: bool, amount: float) -> None:
        with ts.as_user(user, beta=beta):
            try:
                print(f"[{user}] {issue_refund('1042', amount)}")
            except CapabilityDenied as exc:
                print(f"[{user}] {amount} denied: {exc.decision.reason}")

    print("--- beta user, live Flagsmith policy ---")
    with ts.as_user("beta-user", beta=True):
        print(f"[beta-user] {lookup_order('1042')}")
    ask("beta-user", True, 49)
    ask("beta-user", True, 49)
    ask("beta-user", True, 49)   # guardrail revoked write access
    backend.restore()
    ask("beta-user", True, 500)  # flag is on again, but policy says max 50
    print("--- free user ---")
    ask("free-user", False, 49)
    print(f"audit: {args.audit}")


if __name__ == "__main__":
    main()
