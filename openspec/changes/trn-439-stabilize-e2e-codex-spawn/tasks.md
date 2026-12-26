# Tasks

## 1. Confirm the mechanism

- [ ] 1.1 Read `transport/launcher.py` around lines 1000-1110 and confirm which gateway waits run before and after the restart, and their budgets (open question in design.md).
- [ ] 1.2 Add a temporary log line or local run that records the gateway readiness result at the moment of each `launch` in the e2e fixture, and whether the refusal occurs after a not-ready result. Remove the log line before committing.
- [ ] 1.3 Find the refusal's source in the crew base image (`KC_BASE_IMAGE`) and record what gateway or confirmation state it checks. Note the result in design.md.

## 2. Enforce the launch readiness budget

- [ ] 2.1 Change the post-restart gateway wait in `launch` to wait up to 30 seconds, as `crew-lifecycle/provisioning` requires.
- [ ] 2.2 When the gateway is still not ready, tear down the container and both volumes, remove any partial registry entry, and return an error. Do not return `status: ready`.
- [ ] 2.3 Keep the pre-restart gateway wait unchanged unless task 1.1 shows it is also wrong.

## 3. Tests

- [ ] 3.1 Add a unit test: gateway never ready within the budget → `launch` returns an error, the container and volumes are removed, and no registry entry is written.
- [ ] 3.2 Add a unit test: gateway becomes ready on the Nth poll within the budget → `launch` returns `ready`.
- [ ] 3.3 Run the full unit suite and confirm it passes.

## 4. Verify in CI

- [ ] 4.1 Push to `release/0.16.0` and confirm the `isolated-e2e` check passes.
- [ ] 4.2 Rerun `isolated-e2e` at least 3 times on the same commit to check that the refusal no longer appears.
- [ ] 4.3 If the refusal still appears, update design.md with the task 1.3 finding and open a follow-up on the crew base image.
