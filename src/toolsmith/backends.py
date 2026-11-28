"""Backends: the real Flagsmith adapter and an offline one for tests."""

from __future__ import annotations

from .flagsmith_backend import FlagValue


class StaticBackend:
    """An in-memory flag source. Zero config, useful for tests and examples."""

    def __init__(
        self,
        flags: dict[str, bool | str] | None = None,
        segment_name: str = "beta-testers",
    ) -> None:
        self.flags = dict(flags or {})
        self.segment_name = segment_name
        self.revoked: list[str] = []

    def flag(self, user_id: str, traits: dict, name: str) -> FlagValue:
        raw = self.flags.get(name, False)
        if isinstance(raw, bool):
            value = "true" if raw else "false"
        else:
            value = str(raw)
        return FlagValue(enabled=bool(raw), value=value, source="static")

    def revoke(self, segment: str) -> bool:
        if segment != self.segment_name:
            return False
        self.flags["agent_tool_write_access"] = False
        self.revoked.append(segment)
        return True

    def restore(self) -> bool:
        self.flags["agent_tool_write_access"] = True
        return True
