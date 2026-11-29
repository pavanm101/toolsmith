"""MCP server exposing Toolsmith to an agent.

Run with `toolsmith-mcp`. All Flagsmith credentials come from the environment;
no tool accepts a token. `revoke` requires an explicit confirmation.
"""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path

from .cli import DEFAULT_TOOLS, _parse_traits, main as cli_main
from .core import Identity, Toolsmith, ToolSpec
from .demo import run_demo
from .flagsmith_backend import FlagsmithBackend


def _backend():
    return FlagsmithBackend.from_env()


def _traits(value: str) -> dict:
    return _parse_traits([part.strip() for part in value.split(",") if part.strip()])


def _decision_text(tool: str, user: str, traits: str) -> str:
    try:
        backend = _backend()
    except Exception as exc:
        return f"error: {exc}"
    match = next((row for row in DEFAULT_TOOLS if row[0] == tool), None)
    if match is None:
        return f"error: unknown tool {tool!r}"
    _name, flag, write = match
    ts = Toolsmith(backend)
    decision = ts.authorize(ToolSpec(tool, write, flag, "beta-testers"), Identity(user, _traits(traits)))
    verdict = "allowed" if decision.allowed else f"denied ({decision.reason})"
    return (
        f"{tool}: {verdict}\n"
        f"flag={flag} source={decision.source} policy={json.dumps(decision.policy)}"
    )


def doctor() -> str:
    """Check Flagsmith health, SDK reads and admin-write configuration."""
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = cli_main(["doctor"])
    return buffer.getvalue().strip() + f"\nexit={code}"


def status(user: str = "beta-user", traits: str = "beta=true") -> str:
    """Show live authority and flag policy for one identity."""
    lines = []
    for name, _flag, _write in DEFAULT_TOOLS:
        lines.append(_decision_text(name, user, traits))
    return "\n\n".join(lines)


def check(tool: str, user: str = "beta-user", traits: str = "beta=true") -> str:
    """Authorize one tool call without executing it."""
    return _decision_text(tool, user, traits)


def revoke(segment: str = "beta-testers", confirm: bool = False) -> str:
    """Turn a segment override off. Requires confirm=true."""
    if not confirm:
        return "Refusing: set confirm=true to revoke a capability."
    try:
        changed = _backend().revoke(segment)
    except Exception as exc:
        return f"revoke failed: {type(exc).__name__}: {exc}"
    return f"segment {segment}: {'revoked and verified' if changed else 'no change'}"


def restore() -> str:
    """Turn the configured segment override back on."""
    try:
        changed = _backend().restore()
    except Exception as exc:
        return f"restore failed: {type(exc).__name__}: {exc}"
    return "override restored and verified" if changed else "no change"


def replay(path: str) -> str:
    """Summarise a JSONL audit file as a causal chain."""
    if not Path(path).exists():
        return f"error: no such file: {path}"
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = cli_main(["replay", path])
    return buffer.getvalue().strip() + f"\nexit={code}"


def demo() -> str:
    """Run the deterministic offline demo and return its PASS lines."""
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = run_demo()
    return buffer.getvalue().strip() + f"\nexit={code}"


def build_server():
    """Build the MCP server. Imports the SDK only when actually needed."""
    from mcp.server.mcpserver import MCPServer

    server = MCPServer(
        name="toolsmith",
        instructions=(
            "Toolsmith gates agent tools with self-hosted Flagsmith. "
            "Use doctor/status/check to inspect authority, demo to verify the "
            "installation, and revoke only with explicit confirmation."
        ),
    )
    server.tool(name="toolsmith_doctor", description=doctor.__doc__)(doctor)
    server.tool(name="toolsmith_status", description=status.__doc__)(status)
    server.tool(name="toolsmith_check", description=check.__doc__)(check)
    server.tool(name="toolsmith_revoke", description=revoke.__doc__)(revoke)
    server.tool(name="toolsmith_restore", description=restore.__doc__)(restore)
    server.tool(name="toolsmith_replay", description=replay.__doc__)(replay)
    server.tool(name="toolsmith_demo", description=demo.__doc__)(demo)
    return server


def main() -> None:
    build_server().run("stdio")


if __name__ == "__main__":
    main()
