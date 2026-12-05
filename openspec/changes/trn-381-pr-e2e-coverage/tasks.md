# Tasks

## 1. Build an isolated, disposable E2E stack

- [x] 1.1 Build a test-only crew image with a deterministic fake ACP executable implementing the protocol expected by the pinned KiroCrew adapter. Register a synthetic credential for the selected backend through Transport's normal credential path. Verify launch and batch dispatch return the fixture response with no provider sign-in or external credential.
- [x] 1.2 Start Portal, Transport, and the fixture with unique temporary HOME/data, Podman store/socket, network, and port resources, plus job-local Portal and Transport keys. Verify the isolated fixtures manage their own crew lifetimes and both success and forced failure clean up only the job's resources.

## 2. Cover authenticated dashboard and transport flows

- [x] 2.1 Add an end-to-end keyed dashboard login through the real Portal form, CSRF handling, session cookie, and protected route; verify the test asserts a successful protected response rather than accepting HTTP 401.
- [x] 2.2 Add service-level batch dispatch through the fake ACP crew plus bundle/diff evacuation flows using disposable files; verify fixed dispatch results and externally observable bundle/diff contents through the running Transport.
- [x] 2.3 Verify dashboard, batch, and bundle/diff failures are reported as required-flow failures by the E2E suite using a deliberate assertion failure.

## 3. Cover Radar mailbox history in a real browser

- [x] 3.1 Build and serve the current Radar bundle in the isolated stack and add a pinned browser automation setup; verify the browser can authenticate and open a crew's Messages view without external fleet dependencies.
- [x] 3.2 Assert authenticated mailbox history success and unavailable states, then retry against a recovered response. Verify Retry clears the unavailable state and shows the expected synthetic subjects without message bodies or attachments, and unavailable history never appears as an empty mailbox.

## 4. Gate pull requests on the isolated E2E suite

- [x] 4.1 Add a dedicated PR workflow job that prepares the isolated stack, runs the service and browser E2E flows, bounds startup waits, and publishes useful failure logs; verify a required-flow failure fails the job.
- [x] 4.2 Verify the complete E2E job succeeds from a clean runner and that existing unit, component, integration, Podman, install-smoke, and security-scan jobs remain intact.
