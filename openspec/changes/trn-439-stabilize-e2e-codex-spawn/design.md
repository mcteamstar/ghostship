# Design

## Context

`launch` in `transport/launcher.py` starts a crew container, runs `check_gateway_ready.py` in a loop, then patches models, mints a cookie, and writes the registry entry. The loop runs 20 times at 0.5 s, so it waits about 10 s. If the gateway is still not ready, the code continues and `launch` returns `status: ready` (line 1102).

`crew-lifecycle/provisioning` says the gateway must respond within 30 seconds, or launch must tear down the container and volumes and return an error. The code does not implement that.

The e2e failure happens right after a successful launch. The e2e test dispatches to the fixture crew (`tests/e2e/isolated/test_service.py`, the `_run` function), and the task is refused within about 130 ms. The refusal text comes from the crew base image's runtime, which is outside this repo.

## Goals / Non-Goals

**Goals:**
- `launch` waits for the gateway up to the spec's 30 seconds, and fails with teardown if it never becomes ready.
- A launch that returns `ready` means the gateway answered.

**Non-Goals:**
- Changing the refusal logic in the crew runtime.
- Changing the codex toolchain pin or the e2e fixture binary.
- Changing the e2e test's assertions or timeouts.

## Decisions

**Enforce the spec's 30 s budget and teardown.** Chosen because the spec already says this. Alternative: keep the 10 s loop and only log a warning. Rejected: it would leave `launch` returning `ready` for a crew that is not ready, which is the bug.

**Keep one gateway gate.** The readiness loop is the only gate in `launch`. Alternative: add a second check before dispatch in the test. Rejected: it would hide the launch bug and make the test wait for something the launch should guarantee.

**Confirm the mechanism before claiming the fix works.** Alternative: assume the spec fix removes the refusal. Rejected, because the refusal's source is not in this repo. Task 1 reproduces the refusal and checks whether the gateway was not ready at that moment.

## Risks / Trade-offs

- A 30 s wait slows `launch` on a genuinely broken gateway. The spec already accepts this cost.
- The refusal may have a cause other than gateway readiness. If task 1 shows the gateway was ready when the refusal happened, this change fixes the spec mismatch but not the flake. The ticket would then move to the crew base image.
- `launch` has a pre-restart gateway wait too (see the setup-order requirement in `crew-lifecycle/provisioning`). This change must not weaken that wait.

## Open Questions

- Does the pre-restart gateway wait use the same 30 s budget, or a different one? Confirm in `transport/launcher.py` before editing.
