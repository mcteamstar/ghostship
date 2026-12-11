# Proposal

## Why

`_append_captain_mail` in `transport/captain.py` uses two separate lock acquisitions:
the first reads `supersedes_id` and the second writes `last_captain_message_id` after
`message_id` is generated. Between those two acquisitions, a concurrent caller can
read the same `supersedes_id`, generate its own `message_id`, and write its value
first — leaving both messages in the mailbox both claiming to supersede the same
previous message. The Supersedes chain forks. Additionally, `message_id` is persisted
to the registry before `container_exec_checked` delivers the mail; if delivery fails,
a phantom Message-ID sits at the head of the chain permanently.

## What Changes

- Merge the two registry lock acquisitions into one: generate `message_id` and write
  `last_captain_message_id` inside the same critical section as the initial read of
  `supersedes_id`. `_format_captain_mail` moves inside the lock or is restructured so
  only the Message-ID generation (cheap) is in the lock, not the full format.
- Write `last_captain_message_id` only after `container_exec_checked` succeeds, so a
  failed delivery does not leave a phantom ID in the registry chain.

## Capabilities

### New Capabilities
_None._

### Modified Capabilities
- `captain/mail` — the Supersedes chain is now fork-free and phantom-free under
  concurrent orders

## Impact

- `transport/captain.py` — restructure `_append_captain_mail` lock discipline
- `tests/unit/test_captain.py` — add concurrency and delivery-failure tests
