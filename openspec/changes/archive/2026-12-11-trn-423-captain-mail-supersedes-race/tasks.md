# Tasks

## 1. Merge the lock acquisitions

- [x] 1.1 In `transport/captain.py` `_append_captain_mail`, restructure the two
  registry lock acquisitions into one: inside a single `with registry:` block,
  read `supersedes_id`, call a helper to generate `message_id` only (not the full
  format — `message_id = _generate_message_id()`), and write `last_captain_message_id`
  tentatively. Hold the generated `message_id` and `supersedes_id` for use outside
  the lock. `_format_captain_mail` and `container_exec_checked` remain outside the lock.
  The registry write of `last_captain_message_id` moves to AFTER `container_exec_checked`
  succeeds (see task 1.2).

- [x] 1.2 Move the `last_captain_message_id` write to after `container_exec_checked`
  completes without raising. If delivery raises, do not write the new Message-ID.
  This requires a second narrow lock acquisition post-delivery, or restructuring
  `_append_captain_mail` to pass the new ID back to the caller for a post-delivery
  registry update. Choose the approach that minimises lock hold time.
  Verify: `python3 -m pytest tests/unit/test_captain.py -q` passes.

## 2. Tests

- [x] 2.1 Add a test for the concurrent ordering case: mock `_format_captain_mail`
  to introduce a delay, dispatch two threads calling `_append_captain_mail` for
  the same crew, assert the resulting `last_captain_message_id` values form a linear
  chain (one supersedes the other, not both superseding the same ID).

- [x] 2.2 Add a test for the failed-delivery case: mock `container_exec_checked` to
  raise, call `_append_captain_mail`, assert `last_captain_message_id` is unchanged.

## 3. Verification

- [x] 3.1 Run `bash scripts/run.sh --unit` and confirm it passes.

## Workflow follow-up

- Archive this change after verification.
