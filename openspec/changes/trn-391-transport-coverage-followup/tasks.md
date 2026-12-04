# Tasks

## 1. Cover missing gateway and security behavior

- [ ] 1.1 Extend gateway integration coverage with a GET 503 retry and a network-error recovery where a successful probe avoids restart. Assert returned results, bounded calls, and restore behavior.
- [ ] 1.2 Exercise the presently uncovered busy, session-gone, session-starting, and restore-failed refusal classifications. Verify method-specific recovery for those responses where it differs, including the steer follow-up path and the uncertain outcome of an unacknowledged write.
- [ ] 1.3 Verify bearer throttle environment overrides, invalid values and warnings, and defaults. Add focused tests for secret precedence and read errors, redaction installation, and audit event fields without secret material. Run the focused auth, security, and gateway test files.

## 2. Extend the isolated PR harness after TRN-381

- [ ] 2.1 Order and stop a Captain through Transport against a disposable crew. Verify activation and then paused scheduling using the status entry point, with bounded polling and unconditional cleanup.
- [ ] 2.2 Supply a disposable file with per-run contents and dispatch a task that reads it through the fake ACP crew. Verify pickup returns data derived from those bytes and that missing or wrong content fails the test.
- [ ] 2.3 Run both flows in the TRN-381 PR E2E job and verify assertion failures fail the job and preserve its cleanup. Retain the keyed dashboard, batch/bundle, and browser coverage already supplied by TRN-381.
