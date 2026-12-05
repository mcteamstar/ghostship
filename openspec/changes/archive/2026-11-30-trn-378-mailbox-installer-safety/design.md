# Design

## Context

See `proposal.md` for motivation. The stopped-mailbox paths in `transport/mail_subjects.py` and `transport/captain.py` currently join streamed archive chunks into one `bytes` object. Transfer extraction limits in `transport/files.py` do not cover these reads. `install_main.py` also hashes source through a shell pipeline built from the repository path and accepts the API key through `argparse`.

## Goals / Non-Goals

**Goals:**
- Bound both memory and temporary storage used to read a stopped crew's mailbox archive.
- Preserve the existing mailbox response and Captain best-effort behavior for archives within the limit.
- Remove shell interpretation from source hashing and add a non-argv secret input path without breaking existing automation.

**Non-Goals:**
- Change message delivery, mailbox retention, or crew-local mail access.
- Change the completed upload/archive limits from TRN-346.
- Remove the legacy `--api-key` flag in this change.

## Decisions

1. **Share a bounded archive reader.** Add one helper used by Radar mailbox history and Captain's stopped-container fallback. Stream chunks into a `SpooledTemporaryFile` with an 8 MiB in-memory rollover threshold and a fixed 64 MiB total per-mailbox ceiling. Parse the completed bounded tar from the seekable spool; always close both spool and HTTP response in `finally`. On overflow, stop reading and raise a dedicated mailbox-unavailable error. Radar maps that to its existing unavailable response; Captain keeps its existing best-effort behavior and omits that mailbox's subjects. The ceiling is separate from the 1 GiB transfer expansion cap because mail metadata reads need a much smaller bound.
2. **Use stable Python source hashing.** Walk `transport/` with sorted directory and file names, hash each file incrementally, then hash the sorted relative-path/digest pairs. This treats spaces and shell metacharacters as ordinary path data and makes the source label independent of the clone's absolute location. A changed hash only affects the transport image's source-hash label and may cause one normal rebuild.
3. **Keep API keys out of child process arguments.** Add `--api-key-stdin` to both `ghostship install` and `ghostship setup`. In client-only mode, the installer passes the key to the setup subprocess over stdin. Add a deliberate optional hidden API-key entry to the interactive installer; declining it leaves existing config resolution, explicit `network.api_key: false`, and external-bind validation unchanged. The interactive prompt is not triggered merely because a non-loopback bind was selected. Reject simultaneous stdin and literal-key options where both are accepted. Keep literal `--api-key` options for compatibility, mark them as process-list-visible, and never include key values in logs or diagnostics.

## Risks / Trade-offs

- **[Large legitimate mailbox exceeds 64 MiB]** → Return history as unavailable instead of consuming unbounded resources; keep the fixed ceiling as a named constant and document it.
- **[Hash algorithm change updates the OCI label]** → Keep the hash input deterministic and add tests for repeatability and paths with spaces; the expected impact is a label change and ordinary rebuild.
- **[Legacy literal API-key flag remains visible in argv]** → Preserve it only for compatibility, provide stdin/hidden-prompt paths as the documented default, and use stdin when forwarding a key to the client-only setup subprocess.

## Migration Plan

No stored data migration is required. Existing scripts using `--api-key` continue to work. Oversized stopped mailboxes may now report unavailable rather than loading without a bound. Reverting the code restores the old read behavior and hash label.
