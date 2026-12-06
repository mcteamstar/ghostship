# Tasks

## 1. Bound stopped-mailbox archive reads

- [x] 1.1 Add a shared stopped-mailbox archive reader using an 8 MiB `SpooledTemporaryFile` rollover and a fixed 64 MiB per-mailbox ceiling; verify it accepts an archive at the limit and stops, closes the response, and raises the unavailable error above the limit.
- [x] 1.2 Route Radar mailbox history and Captain's stopped-container fallback through the shared reader; verify Radar returns its existing unavailable response and Captain omits unavailable mailbox subjects without partial data.
- [x] 1.3 Add focused archive-reader and caller tests for successful parsing, overflow, and cleanup on parse/read errors; verify the mail-related test suite passes.

## 2. Make source hashing deterministic and shell-free

- [x] 2.1 Replace the shell pipeline with sorted Python traversal and incremental content hashing of relative `transport/` paths; verify repeated runs return the same hash and paths containing spaces or shell metacharacters are handled as data.
- [x] 2.2 Add hash tests for ordering, content changes, and unusual paths; verify the installer test suite passes and the resulting label is independent of the clone's absolute path.

## 3. Add safe installer API-key input

- [x] 3.1 Add `--api-key-stdin` to install and setup, reject simultaneous stdin and literal-key options, and retain legacy `--api-key`; verify both stdin options work and neither command prints the key.
- [x] 3.2 Make `--client-only` forward the key to `ghostship setup` over stdin instead of child-process arguments; verify the setup argv contains no key and client configuration still receives it.
- [x] 3.3 Add deliberate optional hidden API-key entry to the interactive installer; verify input is not echoed and declining or entering blank preserves config, explicit opt-out, and external-bind validation behavior.
- [x] 3.4 Update install/setup help and `docs/auth.md` to prefer stdin or hidden input and mark literal `--api-key` as process-list-visible; verify documented commands match both CLI help texts.
