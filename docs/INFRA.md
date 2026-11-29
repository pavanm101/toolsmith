# Flagsmith integration notes

## Verified locally

| Item | Value |
|---|---|
| Flagsmith image | `docker.flagsmith.com/flagsmith/flagsmith:latest` via `infra/flagsmith/docker-compose.yml` |
| Python SDK | `flagsmith` 6.3.0 |
| Database | `postgres:15.5-alpine` |
| API prefix for flags | `/api/v1/` (server SDK, `get_identity_flags`) |
| Revocation read | `GET /api/__future__/environments/{key}/features/{id}/` |
| Revocation write | `PATCH` same URL with `segment_overrides` |
| Auth used here | `Authorization: Token {token}` from `/api/v1/auth/login/` |

Observed on a fresh stack:

- A STANDARD flag's string value is returned by the SDK and parsed as JSON by `FlagsmithBackend.policy()`.
- A segment override can carry a JSON string value; beta users receive it, free users receive the default.
- PATCHing `enabled: false` and reading back confirms the change.
- The next SDK read for that identity sees `flag_off` — no restart, no redeploy.
- Flipping `enabled` back on restores the override's inherited value.

## From public docs and other projects (not re-tested here)

- Flagsmith documents the `/api/__future__/` update endpoints as experimental but intended to become canonical ([docs](https://docs.flagsmith.com/managing-flags/updating-flags)).
- The older `create-segment-override` endpoint fails on environments with v2 feature versioning; Toolsmith does not use it.
- Real-time SSE flag updates require an Enterprise subscription ([docs](https://docs.flagsmith.com/performance/real-time-flags)).
- Experiment events from some SDKs default to Flagsmith Cloud; self-hosters must pin the events URL. Toolsmith does not send experiment events.
- The Management API uses a secret organisation token; the flags API uses an environment/server key ([docs](https://docs.flagsmith.com/integrating-with-flagsmith/flagsmith-api-overview)).

## Bootstrap

`scripts/seed_flagsmith.py` is idempotent. On a fresh instance it registers an
admin, creates the organisation/project/environment, the two flags and the two
segments, then writes the generated keys to a file for the app container.

The demo credentials are local-only and never committed.
