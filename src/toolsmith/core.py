"""The decorator that puts a tool behind a Flagsmith flag."""

from __future__ import annotations

import inspect
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import wraps
from typing import Any, Callable, Iterator

from .flagsmith_backend import Backend, FlagValue, FlagsmithBackend
from .guardrails import RepeatedWriteGuardrail
from .recorder import Recorder


@dataclass(frozen=True)
class Identity:
    user_id: str
    traits: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Decision:
    tool: str
    user_id: str
    flag: str
    allowed: bool
    reason: str
    policy: dict[str, Any] = field(default_factory=dict)
    source: str = ""


class CapabilityDenied(PermissionError):
    """Raised before a denied tool has a chance to run."""

    def __init__(self, decision: Decision) -> None:
        self.decision = decision
        super().__init__(f"{decision.tool} denied: {decision.reason}")


@dataclass(frozen=True)
class ToolSpec:
    name: str
    write: bool
    flag: str
    segment: str
    guardrail: RepeatedWriteGuardrail | None = None
    require_policy: bool = True


_current: ContextVar[Identity | None] = ContextVar("toolsmith_identity", default=None)


class Toolsmith:
    """Registry of flagged tools plus the policy that gates them."""

    def __init__(
        self,
        backend: Backend | None = None,
        recorder: Recorder | None = None,
    ) -> None:
        # Flagsmith is the production backend. There is no silent local fallback.
        self.backend = backend if backend is not None else FlagsmithBackend.from_env()
        self.recorder = recorder
        self.registry: dict[str, ToolSpec] = {}

    @contextmanager
    def as_user(self, user_id: str, **traits: Any) -> Iterator[None]:
        """Bind an identity for every tool call inside the block."""
        token = _current.set(Identity(user_id, dict(traits)))
        try:
            yield
        finally:
            _current.reset(token)

    def _identity(self) -> Identity:
        identity = _current.get()
        if identity is None:
            raise RuntimeError("Wrap tool calls in `with toolsmith.as_user(...)`.")
        return identity

    def _record(self, event_type: str, actor: str, payload: dict) -> None:
        if self.recorder:
            self.recorder.record(event_type, actor, payload)

    def authorize(self, spec: ToolSpec, identity: Identity) -> Decision:
        # Fail closed: an unreachable flag source must never turn into a
        # silent allow. The error reason is recorded with the decision.
        try:
            flag_value: FlagValue = self.backend.flag(
                identity.user_id, identity.traits, spec.flag
            )
            policy = self.backend.policy(identity.user_id, identity.traits, spec.flag) if spec.write else {}
        except Exception:
            return Decision(
                tool=spec.name,
                user_id=identity.user_id,
                flag=spec.flag,
                allowed=False,
                reason="backend_error",
            )

        if not flag_value.enabled:
            reason = "flag_off"
        elif spec.write and policy.get("require_approval"):
            reason = "approval_required"
        elif spec.write and spec.require_policy and not policy:
            reason = "policy_missing"
        else:
            reason = "allowed"
        return Decision(
            tool=spec.name,
            user_id=identity.user_id,
            flag=spec.flag,
            allowed=reason == "allowed",
            reason=reason,
            policy=policy,
            source=flag_value.source,
        )

    def _check_limits(
        self,
        spec: ToolSpec,
        identity: Identity,
        decision: Decision,
        function: Callable,
        args: tuple,
        kwargs: dict,
    ) -> None:
        """Enforce a numeric limit carried in the flag value, e.g. max_amount."""
        max_amount = decision.policy.get("max_amount")
        if max_amount is None:
            return
        try:
            bound = inspect.signature(function).bind_partial(*args, **kwargs)
            amount = bound.arguments.get("amount")
            exceeded = amount is not None and float(amount) > float(max_amount)
        except (TypeError, ValueError):
            return  # no usable amount argument; the flag still gates the call
        if not exceeded:
            return
        denied = Decision(
            tool=spec.name,
            user_id=identity.user_id,
            flag=spec.flag,
            allowed=False,
            reason="limit_exceeded",
            policy=decision.policy,
        )
        self._record(
            "policy_decision",
            "gateway",
            {
                "tool": spec.name,
                "user_id": identity.user_id,
                "reason": "limit_exceeded",
                "max_amount": max_amount,
            },
        )
        raise CapabilityDenied(denied)

    def tool(
        self,
        name: str | Callable | None = None,
        *,
        write: bool = False,
        flag: str | None = None,
        segment: str = "beta-testers",
        guardrail: RepeatedWriteGuardrail | None = None,
        require_policy: bool = True,
    ) -> Callable:
        """Declare a tool as Flagsmith-controlled.

        Use ``@ts.tool`` or ``@ts.tool("name", write=True, flag="my_flag")``.
        """

        def decorator(function: Callable) -> Callable:
            spec = ToolSpec(
                name=name if isinstance(name, str) else function.__name__.lower(),
                write=write,
                flag=flag or ("agent_tool_write_access" if write else "agent_enabled"),
                segment=segment,
                guardrail=guardrail,
                require_policy=require_policy,
            )
            self.registry[spec.name] = spec

            @wraps(function)
            def wrapper(*args, **kwargs):
                identity = self._identity()
                decision = self.authorize(spec, identity)
                self._record(
                    "decision",
                    "gateway",
                    {
                        "tool": spec.name,
                        "user_id": identity.user_id,
                        "flag": spec.flag,
                        "allowed": decision.allowed,
                        "reason": decision.reason,
                        "policy": decision.policy,
                        "source": decision.source,
                    },
                )
                if not decision.allowed:
                    raise CapabilityDenied(decision)

                if spec.write:
                    self._check_limits(spec, identity, decision, function, args, kwargs)

                result = function(*args, **kwargs)
                self._record(
                    "tool_call",
                    "agent",
                    {"tool": spec.name, "user_id": identity.user_id, "write": spec.write},
                )

                if spec.write and spec.guardrail:
                    subject = (
                        spec.segment if identity.traits.get("beta") else "free-users"
                    )
                    observation = spec.guardrail.observe(subject)
                    self._record(
                        "guardrail_check",
                        "watcher",
                        {
                            "subject": subject,
                            "attempts": observation.attempts,
                            "threshold": spec.guardrail.threshold,
                        },
                    )
                    if observation.trip:
                        try:
                            changed = self.backend.revoke(spec.segment)
                            self._record(
                                "revoke",
                                "watcher",
                                {
                                    "segment": spec.segment,
                                    "triggered_by": spec.name,
                                    "changed": changed,
                                },
                            )
                        except Exception as exc:
                            # The tool already ran. Record the failed write
                            # instead of raising into the agent loop.
                            self._record(
                                "revoke_failed",
                                "watcher",
                                {
                                    "segment": spec.segment,
                                    "triggered_by": spec.name,
                                    "error": type(exc).__name__,
                                },
                            )
                return result

            wrapper.tool_spec = spec  # type: ignore[attr-defined]
            return wrapper

        if callable(name):
            return decorator(name)
        return decorator

    def specs(self) -> list[ToolSpec]:
        return list(self.registry.values())
