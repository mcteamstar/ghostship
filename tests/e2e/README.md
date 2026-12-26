# Ghostship e2e test suite

End-to-end tests for a live Ghostship transport. The suite has three layers:

| Layer | Entry point | Reads env vars via |
|---|---|---|
| Transport pytest (`test_transport_e2e.py`, `test_transport_e2e_extended.py`) | `scripts/run.sh --e2e` | `tests/e2e/env.py` (via `helpers.py`) |
| Isolated service (`isolated/test_service.py`) | `isolated/run.sh` (CI lane, Linux + Podman) | direct `os.environ[...]` for required vars, `env.py` for the rest |
| Radar Playwright (`radar/web/e2e/`) | `npm run e2e` from `radar/web` | `process.env` (TypeScript) |

All tests skip cleanly when no transport is reachable — safe to run anywhere.

## Environment variables

Five user-facing variables, all in the `GHOSTSHIP_E2E_*` namespace. The Python
layer declares them once in `tests/e2e/env.py`; do not read them directly from
`os.environ` in new test code.

| Variable | Default | Consuming layers | Behaviour when unset |
|---|---|---|---|
| `GHOSTSHIP_E2E_URL` | `http://localhost:64057` | pytest, isolated, Playwright | pytest falls back to the localhost default and skips when nothing is reachable there; Playwright uses the same default as its `baseURL`; the isolated lane always sets it |
| `GHOSTSHIP_E2E_API_KEY` | `""` | pytest, isolated, Playwright | auth-gated test classes skip; the isolated lane and Playwright spec require it and fail without it |
| `GHOSTSHIP_E2E_BACKEND` | unset | pytest | crews launch with the transport default backend (`backends.default`); backend-specific assertions skip |
| `GHOSTSHIP_E2E_BACKEND_REAUTH` | `""` (falsy) | pytest | the interactive reauth cycle test skips |
| `GHOSTSHIP_E2E_PODMAN_INSTANCE` | `ghost-academy` | pytest (Podman helpers), isolated | socket resolved for the default `ghost-academy` instance; stopped-crew tests skip when that socket is unreachable |

**`GHOSTSHIP_API_KEY` is the production CLI variable and is unchanged.** The
e2e suite deliberately uses `GHOSTSHIP_E2E_API_KEY` instead, so a key exported
for CLI use cannot silently authenticate the suite against the wrong instance.
The two variables are distinct — setting the production one does not enable
the e2e auth tests.

### `GHOSTSHIP_E2E_BACKEND`

Format: `backend` or `backend:profile` — the profile is an optional suffix
after the first colon. Examples: `codex`, `codex:supply`, `kiro`, `claude`.
`env.py` parses it once into the backend name and optional profile; every crew
the suite launches uses both.

### `GHOSTSHIP_E2E_BACKEND_REAUTH`

Boolean opt-in for the interactive reauth cycle test. Truthiness convention:
everything except `""`, `0`, and `false` is truthy.

It requires `GHOSTSHIP_E2E_BACKEND` to be set. Setting REAUTH without BACKEND
is a misconfiguration that `env.py` catches at import time: the `ValueError`
blocks import of the module and therefore of **all three e2e test files** —
the entire suite becomes uncollectable, not just the reauth class — until the
environment is corrected.

Per-backend behaviour when the reauth test runs:

| Backend | Behaviour |
|---|---|
| `kiro` | runs the real device-auth flow: logs out the stored kiro credential, prints a `login_url`, and waits for a human to approve the device prompt (up to 180s) |
| `codex` | skips — codex uses API key auth, no interactive reauth flow |
| `claude` | skips — claude reauth cycle not yet implemented |

Do not set this in unattended CI: the kiro flow is destructive and cannot
complete without a human.

### `GHOSTSHIP_E2E_PODMAN_INSTANCE`

The Podman instance/machine name the transport runs in. `env.py` derives the
API socket path from it per platform:

- **macOS**: `podman machine inspect <instance>` reports the forwarded host
  socket path; if the lookup fails, the Linux path below is used.
- **Linux**: `/run/user/{uid}/{instance}/podman.sock`, where `{uid}` is the
  running process's uid.

Override it when the transport runs in a non-default instance — for example
the isolated CI lane exports the per-run prefixed instance name so the suite
finds that job's disposable socket instead of `ghost-academy`.

## Quick start

Local transport on the default instance (no key required):

```bash
GHOSTSHIP_E2E_URL=http://localhost:64057 bash scripts/run.sh --e2e
```

Keyed transport (enables the auth-gated tests):

```bash
GHOSTSHIP_E2E_URL=http://your-ghostship-host \
GHOSTSHIP_E2E_API_KEY="$YOUR_KEY" \
  bash scripts/run.sh --e2e
```

Specific backend and profile (every launched crew uses them):

```bash
GHOSTSHIP_E2E_URL=http://your-ghostship-host \
GHOSTSHIP_E2E_BACKEND=codex:supply \
  bash scripts/run.sh --e2e
```

Interactive kiro reauth cycle (opt-in, destructive — see the REAUTH section):

```bash
GHOSTSHIP_E2E_URL=http://localhost:64057 \
GHOSTSHIP_E2E_BACKEND=kiro \
GHOSTSHIP_E2E_BACKEND_REAUTH=1 \
  bash scripts/run.sh --e2e
```
