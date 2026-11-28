"""A tiny support agent whose tools are governed by Flagsmith.

Run without Flagsmith:  python examples/support_agent.py --local
Run against Flagsmith:  python examples/support_agent.py  (with FLAGSMITH_* env set)
"""

from __future__ import annotations

import argparse
import os

from toolsmith import (
    CapabilityDenied,
    FlagsmithBackend,
    JsonlRecorder,
    RepeatedWriteGuardrail,
    Toolsmith,
)
from toolsmith.backends import StaticBackend


def build_backend(local: bool):
    if local:
        return StaticBackend(
            {
                "agent_enabled": True,
                "agent_tool_write_access": True,
                "agent_autonomy": "execute",
            }
        )
    return FlagsmithBackend(
        api_url=os.getenv("FLAGSMITH_API_URL", "http://127.0.0.1:8009/api/v1/"),
        server_key=os.getenv("FLAGSMITH_SERVER_KEY", ""),
        admin_token=os.getenv("FLAGSMITH_ADMIN_TOKEN"),
        environment_key=os.getenv("FLAGSMITH_ENVIRONMENT_KEY"),
        feature_id=int(os.getenv("FLAGSMITH_WRITE_FEATURE_ID", "0") or 0),
        segment_id=int(os.getenv("FLAGSMITH_BETA_SEGMENT_ID", "0") or 0),
        segment_name="beta-testers",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true")
    parser.add_argument("--audit", default="toolsmith.jsonl")
    args = parser.parse_args()

    backend = build_backend(args.local)
    ts = Toolsmith(backend, recorder=JsonlRecorder(args.audit))
    guard = RepeatedWriteGuardrail(threshold=2, window_seconds=60)

    @ts.tool(flag="agent_enabled")
    def lookup_order(order_id: str) -> str:
        return f"order {order_id} is in transit"

    @ts.tool(write=True, flag="agent_tool_write_access", guardrail=guard)
    def issue_refund(order_id: str, amount: float) -> str:
        return f"sandbox refund {amount} for {order_id}"

    def ask(user: str, beta: bool, message: str) -> None:
        with ts.as_user(user, beta=beta):
            try:
                if "status" in message:
                    print(f"[{user}] {lookup_order('1042')}")
                else:
                    print(f"[{user}] {issue_refund('1042', 49)}")
            except CapabilityDenied as exc:
                print(f"[{user}] denied: {exc.decision.reason}")

    print("--- beta user ---")
    ask("beta-user", True, "status")
    ask("beta-user", True, "refund")
    ask("beta-user", True, "refund")
    ask("beta-user", True, "refund")
    print("--- free user ---")
    ask("free-user", False, "refund")
    print(f"audit: {args.audit}")


if __name__ == "__main__":
    main()
