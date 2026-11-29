"""A keyboard-first board for live agent tool authority."""

from __future__ import annotations

import json
import os
import time

from rich.console import Console
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .core import Identity, Toolsmith, ToolSpec
from .flagsmith_backend import Backend

TOOLS = [
    ("lookup_order", "agent_enabled", "read"),
    ("issue_refund", "agent_tool_write_access", "write"),
]


def _read_key() -> str | None:
    if os.name == "nt":
        import msvcrt

        if msvcrt.kbhit():
            return msvcrt.getwch().lower()
        return None

    import select
    import sys
    import termios
    import tty

    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        if select.select([sys.stdin], [], [], 0)[0]:
            return sys.stdin.read(1).lower()
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
    return None


def dashboard(backend: Backend, *, user: str | None = None, interval: float = 2.0) -> None:
    """Show the tools registered in code and their live Flagsmith authority."""
    console = Console()
    toolsmith = Toolsmith(backend)
    identity = Identity(user or os.getenv("TOOLSMITH_USER", "beta-user"), {"beta": True})
    segment = getattr(backend, "segment_name", "beta-testers")
    selected = 0
    status = "ready"
    rows: list[tuple[str, str, str, str, bool, dict]] = []
    last_refresh = 0.0

    def refresh() -> None:
        nonlocal rows
        rows = []
        for name, flag, kind in TOOLS:
            decision = toolsmith.authorize(
                ToolSpec(name, kind == "write", flag, segment), identity
            )
            try:
                source = backend.flag(identity.user_id, identity.traits, flag).source
            except Exception:
                source = "unavailable"
            rows.append(
                (name, flag, decision.reason, source, decision.allowed, decision.policy)
            )

    def render() -> Panel:
        table = Table(box=None, expand=True, pad_edge=False)
        table.add_column("", width=2)
        table.add_column("TOOL", style="bold")
        table.add_column("FLAG")
        table.add_column("AUTHORITY")
        table.add_column("SOURCE")
        table.add_column("POLICY (flag value)")
        for index, (name, flag, reason, source, allowed, policy) in enumerate(rows):
            marker = ">" if index == selected else " "
            verdict = Text("allowed", style="green") if allowed else Text(f"denied · {reason}", style="red")
            table.add_row(marker, name, flag, verdict, source, json.dumps(policy))
        body = Table.grid(expand=True)
        body.add_row(table)
        body.add_row("")
        body.add_row(
            Text(
                f"  j/k select   r revoke '{segment}'   u restore   q quit     [{status}]",
                style="dim",
            )
        )
        return Panel(
            body,
            title=f"Toolsmith · {identity.user_id} · beta=true",
            subtitle="authority and policy from self-hosted Flagsmith",
            border_style="magenta",
            padding=(1, 1),
        )

    refresh()
    last_refresh = time.monotonic()
    with Live(console=console, screen=True, refresh_per_second=4, auto_refresh=False) as live:
        live.update(render())
        while True:
            key = _read_key()
            if key == "q":
                break
            if key in {"j", "k"}:
                selected = max(0, min(len(TOOLS) - 1, selected + (1 if key == "j" else -1)))
                status = f"selected {TOOLS[selected][0]}"
            elif key == "r":
                try:
                    changed = backend.revoke(segment)
                    status = "revoked" if changed else "no change"
                except Exception as exc:
                    status = f"revoke failed: {type(exc).__name__}"
                refresh()
            elif key == "u":
                try:
                    changed = backend.restore()
                    status = "restored" if changed else "no change"
                except Exception as exc:
                    status = f"restore failed: {type(exc).__name__}"
                refresh()

            now = time.monotonic()
            if now - last_refresh >= interval:
                refresh()
                last_refresh = now
            live.update(render())
            time.sleep(0.12)
