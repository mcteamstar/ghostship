# Tasks

## 1. Bound Podman stdin exec

- [ ] 1.1 Bound the attached exec socket with a monotonic deadline. Verify stalls during connect or upgrade, stdin transfer, and response reads close the socket and report a sanitized timeout without replay. Assert a write timeout also bypasses the existing generic socket error handling.
- [ ] 1.2 Extend the existing Podman tests for successful attached I/O and nonzero exits. Verify stdin delivery, output demultiplexing, response handling, and cleanup remain intact.

## 2. Persist signing material safely

- [ ] 2.1 Write and publish a complete private signing key atomically. Verify failing and incomplete writes close resources, clean up temporary output, and keep any existing valid key intact.
- [ ] 2.2 Verify key reuse across restarts, environment override, private mode, and the logged process-local fallback. Run the Podman and signed-file transfer tests.
