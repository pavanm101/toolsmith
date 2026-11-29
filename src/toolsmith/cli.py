"""The `toolsmith` command line."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import requests

from .backends import OfflineBackend
from .core import Identity, Toolsmith, ToolSpec
from .flagsmith_backend import FlagsmithBackend
from .recorder import JsonlRecorder

DEFAULT_TOOLS = [
    ("lookup_order", "agent_enabled", False),
    ("issue_refund", "agent_tool_write_access", True),
]


def _env(name: str, fallback: str | None = None) -> str | None:
    return os.getenv(name) or fallback


def _parse_traits(values: list[str]) -> dict:
    traits: dict[str, object] = {}
    for item in values:
        if "=" not in item:
            raise SystemExit(f"Trait must be KEY=VALUE, got {item!r}")
        key, raw = item.split("=", 1)
        lowered = raw.strip().lower()
        traits[key.strip()] = lowered == "true" if lowered in {"true", "false"} else raw.strip()
    return traits


def build_backend(args) -> FlagsmithBackend | OfflineBackend:
    if getattr(args, "dry_run", False):
        print("warning: --dry-run uses offline test state, not Flagsmith", file=sys.stderr)
        return OfflineBackend(
            {"agent_enabled": True, "agent_tool_write_access": True},
            {
                "agent_tool_write_access": {
                    "max_amount": 500,
                    "require_approval": False,
                }
            },
        )
    return FlagsmithBackend(
        api_url=args.api_url or _env("FLAGSMITH_API_URL", "http://127.0.0.1:8009/api/v1/"),
        server_key=args.server_key or _env("FLAGSMITH_SERVER_KEY") or "",
        admin_token=args.admin_token or _env("FLAGSMITH_ADMIN_TOKEN"),
        environment_key=args.environment_key or _env("FLAGSMITH_ENVIRONMENT_KEY"),
        feature_id=args.feature_id or int(_env("FLAGSMITH_WRITE_FEATURE_ID", "0") or 0),
        segment_id=args.segment_id or int(_env("FLAGSMITH_BETA_SEGMENT_ID", "0") or 0),
        segment_name=args.segment_name,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="toolsmith",
        description="The flag is the policy: Flagsmith-governed tools for AI agents.",
    )
    parser.add_argument(
        "--dry-run", "--local", dest="dry_run", action="store_true",
        help="Use offline test state (not Flagsmith). For demos and tests only.",
    )
    parser.add_argument("--api-url")
    parser.add_argument("--server-key")
    parser.add_argument("--admin-token")
    parser.add_argument("--environment-key")
    parser.add_argument("--feature-id", type=int)
    parser.add_argument("--segment-id", type=int)
    parser.add_argument("--segment-name", default="beta-testers")

    sub = parser.add_subparsers(dest="command", required=True)

    def identity(p: argparse.ArgumentParser) -> None:
        p.add_argument("--user", default="beta-user")
        p.add_argument("--trait", action="append", default=[], metavar="KEY=VALUE")

    doctor = sub.add_parser("doctor", help="Check SDK reads and admin-write configuration.")
    status = sub.add_parser("status", help="Show live tool authority for one identity.")
    identity(status)
    status.add_argument("--json", action="store_true")
    check = sub.add_parser("check", help="Authorize one tool. Exit 1 when denied.")
    identity(check)
    check.add_argument("--tool", required=True)
    check.add_argument("--json", action="store_true")
    revoke = sub.add_parser("revoke", help="Turn the segment override off.")
    revoke.add_argument("--segment")
    restore = sub.add_parser("restore", help="Turn the segment override back on.")
    replay = sub.add_parser("replay", help="Print the causal chain from a JSONL audit file.")
    replay.add_argument("path")
    sub.add_parser("dashboard", help="Open the live terminal dashboard.")
    sub.add_parser("demo", help="Run deterministic offline checks.")

    assert doctor is not None
    return parser


def _decision(backend, user: str, traits: dict, tool: str, flag: str, write: bool = False):
    ts = Toolsmith(backend)
    return ts.authorize(
        ToolSpec(tool, write, flag, "beta-testers"), Identity(user, traits)
    )


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "demo":
        from .demo import run_demo

        return run_demo()
    backend = build_backend(args)

    if args.command == "doctor":
        base = args.api_url or _env("FLAGSMITH_API_URL", "http://127.0.0.1:8009/api/v1/")
        root = base.split("/api/")[0].rstrip("/")
        if getattr(args, "dry_run", False):
            print("backend: offline test state")
            print("doctor: nothing to check in dry-run mode")
            return 0
        try:
            response = requests.get(f"{root}/api/v1/health/", timeout=5)
            print(f"flagsmith: HTTP {response.status_code} at {root}")
        except requests.RequestException as exc:
            print(f"flagsmith: unreachable ({exc})")
            return 1
        try:
            value = backend.flag("doctor-user", {}, "agent_enabled")
            print(f"sdk read:  agent_enabled={value.enabled} source={value.source}")
        except Exception as exc:
            print(f"sdk read:  failed ({exc})")
            return 1
        writes = all(
            [getattr(backend, "admin_token", None), getattr(backend, "environment_key", None),
             getattr(backend, "feature_id", None), getattr(backend, "segment_id", None)]
        )
        print(f"admin writes: {'configured' if writes else 'not configured (read-only)'}")
        return 0

    if args.command == "status":
        traits = _parse_traits(args.trait)
        rows = []
        for name, flag, write in DEFAULT_TOOLS:
            decision = _decision(backend, args.user, traits, name, flag, write)
            rows.append((name, flag, decision.allowed, decision.reason, decision.policy, decision.source))
        if args.json:
            print(json.dumps([{
                "tool": t, "flag": f, "allowed": a, "reason": r,
                "policy": p, "source": s
            } for t, f, a, r, p, s in rows], indent=2))
        else:
            print(f"user  {args.user}")
            print(f"traits {json.dumps(traits, sort_keys=True)}")
            print()
            print(f"{'tool':18} {'flag':26} {'authority':24} policy (from flag value)")
            for name, flag, allowed, reason, policy, source in rows:
                verdict = "allowed" if allowed else f"denied ({reason})"
                print(f"{name:18} {flag:26} {verdict:24} {json.dumps(policy)}  [{source}]")
        return 0

    if args.command == "check":
        traits = _parse_traits(args.trait)
        match = next((row for row in DEFAULT_TOOLS if row[0] == args.tool), None)
        flag = match[1] if match else "agent_enabled"
        write = match[2] if match else False
        decision = _decision(backend, args.user, traits, args.tool, flag, write)
        if args.json:
            print(json.dumps(decision.__dict__, indent=2))
        else:
            print(f"{args.tool}: {'allowed' if decision.allowed else 'denied'} ({decision.reason})")
        return 0 if decision.allowed else 1

    if args.command == "revoke":
        segment = args.segment or args.segment_name
        changed = backend.revoke(segment)
        print(f"segment {segment}: {'revoked' if changed else 'no change'}")
        return 0 if changed else 1

    if args.command == "restore":
        changed = backend.restore()
        print("segment override restored" if changed else "no change")
        return 0 if changed else 1

    if args.command == "replay":
        events = JsonlRecorder(Path(args.path)).read()
        chain = []
        for event in events:
            payload = event.get("payload", {})
            if event["type"] == "decision":
                chain.append(
                    f"{payload.get('tool')}:{payload.get('reason')}"
                )
            elif event["type"] == "revoke":
                chain.append(f"revoke:{payload.get('segment')}")
        print("  ->  ".join(chain) if chain else "no decisions recorded")
        print()
        for event in events:
            print(
                f"{event['id']:>3} {event['created_at']} "
                f"{event['type']:<16} {event['actor']}"
            )
        counts: dict[str, int] = {}
        for event in events:
            counts[event["type"]] = counts.get(event["type"], 0) + 1
        print("\n" + "  ".join(f"{k}={v}" for k, v in sorted(counts.items())))
        return 0

    if args.command == "dashboard":
        from .tui import dashboard

        dashboard(backend)
        return 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
