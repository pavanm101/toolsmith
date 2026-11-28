"""Guardrails report trips; the caller performs the revocation."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class GuardrailTrip:
    guardrail: str
    subject: str
    attempts: int
    threshold: int
    window_seconds: int
    action: str = "revoke_write_access"


@dataclass(frozen=True)
class Observation:
    subject: str
    attempts: int
    trip: GuardrailTrip | None


class RepeatedWriteGuardrail:
    """Trips when one subject makes too many writes in a rolling window."""

    def __init__(
        self,
        threshold: int = 2,
        window_seconds: float = 60.0,
        name: str = "repeated_write",
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if threshold < 1 or window_seconds <= 0:
            raise ValueError("threshold must be >= 1 and window_seconds > 0")
        self.threshold = threshold
        self.window_seconds = window_seconds
        self.name = name
        self.clock = clock
        self._attempts: dict[str, list[float]] = {}

    def observe(self, subject: str) -> Observation:
        now = self.clock()
        attempts = [
            stamp
            for stamp in self._attempts.get(subject, [])
            if now - stamp <= self.window_seconds
        ]
        attempts.append(now)
        self._attempts[subject] = attempts
        trip = None
        if len(attempts) >= self.threshold:
            trip = GuardrailTrip(
                guardrail=self.name,
                subject=subject,
                attempts=len(attempts),
                threshold=self.threshold,
                window_seconds=int(self.window_seconds),
            )
        return Observation(subject=subject, attempts=len(attempts), trip=trip)

    def count(self, subject: str) -> int:
        now = self.clock()
        return len(
            [s for s in self._attempts.get(subject, []) if now - s <= self.window_seconds]
        )

    def reset(self) -> None:
        self._attempts.clear()
