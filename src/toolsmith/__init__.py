"""Toolsmith — the flag is the policy for your AI agent's tools.

The model proposes a tool call. Flagsmith supplies the enabled state and the
JSON policy; Toolsmith enforces both and records the decision. Flagsmith is the
only production backend — without it there is no policy to enforce.
"""

from .core import CapabilityDenied, Decision, Identity, Toolsmith, ToolSpec
from .flagsmith_backend import Backend, FlagValue, FlagsmithBackend
from .guardrails import GuardrailTrip, RepeatedWriteGuardrail
from .recorder import JsonlRecorder, MemoryRecorder, Recorder

__all__ = [
    "Backend",
    "CapabilityDenied",
    "Decision",
    "FlagValue",
    "FlagsmithBackend",
    "GuardrailTrip",
    "Identity",
    "JsonlRecorder",
    "MemoryRecorder",
    "Recorder",
    "RepeatedWriteGuardrail",
    "ToolSpec",
    "Toolsmith",
]
