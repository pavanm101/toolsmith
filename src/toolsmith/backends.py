"""Offline test double.

This is deliberately *not* a production alternative: Toolsmith's real backend
is Flagsmith. The offline backend exists so tests and a 30-second dry run can
exercise the decorator without a running Flagsmith instance.
"""

from __future__ import annotations

import json

from .flagsmith_backend import FlagValue


class OfflineBackend:
    """In-memory flags and policy values. Test and demo seam only."""

    def __init__(
        self,
        flags: dict[str, bool | str] | None = None,
        policies: dict[str, dict] | None = None,
        segment_name: str = "beta-testers",
    ) -> None:
        self.flags = dict(flags or {})
        self.policies = dict(policies or {})
        self.segment_name = segment_name
        self.revoked: list[str] = []

    def flag(self, user_id: str, traits: dict, name: str) -> FlagValue:
        if name == "agent_tool_write_access" and not traits.get("beta"):
            return FlagValue(False, None, "offline-segment:free-users")
        raw = self.flags.get(name, False)
        value = ("true" if raw else "false") if isinstance(raw, bool) else str(raw)
        return FlagValue(enabled=bool(raw), value=value, source="offline-segment:beta-testers")

    def policy(self, user_id: str, traits: dict, name: str) -> dict:
        if name == "agent_tool_write_access" and not traits.get("beta"):
            return {}
        return dict(self.policies.get(name, {}))

    def revoke(self, segment: str) -> bool:
        if segment != self.segment_name:
            return False
        self.flags["agent_tool_write_access"] = False
        self.revoked.append(segment)
        return True

    def restore(self) -> bool:
        self.flags["agent_tool_write_access"] = True
        return True


# Kept as an alias for older local examples; not part of the public API.
StaticBackend = OfflineBackend
