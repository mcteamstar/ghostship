# Tasks

## 1. Confirm the mechanism

- [x] 1.1 Read `transport/launcher.py` around lines 955-1110 and confirm the gateway waits: `_wait_gateway` 60 s after restart (error on timeout), and the 10 s agent-file loop (silent continue).

## 2. Wait for built-in agents before launch returns ready

- [x] 2.1 Replace the 10 s agent-file loop in `launch` with a bounded wait of 60 s, matching the gateway wait.
- [x] 2.2 If the agent files are still missing after the wait, tear down the container and both volumes, remove any partial registry entry, and return an error. Do not return `status: ready`.
- [x] 2.3 Keep `_wait_gateway` and the pre-restart wait unchanged.

## 3. Tests

- [x] 3.2 Add a unit test: agent files appear on the Nth poll within the budget → `launch` returns `ready`.
- [x] 3.3 Run the full unit suite and confirm it passes.
- [x] 3.4 Add the delta requirement to `specs/crew-lifecycle/provisioning/spec.md` and validate the change.

## 4. Verify in CI

- [x] 4.1 Push to `release/0.16.0` and confirm the `isolated-e2e` check passes.
- [x] 4.2 Rerun `isolated-e2e` at least 3 times on the same commit to check that the refusal no longer appears.
