# Design

## Context

`_append_captain_mail` currently uses two separate registry lock acquisitions:

1. `with registry:` — reads `supersedes_id` and `signing_secret`
2. Pure computation — calls `_format_captain_mail(body, signing_secret, supersedes_id)`
   which generates the full message including a fresh `message_id`
3. `with registry:` — writes `last_captain_message_id = message_id`
4. I/O — calls `container_exec_checked` to deliver the mail

The design comment (D-05) documents this split intentionally, but misses two races:
- **Fork race**: between acquisitions 1 and 3, another concurrent call reads the same
  `supersedes_id`, generating its own `message_id`. Both writes in step 3 succeed;
  one overwrites the other, leaving the mailbox with two messages both claiming to
  supersede the same prior ID.
- **Phantom race**: `message_id` is written to the registry (step 3) before delivery
  (step 4). If delivery fails, `last_captain_message_id` holds a phantom ID that no
  delivered message carries.

## Goals / Non-Goals

**Goals:** Fork-free Supersedes chain; phantom-free registry state.

**Non-Goals:** Changing the lock used (the module-level `_registry_lock` is correct),
changing delivery atomicity beyond the registry, or guaranteeing exactly-once delivery.

## Decisions

### 1. Split message_id generation out of _format_captain_mail

`_format_captain_mail` currently generates `message_id` internally. Extract the ID
generation (`f"<{uuid4().hex}@ghostship>"`) into a separate `_generate_message_id()`
helper so it can be called inside the lock cheaply.

### 2. Single critical section for read-generate-tentative-write

Replace the two lock acquisitions with one that covers read, ID generation, and a
tentative intent write. The intent prevents a concurrent caller from using the same
`supersedes_id`:

```python
with registry:
    crew = registry._reg["crews"].get(crew_id, {})
    supersedes_id = crew.get("last_captain_message_id")
    message_id = _generate_message_id()
    # Tentative write — overwritten on failure, confirmed on success
    registry._reg["crews"][crew_id]["last_captain_message_id"] = message_id
```

Then `_format_captain_mail` and `container_exec_checked` run outside the lock as before.

### 3. Confirm or rollback post-delivery

After `container_exec_checked`:
- **Success**: `last_captain_message_id` is already correct — no second lock needed.
- **Failure**: acquire the lock and restore the previous `supersedes_id` (or clear
  the field if there was no prior value).

**Alternative considered**: only write `last_captain_message_id` after successful
delivery (keep it empty during delivery). Rejected: this means a concurrent call
during delivery reads no prior ID and starts a new chain rather than continuing it.
The tentative-write approach preserves chain continuity under concurrent orders.

## Risks / Trade-offs

**[Risk]** A delivery failure rolls back `last_captain_message_id` to the supersedes
value, which is the correct prior head. If the same message is retried, it will
re-use the same `supersedes_id`, which is correct.

**[Risk]** The tentative write is not durable until delivery confirms. A process
crash between the write and the rollback leaves the phantom. This is tolerable — the
existing behavior also left phantoms on failure, and the rollback path reduces the
window to the delivery I/O duration.
