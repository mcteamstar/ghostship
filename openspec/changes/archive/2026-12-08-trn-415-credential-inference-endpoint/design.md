# Design

## Context

The credential store (`credentials.py`) writes a JSON envelope with five fields:
`backend`, `method`, `stored_at`, `provider`, `payload`. The inference route
resolver (`inference_routes.py`) only reads from the config (`ga_claude_profiles`,
`ga_codex_profiles`). The CLI `ghostship auth login` and the HTTP login endpoints
accept a secret/key but no URL parameter. Adding `base_url` to the envelope makes
profiles self-contained and eliminates the config/credential split for custom
endpoints.

## Goals / Non-Goals

Make a credential profile fully self-contained: key + endpoint in one place.
Config-side profiles remain fully supported as a fallback and for operators who
prefer centralised config. Kiro profiles are unaffected (kiro has no configurable
endpoint). No changes to any deployed crew's behavior — route is immutable after
launch.

## Decisions

1. **Credential envelope**: add an optional `base_url: str | None` field to `put()`
   in `credentials.py`. Persist it in the JSON envelope only when non-empty.
   `get()` returns the dict as-is; callers read `base_url` directly. Schema
   version bump is not needed — the field is optional and older readers ignore it.

2. **Route resolution**: update `resolve_route()` in `inference_routes.py` to
   accept the credential dict as an optional argument. When the credential carries
   a non-empty `base_url`, use it instead of the config profile's `base_url`. The
   config profile's `base_url` becomes the second-priority fallback. All existing
   guards (hosted-login/custom-endpoint rejection, model resolution, immutability
   check in `check_route`) apply after the URL is resolved.

3. **Login HTTP endpoints** (`login.py`): `POST /login/claude/api-key` and
   `POST /login/codex/api-key` accept an optional `url` field in the JSON body.
   Pass it to `cred_store.put()`. Reject `url` on non-api-key paths (OAuth,
   setup-token) with 400. The existing path is fully unchanged when `url` is absent.

4. **CLI** (`ghostship` binary): `ghostship auth login <backend> --url <endpoint>`
   passes `url` in the POST body to the transport. `ghostship auth status` prints
   the stored URL (if any) alongside method and stored_at for each profile.
   Validate that `--url` is only accepted alongside `--method api-key` (the
   default) and rejected for `--method identity-center` or `--method builder-id`.

5. **`resolve_route` call sites**: `check_route` already has the crew dict; pass
   the loaded credential to `resolve_route`. The two other call sites (`login.py`
   lines ~1025 and ~1890) run before a credential exists and pass `None` — no
   change to their behavior.

## Risks / Trade-offs

A credential stored with a URL on one machine will route differently from the same
profile on a machine where the credential has no URL but the config does. This is
the intended behavior — the credential wins — but operators must be aware that the
credential is now the authoritative source when a URL is stored. Document this in
`docs/configuration.md`.
