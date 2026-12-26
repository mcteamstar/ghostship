# Design

## Context

`launch` in `transport/launcher.py` has three gateway steps:

1. `_wait_gateway` (`transport/lifecycle.py:675`) polls `/api/ready` until the gateway reports startup complete. It has a 60-second budget after the restart and returns an error on timeout. This is already enforced.
2. The agent-readiness loop (`transport/launcher.py:1041-1047`) runs `check_gateway_ready.py` up to 20 times at 0.5 s. That script checks only for `kirocrew*.json` built-in agent files. After about 10 seconds the loop ends silently, and `launch` returns `status: ready` (line 1102) whether or not the files exist.
3. The e2e test (`tests/e2e/isolated/test_service.py`, `_run`) dispatches to `ghost` right after `launch` returns. The refused task was created and completed about 134 ms apart, so the refusal happens at dispatch.

The refusal text comes from the crew base image's runtime, which is outside this repo. It is not yet known whether it reads the agent files.

## Goals / Non-Goals

**Goals:**
- `launch` does not return `ready` until the built-in agent files exist.
- Timeout behavior is defined by spec, not left implicit.

**Non-Goals:**
- Changing the refusal logic in the crew runtime.
- Changing the codex toolchain pin or the e2e fixture binary.
- Changing the e2e test's assertions or timeouts.
- Changing the gateway wait in step 1, which already works.

## Decisions

**Fail launch on agent-file timeout, with teardown.** Alternative: keep the silent continue and log a warning. Rejected: `ready` would then be returned for a crew without its built-in agents, which is the same bug class.

**Use a budget matching the gateway wait (60 s).** The agent files are written by the gateway after it starts, so a budget shorter than the gateway's is not justified. Alternative: a fixed 10 s, as now. Rejected: the current 10 s is the suspected race window.

**Verify before fixing.** Task 1.2 records, at each dispatch, whether the agent files existed and whether the refusal occurred. If the refusal happens with the files present, this design does not fix the flake and the change must be rewritten.

## Risks / Trade-offs

- A broken agent seeding step makes `launch` slower to fail (up to 60 s) before it reports an error. This is the cost of an explicit failure.
- If the refusal does not depend on agent files, this change fixes an real launch defect without removing the e2e flake. Task 4.3 covers that case.
- The new requirement changes the spec, so this change must be archived with its delta.

## Open Questions

- Does the refusal read `kirocrew*.json`, or a guard config elsewhere in the image? Task 1.3 answers this from the crew base image.
