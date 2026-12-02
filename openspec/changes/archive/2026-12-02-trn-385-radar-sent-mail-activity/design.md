# Design

## Context

See proposal.md for motivation. `GET /internal/crews` is intentionally registry-only and returns empty `agents` arrays; it must remain cheap for the five-second fleet poll. Radar's existing mailbox-history reader returns at most 50 header summaries per mailbox and is fetched on crew selection, so it cannot supply a fleet count or complete time series. Crew Maildir filenames are created with a delivery-time epoch, and outbound messages carry a unique `Message-ID`.

## Goals / Non-Goals

**Goals:**

- Give the fleet view one aggregate activity response covering all registered crews.
- Count each retained crew-sent logical message once, even when it has copies in multiple recipient mailboxes.
- Show a retained total and a one-minute-bucket cumulative series for the previous 60 minutes.
- Keep message content private and avoid reading crew gateways or changing mailboxes.

**Non-Goals:**

- Count KiroCrew chat replies, task dispatches, or messages sent outside Ghostship's local crew-mail system.
- Maintain a permanent lifetime counter after mail is deleted from crew mailboxes.
- Change mail delivery, mailbox retention, or the existing selected-crew history view.

## Decisions

### Use one fleet-level activity endpoint

Add `GET /internal/crews/mail-activity` and proxy it as `GET /api/crews/mail-activity`. It returns a per-crew summary in one request. Radar refreshes this summary once per minute independently from `GET /api/crews`.

This avoids N browser requests and keeps message scans out of the five-second fleet poll. Extending the existing capped history response would send message metadata the chart does not need and require pagination to count older retained mail. The aggregate response contains only crew ID, retained total, window bounds, bucket counts and per-crew availability.

### Aggregate retained Maildir headers

For each registered crew, scan the retained messages across the eight mailboxes. Read headers only. Count a logical message once by its unique `Message-ID` across recipient copies. Count messages whose `From` is a local crew sender; exclude `admiral@localhost`, which represents inbound standing orders. Do not return `Message-ID`, `From`, subjects or bodies in the API response.

Use the epoch prefix in the Maildir filename as the activity timestamp. It is written by `maildeliver` at receipt and does not depend on the sender-controlled RFC `Date` header. Count all eligible retained messages in the total; include only timestamps within the trailing 60 minutes in the one-minute buckets. The UI derives the cumulative series and last-hour total from these buckets.

### Keep the existing internal fleet contract unchanged

The new activity route is transport-secret-only and separate from `GET /internal/crews`. It reads the container filesystem through the existing bounded Podman archive path, including for stopped crews, without starting a crew or calling its gateway. A failure to read any mailbox for one crew marks only that crew's summary unavailable; the endpoint still returns complete summaries for other crews. Archive-limit failures do not produce partial counts.

### Keep activity polling and rendering independent

Add an activity fetch lifecycle with a 60-second interval and retain the last successful snapshot if a refresh fails, marking its age or failure visibly. Per-crew unavailable results render as unavailable, never as zero. Use a small, dependency-free sparkline with a text alternative that reports the total and one-hour count; preserve list/card and narrow-screen scanability.

## Risks / Trade-offs

- **Large mail archives increase summary time or exceed the archive bound** → Reuse bounded archive reads, scan headers only, and mark an over-limit crew unavailable rather than returning a partial total.
- **Messages without a unique `Message-ID` cannot be reliably deduplicated** → The mail contract already requires unique IDs for outbound messages; exclude malformed records from unique counts and cover them in parser tests.
- **Deleting old messages lowers the retained total** → Label the stat as retained mail total; do not imply it is a permanent lifetime counter.
- **Activity updates are less frequent than fleet state** → Show the activity snapshot time and refresh it independently once per minute.

## Migration Plan

No mailbox migration is required. Ship the Transport endpoint, Radar proxy and UI together. Rollback removes the new endpoint and display while leaving every mailbox unchanged.
