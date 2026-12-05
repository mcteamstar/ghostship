# Design

## Context

See `proposal.md`. The current PR workflow runs unit, component, integration, Podman, install-smoke, and security-scan jobs, but it does not run the live `tests/e2e` suite. Existing E2E tests target an externally provided transport and skip when it is absent. The current keyed dashboard probe skips its content assertion on HTTP 401.

## Goals / Non-Goals

**Goals:**
- Add a separate CI lane that proves the major web-to-transport paths against an isolated stack and fails the PR on required-flow failures.
- Exercise dashboard authentication, batch and bundle/diff operations, and Radar mailbox history in a real browser.
- Use disposable data and deterministic service fixtures without production credentials or external fleet access.

**Non-Goals:**
- Replace unit, component, Podman, or install-smoke jobs.
- Dispatch tasks to a provider-authenticated model or depend on a production carrier/corsair instance.
- Turn every existing optional live-fleet E2E into a PR job.

## Decisions

1. **Use a dedicated PR job.** Reuse the Linux Podman setup and isolated resource cleanup patterns from `podman-integration` and `install-smoke`, but keep the E2E job separate so browser and service startup failures are attributable and time-bounded.
2. **Exercise actual Portal and Transport boundaries with a local fake ACP agent.** Build a test-only crew image containing a deterministic ACP executable that implements the process protocol expected by the pinned KiroCrew adapter and returns a fixed response to dispatched tasks. Launch it through the normal Transport/Podman path; do not add a production test hook or configure provider credentials. The keyed dashboard test must follow the real login form, CSRF, session cookie, and Portal-protected route; it must assert a successful protected response.
3. **Run Radar in a real browser.** Build the current Radar bundle, serve it in the test stack, and use pinned browser automation. Make the first history read in the retry case fail and a subsequent read succeed, then verify the operator can recover the populated history through Retry. Use synthetic mail and verify subjects are rendered while bodies and attachments stay hidden.
4. **Make CI cleanup unconditional.** Allocate a unique temporary HOME/data directory, Podman store/socket, compose project/network names, and test ports. Use a trap or equivalent fixture finalizer to stop the job's Podman service and remove only its socket, containers, networks, volumes, secrets, and temporary data on both success and failure.
5. **Keep assertions black-box where possible.** Drive routes and the UI. Unit tests remain responsible for fine-grained parsing and state-machine edge cases.
6. **Keep fixture lifetimes separate.** The existing live-fleet E2E modules retain their module-scoped shared crew. The isolated job owns its disposable stack and creates crews for the lifetime of each flow or fixture that needs them.
7. **Satisfy the normal credential gate with job-local test values.** Generate the Portal API key and internal Transport secret for each run. Register a synthetic static credential for the test backend through the normal credential store flow. The fake ACP process must start without authenticating that value with a provider. Prefer the Codex backend with a test-only replacement for its ACP executable, since Kiro's additional sign-in check can block dispatch even after launch accepts a stored key.

## Risks / Trade-offs

- **[Podman plus browser increases CI time and flakiness]** → Run in its own job with bounded startup waits, pinned browser versions, clear artifacts/logs, and no external network dependency beyond image/package setup.
- **[The fake ACP agent drifts from the pinned adapter protocol]** → Build the fixture against the pinned KiroCrew/ACP process contract and run it through the real crew gateway; keep the limitation explicit that provider execution is not tested.
- **[Cleanup failure leaves runner resources]** → Use unique job-scoped names and cleanup traps that never target shared host resources.

## Migration Plan

No application migration. The new job begins gating pull requests after it is merged; rollback consists of reverting the job and its test harness while preserving existing CI jobs.
