# Design

## Context

The e2e suite has three co-evolving layers that grew independently:

| Layer | Entry point | Env var handling |
|---|---|---|
| Transport pytest | `tests/e2e/helpers.py` | `os.environ.get(...)` with defaults |
| Isolated service | `tests/e2e/isolated/test_service.py` | `os.environ[...]` — hard crash |
| Radar Playwright | `radar/web/playwright.config.ts` | `process.env...??` with TS default |

Each layer declares its own defaults and re-reads env vars directly. There is no shared
source of truth. The two lane-internal variables (`PODMAN_SOCK`, `GHOSTSHIP_E2E_BACKEND_KEY`)
are currently exported from `isolated/run.sh` and therefore present in child processes
including `npm run e2e`. `GHOSTSHIP_API_KEY` collides with the production CLI variable of
the same name. `GHOSTSHIP_E2E_BACKEND` and `GHOSTSHIP_E2E_BACKEND_PROFILE` are always a
pair but have no pairing enforcement. `GA_MACHINE_NAME` is a ghostship config variable
that leaked into the e2e surface.

See proposal.md for the full problem inventory.

## Goals / Non-Goals

**Goals:**
- Five user-facing variables, all in the `GHOSTSHIP_E2E_*` namespace, all clearly scoped
- Single source of truth for all user-facing e2e variables in the Python layer
- Minimal exported surface from `isolated/run.sh` — no leakage of internal credentials
- Aligned defaults across layers (Python and TypeScript agree on `http://localhost:64057`)
- Developer-readable env var reference in `tests/e2e/README.md`

**Non-Goals:**
- Merging the TypeScript and Python variable systems — they're in different runtimes and
  the TypeScript layer is thin (one config file, one spec file)
- Changing any test coverage or test behavior
- Removing `GA_MACHINE_NAME` from the ghostship config system — it remains a valid
  install-time config variable, just not an e2e concern

## Final variable surface

| Variable | Default | Notes |
|---|---|---|
| `GHOSTSHIP_E2E_URL` | `http://localhost:64057` | Transport to test against; unset = all tests skip |
| `GHOSTSHIP_E2E_API_KEY` | `""` | Bearer token; gates auth test classes if unset |
| `GHOSTSHIP_E2E_BACKEND` | unset | `backend` or `backend:profile`; profile is optional |
| `GHOSTSHIP_E2E_BACKEND_REAUTH` | `""` | Truthy to run interactive auth cycle for the backend set in `GHOSTSHIP_E2E_BACKEND`; requires `GHOSTSHIP_E2E_BACKEND` to be set |
| `GHOSTSHIP_E2E_PODMAN_INSTANCE` | `ghost-academy` | Podman instance/machine name for socket resolution |

Lane-internal (not user-facing, not exported past their consumer):
`PODMAN_SOCK`, `GHOSTSHIP_E2E_BACKEND_KEY`

CI-infra (set by workflow/run.sh, not documented as user vars):
`PLAYWRIGHT_OUTPUT_DIR`, `PLAYWRIGHT_BROWSERS_PATH`, `GHOSTSHIP_E2E_ARTIFACTS`

## Decisions

### 1. New `tests/e2e/env.py` as the Python-layer source of truth

All `os.environ` reads for user-facing variables move to `env.py`. Both `helpers.py` and
`test_service.py` import the resolved values from there rather than reading the environment
directly.

**Alternatives considered:**
- Extend `helpers.py` itself — `helpers.py` already carries HTTP client utilities and MCP
  call logic. Mixing variable declarations with infrastructure helpers conflates two
  concerns and makes variables hard to import without pulling in httpx.
- Keep variables in each file — the status quo; rejected because it's the root cause.

### 2. `GHOSTSHIP_API_KEY` → `GHOSTSHIP_E2E_API_KEY`

The production CLI reads `GHOSTSHIP_API_KEY` to authenticate against an installed
transport (defined in `openspec/specs/cli/spec.md`, documented in `docs/auth.md`). The
e2e tests use the same name to authenticate against a test transport — a name collision
that could cause a developer's shell-exported production key to silently authenticate
against the wrong instance. Renaming the e2e variable to `GHOSTSHIP_E2E_API_KEY` removes
the collision and brings it into the `GHOSTSHIP_E2E_*` namespace.

The production CLI variable, all docs, the CLI spec, and the skills are untouched.

### 3. `GHOSTSHIP_E2E_BACKEND` absorbs `GHOSTSHIP_E2E_BACKEND_PROFILE`

A single `GHOSTSHIP_E2E_BACKEND=backend[:profile]` replaces the two-variable pair.
`env.py` parses it once:

```python
_raw = os.environ.get("GHOSTSHIP_E2E_BACKEND", "").strip()
if _raw:
    _parts = _raw.split(":", 1)
    E2E_BACKEND = _parts[0] or None
    E2E_BACKEND_PROFILE = _parts[1] if len(_parts) > 1 else None
else:
    E2E_BACKEND = None
    E2E_BACKEND_PROFILE = None
```

`helpers.py` and the skip guard in `test_transport_e2e_extended.py` consume `E2E_BACKEND`
(the parsed backend name). The `isolated/run.sh` always launches with explicit
`backend="codex"` and no profile, so it is unaffected.

**Alternative considered:** Keep two vars with pairing validation — rejected; one var is
simpler and the colon-separated format is a familiar convention (`image:tag`, `host:port`).

### 4. `GHOSTSHIP_E2E_PODMAN_INSTANCE` consolidates `GHOSTSHIP_PODMAN_SOCKET` and `GA_MACHINE_NAME`

Both the old `GA_MACHINE_NAME` (macOS machine name for `podman machine inspect`) and
`GHOSTSHIP_PODMAN_SOCKET` (raw socket path override) served the same purpose from
different angles: pointing the test suite at the right Podman instance. A single
`GHOSTSHIP_E2E_PODMAN_INSTANCE` captures the higher-level intent (which instance) and
lets `env.py` derive the socket path from it on each platform:

```python
_instance = os.environ.get("GHOSTSHIP_E2E_PODMAN_INSTANCE", "ghost-academy")

def _resolve_podman_socket(instance: str) -> str:
    if platform.system() == "Darwin":
        try:
            out = subprocess.run(
                ["podman", "machine", "inspect", instance,
                 "--format", "{{.ConnectionInfo.PodmanSocket.Path}}"],
                capture_output=True, text=True, timeout=10,
            )
            path = out.stdout.strip()
            if out.returncode == 0 and path:
                return path
        except (OSError, subprocess.SubprocessError):
            pass
    return f"/run/user/{os.getuid()}/{instance}/podman.sock"

E2E_PODMAN_SOCKET = _resolve_podman_socket(_instance)
```

This also fixes the hardcoded `1000` in the current Linux fallback — `os.getuid()`
gets the actual uid of the running process.

`GA_MACHINE_NAME` remains a valid ghostship install-time config variable; it is simply
no longer an e2e concern.

**Alternative considered:** Keep `GHOSTSHIP_E2E_PODMAN_SOCKET` as a raw path override —
rejected because it exposes a platform implementation detail. Instance name is the
meaningful concept; path derivation is mechanical.

### 5. `PODMAN_SOCK` and `GHOSTSHIP_E2E_BACKEND_KEY` become unexported shell locals

These are set by `isolated/run.sh` for its own consumption. They are currently exported,
leaking into child processes including `npm run e2e`. The fix: remove the top-level
`export GHOSTSHIP_E2E_BACKEND_KEY=...` line and pass `GHOSTSHIP_E2E_BACKEND_KEY` as
inline env on the `python3 test_service.py` invocation only. `PODMAN_SOCK` needs no
injection at all -- `test_service.py` now reads the socket from `env.E2E_PODMAN_SOCKET`
(derived from the exported `GHOSTSHIP_E2E_PODMAN_INSTANCE`), so `PODMAN_SOCK` remains a
plain unexported shell local used only by `run.sh` itself:

```bash
GHOSTSHIP_E2E_BACKEND_KEY="$BACKEND_KEY" \
  python3 tests/e2e/isolated/test_service.py
```

**Alternative:** `unset` before `npm run e2e` — fragile; easy to miss future additions.

### 6. `GHOSTSHIP_E2E_KIRO_AUTH` → `GHOSTSHIP_E2E_BACKEND_REAUTH` (boolean)

The old variable was kiro-specific. `GHOSTSHIP_E2E_BACKEND_REAUTH` is a plain boolean
flag that triggers the interactive auth cycle for whichever backend is set in
`GHOSTSHIP_E2E_BACKEND`. It never needs to encode the backend itself — that's already
known. Setting it without `GHOSTSHIP_E2E_BACKEND` is a misconfiguration caught by the
same import-time validation as `BACKEND_PROFILE` without `BACKEND`.

Currently only `kiro` has an interactive auth cycle test (`TestKiroAuthCycle` →
`TestBackendReauthCycle`). When Claude's OAuth cycle test is written, it dispatches
automatically. Codex (API key only) skips with a clear message.

The `not in ("", "0", "false")` truthiness convention is preserved and documented in
`env.py` and the README.

## Risks / Trade-offs

**[Risk]** `GHOSTSHIP_E2E_API_KEY` rename and `GHOSTSHIP_E2E_BACKEND=backend:profile`
format are breaking changes for anyone who has the old variable names set in their local
shell.
→ Both variables were undocumented. The README documents the new names. The CI isolated
lane sets them internally, so no CI workflow changes are needed beyond `run.sh`.

**[Risk]** The `GHOSTSHIP_API_KEY` rename only touches the e2e layer. A developer who
has `GHOSTSHIP_API_KEY` set in their shell for CLI use will not have
`GHOSTSHIP_E2E_API_KEY` set, so auth-gated e2e tests will skip. This is correct behaviour
(they'd have been testing against their production transport anyway).

## Migration Plan

1. Create `tests/e2e/env.py` with all variable declarations and parsing logic
2. Update `helpers.py` to import from `env.py`; remove direct `os.environ` reads
3. Update `tests/e2e/test_transport_e2e.py` and `test_transport_e2e_extended.py` to use
   renamed symbols from `helpers` / `env`
4. Update `tests/e2e/isolated/test_service.py` to use `GHOSTSHIP_E2E_API_KEY` (direct
   `os.environ[...]` read — not via `env.py`, which defaults to `""` and would mask a
   missing injection) and `E2E_PODMAN_SOCKET` from `env.py`
5. Update `isolated/run.sh`: rename `GHOSTSHIP_API_KEY` → `GHOSTSHIP_E2E_API_KEY`;
   add `export GHOSTSHIP_E2E_PODMAN_INSTANCE="$MACHINE_NAME"` so env.py derives the
   correct run-specific socket path; pass `GHOSTSHIP_E2E_BACKEND_KEY` as inline env
   on the `python3` call only (remove the top-level export; remove `PODMAN_SOCK` from
   the inline injection — it is no longer read by test_service.py)
6. Update `radar/web/playwright.config.ts`: rename `GHOSTSHIP_API_KEY` →
   `GHOSTSHIP_E2E_API_KEY`; align default URL to `http://localhost:64057`
7. Write `tests/e2e/README.md`
8. Update `CONTRIBUTING.md` to reference `README.md`

No rollback strategy needed — test tooling only, no deployed artifact changes.

## Open Questions

None.
