"""Flagsmith backend: SDK reads, admin API writes, verified read-back."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlsplit, urlunsplit

import requests
from flagsmith import Flagsmith


@dataclass(frozen=True)
class FlagValue:
    enabled: bool
    value: str | None
    source: str


class Backend(Protocol):
    def flag(self, user_id: str, traits: dict, name: str) -> FlagValue: ...
    def revoke(self, segment: str) -> bool: ...
    def restore(self) -> bool: ...


def future_api_base(api_url: str) -> str:
    parts = urlsplit(api_url)
    path = parts.path.rstrip("/")
    if path.endswith("/api/v1"):
        path = path[: -len("/api/v1")] + "/api/__future__/"
    else:
        path = path + "/__future__/"
    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


class FlagsmithBackend:
    """Reads flags with the server SDK and flips segment overrides with the API."""

    def __init__(
        self,
        api_url: str,
        server_key: str,
        admin_token: str | None = None,
        environment_key: str | None = None,
        feature_id: int | None = None,
        segment_id: int | None = None,
        segment_name: str = "beta-testers",
        timeout: float = 10.0,
    ) -> None:
        self.api_url = api_url.rstrip("/") + "/"
        self.client = Flagsmith(environment_key=server_key, api_url=self.api_url)
        self.admin_token = admin_token
        self.environment_key = environment_key
        self.feature_id = feature_id
        self.segment_id = segment_id
        self.segment_name = segment_name
        self.timeout = timeout
        self.headers = {"Authorization": f"Token {admin_token}"} if admin_token else {}

    @staticmethod
    def _source(flag) -> str:
        reason = (flag.reason if flag else "") or ""
        if "segment=" in reason:
            return "segment:" + reason.split("segment=", 1)[1].split(";", 1)[0].strip()
        return "flagsmith"

    def flag(self, user_id: str, traits: dict, name: str) -> FlagValue:
        flags = self.client.get_identity_flags(identifier=user_id, traits=traits)
        flag = flags.get_flag(name)
        if flag is None:
            return FlagValue(False, None, "missing")
        return FlagValue(
            enabled=bool(flag.enabled),
            value=str(flag.value) if flag.value is not None else None,
            source=self._source(flag),
        )

    @property
    def feature_url(self) -> str | None:
        if not (self.environment_key and self.feature_id):
            return None
        return (
            f"{future_api_base(self.api_url)}environments/{self.environment_key}"
            f"/features/{self.feature_id}/"
        )

    def _set(self, enabled: bool) -> bool:
        url = self.feature_url
        if not (url and self.segment_id and self.admin_token):
            raise RuntimeError("Admin writes need environment_key, feature_id, segment_id and admin_token")
        response = requests.patch(
            url,
            headers=self.headers,
            json={
                "segment_overrides": [
                    {"segment": {"id": self.segment_id}, "enabled": enabled}
                ]
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        state = requests.get(url, headers=self.headers, timeout=self.timeout)
        state.raise_for_status()
        for override in state.json().get("segment_overrides", []):
            if override.get("segment", {}).get("id") == self.segment_id:
                return bool(override.get("enabled")) is enabled
        return False

    def revoke(self, segment: str) -> bool:
        if segment != self.segment_name:
            return False
        return self._set(False)

    def restore(self) -> bool:
        return self._set(True)

    def doctor(self) -> dict:
        return {
            "api_url": self.api_url,
            "sdk": bool(self.server_key) if hasattr(self, "server_key") else "configured",
            "admin_writes": bool(
                self.admin_token and self.environment_key and self.feature_id and self.segment_id
            ),
            "feature_url": self.feature_url,
        }
