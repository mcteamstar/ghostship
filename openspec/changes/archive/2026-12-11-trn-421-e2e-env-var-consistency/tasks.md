# Tasks

## 1. Create `tests/e2e/env.py`

- [x] 1.1 Create `tests/e2e/env.py` with all five user-facing variable declarations.
  Required imports: `os`, `platform`, `subprocess`, and `import httpx2 as httpx` (needed
  for the `_TRANSPORT_REACHABLE` probe moved from `helpers.py`).
  - `E2E_URL` from `GHOSTSHIP_E2E_URL`, default `http://localhost:64057`
  - `E2E_API_KEY` from `GHOSTSHIP_E2E_API_KEY`, default `""` (empty — test_service.py
    reads this directly via `os.environ[...]` rather than through `env.py` because it
    requires the value to be present and would not accept a silent empty default)
  - `E2E_BACKEND` and `E2E_BACKEND_PROFILE` parsed from `GHOSTSHIP_E2E_BACKEND`
    (`backend[:profile]` split on first colon; both `None` if var is unset)
  - `E2E_BACKEND_REAUTH` from `GHOSTSHIP_E2E_BACKEND_REAUTH` using the
    `not in ("", "0", "false")` convention; document the convention in a comment.
    Raise `ValueError` at module level if truthy but `E2E_BACKEND` is unset — note in
    the comment that this blocks import of all three e2e test files (not just the reauth
    class), so the entire suite becomes uncollectable until corrected
  - `E2E_PODMAN_SOCKET` derived from `GHOSTSHIP_E2E_PODMAN_INSTANCE` (default
    `ghost-academy`): on macOS via `podman machine inspect <instance>`, on Linux via
    `f"/run/user/{os.getuid()}/{instance}/podman.sock"` (fixes the hardcoded `1000`
    in the current Linux fallback). `GA_MACHINE_NAME` is not read.
  - `_TRANSPORT_REACHABLE` probe (move from `helpers.py`)

  Verify: `python3 -c "from tests.e2e import env; print(env.E2E_URL, env.E2E_BACKEND, env.E2E_BACKEND_PROFILE)"` from repo root prints defaults without error.

## 2. Update the Python e2e layer

- [x] 2.1 Update `tests/e2e/helpers.py` to import all variables from `tests.e2e.env`
  instead of reading `os.environ` directly. Remove `_default_podman_socket()`,
  `GA_MACHINE_NAME` read, and `_TRANSPORT_REACHABLE` probe (all moved to `env.py`).
  Update `mcp_call` to inject `E2E_BACKEND` and `E2E_BACKEND_PROFILE` from `env`;
  also update its `api_key` default parameter from `GHOSTSHIP_API_KEY` to `E2E_API_KEY`.
  Re-export `GHOSTSHIP_PODMAN_SOCKET = env.E2E_PODMAN_SOCKET` as a compatibility alias
  so `test_transport_e2e_extended.py` can import it without change to its
  `@skipUnless(os.path.exists(...))` guard — but update the alias's inline comment to
  note the new user-facing variable name is `GHOSTSHIP_E2E_PODMAN_INSTANCE`.
  Verify: `python3 -m pytest tests/e2e --collect-only -q` collects without import errors.

- [x] 2.2 Update `tests/e2e/test_transport_e2e.py`: replace `GHOSTSHIP_API_KEY` import
  and all string references with `GHOSTSHIP_E2E_API_KEY` (via `helpers` re-export or
  direct `env` import). Rename `TestKiroAuthCycle` → `TestBackendReauthCycle`; replace
  the `GHOSTSHIP_E2E_KIRO_AUTH` skip guard with one requiring both `E2E_BACKEND_REAUTH`
  truthy and `E2E_BACKEND` set. Inside the test dispatch on `E2E_BACKEND`:
  - `"kiro"` → run the existing device auth flow unchanged
  - `"codex"` → `self.skipTest("codex uses API key auth — no interactive reauth flow")`
  - `"claude"` → `self.skipTest("claude reauth cycle not yet implemented")`
  - anything else → `self.skipTest(f"no interactive reauth flow for backend {E2E_BACKEND!r}")`

  Verify: `grep -n "GHOSTSHIP_API_KEY\|KIRO_AUTH" tests/e2e/test_transport_e2e.py`
  returns nothing.

- [x] 2.3 Update `tests/e2e/test_transport_e2e_extended.py`: replace `GHOSTSHIP_API_KEY`
  and `GHOSTSHIP_E2E_BACKEND` string references. The `@skipUnless` guard and
  `crew.get("acp_backend") == GHOSTSHIP_E2E_BACKEND` assertion must use the parsed
  `E2E_BACKEND` value (backend name only, not `backend:profile`). Update the
  `TestCaptainStatusStoppedCrew` `@skipUnless` reason string — it currently says
  "set GHOSTSHIP_PODMAN_SOCKET to the transport's Podman socket path"; change to
  "set GHOSTSHIP_E2E_PODMAN_INSTANCE to the Podman instance name or run on the
  transport host".
  Verify: `grep -n "GHOSTSHIP_API_KEY\|GHOSTSHIP_E2E_BACKEND\|GHOSTSHIP_PODMAN_SOCKET" tests/e2e/test_transport_e2e_extended.py`
  returns nothing.

- [x] 2.4 Update `tests/e2e/isolated/test_service.py`: rename
  `os.environ["GHOSTSHIP_API_KEY"]` → `os.environ["GHOSTSHIP_E2E_API_KEY"]` (kept as a
  direct `os.environ` read rather than routing through `env.py` — test_service.py
  requires the key to be present and env.py's default of `""` would mask a missing
  injection). Read Podman socket from `env.E2E_PODMAN_SOCKET` instead of
  `os.environ["PODMAN_SOCK"]` directly — add the necessary `sys.path` / import preamble
  if not already present (test_service.py already does `sys.path.insert(0, REPO_ROOT)`
  so `from tests.e2e import env` will work).
  Verify: `grep -n "GHOSTSHIP_API_KEY\|os.environ\[.PODMAN_SOCK.\]" tests/e2e/isolated/test_service.py`
  returns nothing. (A bare `PODMAN_SOCK` grep would false-positive on the mandated
  `env.E2E_PODMAN_SOCKET` symbol name.)

## 3. Update `isolated/run.sh`

- [x] 3.1 In the exports block (around line 206): rename `export GHOSTSHIP_API_KEY="$PORTAL_KEY"`
  → `export GHOSTSHIP_E2E_API_KEY="$PORTAL_KEY"`. Add
  `export GHOSTSHIP_E2E_PODMAN_INSTANCE="$MACHINE_NAME"` (the per-run prefix is already
  stored in `$MACHINE_NAME` / `$PREFIX`; this lets `env.py` derive the correct
  run-specific socket path on Linux). Remove the top-level
  `export GHOSTSHIP_E2E_BACKEND_KEY=...` line entirely. Update the `python3 test_service.py`
  invocation to pass only `GHOSTSHIP_E2E_BACKEND_KEY` as inline env — `PODMAN_SOCK` is
  no longer needed there since test_service.py reads `env.E2E_PODMAN_SOCKET`:
  ```bash
  GHOSTSHIP_E2E_BACKEND_KEY="$BACKEND_KEY" \
    python3 tests/e2e/isolated/test_service.py
  ```
  Verify removal: `grep -n "^export.*BACKEND_KEY\|^export.*PODMAN_SOCK" tests/e2e/isolated/run.sh`
  returns nothing.
  Verify addition: `grep -n "GHOSTSHIP_E2E_PODMAN_INSTANCE" tests/e2e/isolated/run.sh`
  shows the new export line.

## 4. Update the Radar Playwright layer

- [x] 4.1 Update `radar/web/playwright.config.ts`: rename `process.env.GHOSTSHIP_API_KEY`
  → `process.env.GHOSTSHIP_E2E_API_KEY`; align default URL from `http://127.0.0.1:64057`
  to `http://localhost:64057`.
  Update `radar/web/e2e/portal.spec.ts`: rename `process.env.GHOSTSHIP_API_KEY` →
  `process.env.GHOSTSHIP_E2E_API_KEY` and the error message string inside `signIn()`.
  Verify: `npm run typecheck` passes from `radar/web`.

## 5. Documentation

- [ ] 5.1 Write `tests/e2e/README.md` with:
  - Table of all five user-facing variables: name, default, consuming layers, behaviour
    when unset
  - Note that `GHOSTSHIP_API_KEY` is the **production CLI** variable (unchanged) and
    `GHOSTSHIP_E2E_API_KEY` is the e2e variable — they are distinct
  - `GHOSTSHIP_E2E_BACKEND` format example: `codex` or `codex:supply`
  - `GHOSTSHIP_E2E_BACKEND_REAUTH` boolean convention (`0`/`false` are falsy); requires
    `GHOSTSHIP_E2E_BACKEND` to be set — misconfiguring this (setting REAUTH without
    BACKEND) blocks import of `env.py` and makes the **entire e2e suite uncollectable**,
    not just the reauth class; per-backend behaviour: kiro = interactive device auth,
    codex = skip, claude = skip (not yet implemented)
  - `GHOSTSHIP_E2E_PODMAN_INSTANCE` default (`ghost-academy`), how the socket is derived
    on macOS (via `podman machine inspect`) vs Linux (`/run/user/{uid}/{instance}/podman.sock`),
    and when to override
  - Quick-start examples for common run scenarios (local corsair, carrier with key,
    specific backend)

  Verify: the documented run command `GHOSTSHIP_E2E_URL=http://localhost:64057 bash scripts/run.sh --e2e` works against a live local transport.

- [x] 5.2 Update `CONTRIBUTING.md` e2e section to reference `tests/e2e/README.md` for
  the full variable reference.
  Verify: the link resolves and the section no longer lists only `GHOSTSHIP_E2E_URL`.

## 6. Verification

- [x] 6.1 Run `bash scripts/run.sh --unit` and confirm it passes — no unit test should
  reference or depend on the renamed variables.

- [x] 6.2 Run `python3 -m pytest tests/e2e --ignore=tests/e2e/isolated -p no:xdist --co -q`
  with no transport running and confirm all tests collect and skip cleanly (zero failures,
  zero errors). The `--ignore` matches the official `scripts/run.sh --e2e` lane:
  `tests/e2e/isolated/test_service.py` is run directly by `isolated/run.sh` with the
  required vars injected and hard-reads `os.environ["GHOSTSHIP_E2E_URL"]`, so collecting
  it without the isolated lane's environment fails (pre-existing, reproduces on base
  71fe75e0).

## Workflow follow-up

- Run the live e2e suite against corsair after implementation to confirm 31 passes hold:
  `GHOSTSHIP_E2E_URL=http://localhost:64057 GHOSTSHIP_E2E_BACKEND=codex:supply bash scripts/run.sh --e2e`
- Archive this change after the e2e run confirms no regressions.
