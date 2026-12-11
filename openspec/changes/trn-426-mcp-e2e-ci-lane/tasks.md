# Tasks

## 1. Add filtered pytest invocation to isolated lane

- [ ] 1.1 In `tests/e2e/isolated/run.sh`, after the `npm run e2e` block, add a
  filtered pytest invocation:
  ```bash
  python3 -m pytest tests/e2e \
    --ignore=tests/e2e/isolated \
    -p no:xdist \
    -k "not steer and not reauth" \
    -q
  ```
  Set `GHOSTSHIP_E2E_URL="$BASE_URL"` and `GHOSTSHIP_E2E_API_KEY="$PORTAL_KEY"` as
  inline env or confirm they're already exported. The `GHOSTSHIP_E2E_BACKEND` can be
  left unset (transport default is codex in the isolated config).
  Verify: the script runs without error on a local isolated stack; `TestSteerTool`
  and `TestBackendReauthCycle` are not in the collected output.

## 2. Extend CI job timeout

- [ ] 2.1 In `.github/workflows/test.yml`, increase the `isolated-e2e` job
  `timeout-minutes` from 90 to 120 to account for the additional pytest run.
  Verify: the workflow YAML is valid (`gh workflow list` or dry-run parse).

## 3. Verification

- [ ] 3.1 Confirm the full isolated CI lane passes end-to-end by checking a PR
  with this change that the `isolated-e2e` job succeeds and the pytest output is
  visible in the job log.

## Workflow follow-up

- Archive this change after verification.
