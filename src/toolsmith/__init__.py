"""Toolsmith — feature flags for your AI agent's tools.

The model proposes a tool call. Toolsmith asks Flagsmith whether that tool is
allowed for this identity, and keeps the answer for the audit trail.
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
