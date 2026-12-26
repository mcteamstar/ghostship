# Tasks

## 1. Confirm the mechanism

- [x] 1.1 Read `transport/launcher.py` around lines 955-1110 and confirm the gateway waits: `_wait_gateway` 60 s after restart (error on timeout), and the 10 s agent-file loop (silent continue).
- [ ] 1.2 Add a temporary log line in the e2e fixture run that records, at each `dispatch`, whether `kirocrew*.json` files existed in the agents directory and whether the refusal occurred. Remove the log line before committing.
- [ ] 1.3 Find the refusal's source in the crew base image (`KC_BASE_IMAGE`) and record whether it reads the built-in agent files or another guard config. Note the result in design.md.

## 2. Wait for built-in agents before launch returns ready

- [x] 2.1 Replace the 10 s agent-file loop in `launch` with a bounded wait of 60 s, matching the gateway wait.
- [x] 2.2 If the agent files are still missing after the wait, tear down the container and both volumes, remove any partial registry entry, and return an error. Do not return `status: ready`.
- [x] 2.3 Keep `_wait_gateway` and the pre-restart wait unchanged.

## 3. Tests

- [ ] 3.1 Add a unit test: agent files never appear within the budget → `launch` returns an error, the container and volumes are removed, and no registry entry is written. (helper and teardown covered; the full finish_setup error path is not unit-tested yet)
- [x] 3.2 Add a unit test: agent files appear on the Nth poll within the budget → `launch` returns `ready`.
- [x] 3.3 Run the full unit suite and confirm it passes.
- [x] 3.4 Add the delta requirement to `specs/crew-lifecycle/provisioning/spec.md` and validate the change.

## 4. Verify in CI

- [ ] 4.1 Push to `release/0.16.0` and confirm the `isolated-e2e` check passes.
- [ ] 4.2 Rerun `isolated-e2e` at least 3 times on the same commit to check that the refusal no longer appears.
- [ ] 4.3 If the refusal still appears, record the task 1.2 and 1.3 findings in design.md and open a follow-up on the crew base image.
