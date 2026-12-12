# Proposal

## Why

The e2e test suite has three distinct layers (transport pytest, isolated service, Radar
Playwright) that share environment variables by coincidence rather than design. Each layer
handles the same variables inconsistently — some treat them as optional with defaults,
others crash if they're missing. `GHOSTSHIP_API_KEY` collides with the production CLI
variable of the same name. The backend and profile are split across two vars with no
pairing enforcement. The Podman socket concept has two different names. A lane-internal
credential leaks into the Radar Playwright environment. As the suite grows this
inconsistency is friction and a source of silent misconfiguration.

## What Changes

**Phase 1 — Trim the variable surface**

Five user-facing variables, all in the `GHOSTSHIP_E2E_*` namespace:

| Old | New | Change |
|---|---|---|
| `GHOSTSHIP_E2E_URL` | `GHOSTSHIP_E2E_URL` | Unchanged |
| `GHOSTSHIP_API_KEY` | `GHOSTSHIP_E2E_API_KEY` | Renamed — was colliding with the production CLI variable |
| `GHOSTSHIP_E2E_BACKEND` + `GHOSTSHIP_E2E_BACKEND_PROFILE` | `GHOSTSHIP_E2E_BACKEND=backend[:profile]` | Merged into one; profile is optional suffix after `:` |
| `GHOSTSHIP_E2E_KIRO_AUTH` | `GHOSTSHIP_E2E_BACKEND_REAUTH` | Renamed and generalised — boolean flag, triggers interactive auth cycle for the backend set in `GHOSTSHIP_E2E_BACKEND` |
| `GHOSTSHIP_PODMAN_SOCKET` + `GA_MACHINE_NAME` | `GHOSTSHIP_E2E_PODMAN_INSTANCE` | Consolidated — instance name drives socket resolution on both macOS and Linux |

Demoted to unexported lane-internals (not user-facing):
`PODMAN_SOCK`, `GHOSTSHIP_E2E_BACKEND_KEY`

**Phase 2 — Centralise and deduplicate handling**

- New `tests/e2e/env.py` as the single source of truth for the Python layer; `helpers.py`
  and `test_service.py` import from it rather than calling `os.environ` directly
- Import-time validation: `GHOSTSHIP_E2E_BACKEND_REAUTH` without `GHOSTSHIP_E2E_BACKEND`
  raises `ValueError` immediately
- `PODMAN_SOCK` and `GHOSTSHIP_E2E_BACKEND_KEY` passed as inline env on the
  `python3 test_service.py` invocation only — not exported, not visible to `npm run e2e`
- `tests/e2e/README.md` documents all five variables

## Capabilities

### New Capabilities
_None — no new system behaviors are introduced. `skip_specs: true`._

### Modified Capabilities
_None — this is a pure internal test tooling refactor._

## Impact

- `tests/e2e/env.py` — new file (single source of truth)
- `tests/e2e/helpers.py` — imports from `env.py`; removes direct `os.environ` reads
- `tests/e2e/test_transport_e2e.py` — `GHOSTSHIP_API_KEY` → `GHOSTSHIP_E2E_API_KEY`;
  `TestKiroAuthCycle` → `TestBackendReauthCycle` dispatching on `E2E_BACKEND`
- `tests/e2e/test_transport_e2e_extended.py` — `GHOSTSHIP_API_KEY` → `GHOSTSHIP_E2E_API_KEY`;
  `GHOSTSHIP_E2E_BACKEND` assertion uses parsed backend name only
- `tests/e2e/isolated/test_service.py` — `GHOSTSHIP_API_KEY` → `GHOSTSHIP_E2E_API_KEY`;
  Podman socket from `env.E2E_PODMAN_SOCKET`
- `tests/e2e/isolated/run.sh` — rename exported vars; demote `PODMAN_SOCK` and
  `GHOSTSHIP_E2E_BACKEND_KEY` to inline env on the `python3` call
- `radar/web/playwright.config.ts` — `GHOSTSHIP_API_KEY` → `GHOSTSHIP_E2E_API_KEY`;
  default URL aligned to `http://localhost:64057`
- `radar/web/e2e/portal.spec.ts` — `GHOSTSHIP_API_KEY` → `GHOSTSHIP_E2E_API_KEY`
- `tests/e2e/README.md` — new file
- `CONTRIBUTING.md` — e2e section references `README.md`
- No production code, transport code, or CI workflow YAML changes required
