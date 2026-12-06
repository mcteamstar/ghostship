# Proposal

## Why

Transport mailbox readers can buffer an entire stopped-crew Maildir archive without a bound, allowing accumulated crew mail to consume host memory. The installer also builds a shell command from its repository path and accepts API keys as literal command-line arguments, leaving avoidable local resource and secret-exposure risks.

## What Changes

- Bound mailbox archive reads before buffering; close streams reliably and report a bounded failure when a mailbox exceeds its limit.
- Replace shell-based transport source hashing with argument-safe filesystem handling so paths with spaces or shell metacharacters work as data.
- Add `--api-key-stdin` to both `ghostship install` and `ghostship setup`, and an optional non-echoing API-key entry in the interactive installer. In `--client-only` mode, pass the key to `ghostship setup` over stdin rather than child-process arguments. Preserve the literal `--api-key` flags for compatibility.
- Add focused coverage for oversized mailbox archives, unusual install paths, and secure secret input.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `mail`: transport-side mailbox metadata reads from stopped crews must have a finite resource bound.
- `cli`: installation must provide an API-key input path that does not put the secret in process arguments.

## Impact

Affected areas include `transport/mail_subjects.py`, Captain's stopped-mailbox fallback in `transport/captain.py`, `bin/lib/install_main.py`, `bin/lib/wizard.py`, `bin/setup.py`, installer CLI help, `docs/auth.md`, and their unit and integration coverage. The optional prompt must not change config precedence, explicit API-key opt-out, or the existing external-bind guard. This is separate from TRN-346's completed transfer/archive limits; it does not change crew governance or restrict crew behavior inside its container.
