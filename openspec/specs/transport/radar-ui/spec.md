# transport/radar-ui Specification

## Purpose

Defines what an operator sees and can do in the Radar browser UI: the fleet view, crew detail, filtering, refresh and error states, themes, layout and accessibility. It is independent of how the UI is built or served.

## Requirements

### Requirement: Radar preserves existing fleet behavior
Radar SHALL retain the fleet table, grouped crew state, newest-created default ordering, Last Task sort, Captain badges with staleness, gateway warnings, crew detail with tasks and mailbox history, copy crew ID, the `#crew=<id>` deep link, the active crew count in the page title and the last-refreshed time.

#### Scenario: Deep link opens a crew
- **WHEN** an operator loads Radar with `#crew=<id>` for a listed crew
- **THEN** that crew's detail is expanded after the first fleet load

#### Scenario: Ordering and sort unchanged
- **WHEN** the fleet loads with no sort selected
- **THEN** each section lists crews newest created first, and selecting Last Task sort orders each section by last task

#### Scenario: Title and refresh time
- **WHEN** a fleet refresh succeeds
- **THEN** the page title shows `Fleet Radar (N active)` for the current running count and the status area shows the time of the refresh

#### Scenario: Stopped crew gateway warning unchanged
- **WHEN** a stopped crew reports an unreachable gateway
- **THEN** its row appears under Asleep without a gateway warning

### Requirement: UI state survives fleet polling

Radar SHALL keep open crew details, loaded detail content, the filter text, the sort selection and scroll position across each five-second fleet refresh and SHALL NOT clear or re-fetch them because new fleet data arrived.

#### Scenario: Open detail across a poll
- **WHEN** a crew detail is open and a fleet refresh completes
- **THEN** the detail stays open with its loaded agents and mailbox subjects, and no new detail request is sent

#### Scenario: Filter across a poll
- **WHEN** the operator has typed a filter and a fleet refresh completes
- **THEN** the filter text and the filtered rows are unchanged

#### Scenario: Polling pause while a detail is open
- **WHEN** a crew detail is open and the last fleet fetch succeeded less than 25 seconds ago
- **THEN** Radar skips the scheduled fleet fetch

### Requirement: Fleet summary and capacity

Radar SHALL show the fleet's launch-capacity stats in the header: **Afloat** (active slot usage), **Free Memory**, and **Free Disk**. It SHALL NOT show a separate Asleep count in the header. If the fleet supplies a maximum active crew count, Radar SHALL include it as the denominator in the Afloat stat. Afloat counts both `running` and `launching` crews.

#### Scenario: Summary shown
- **WHEN** two crews are running and the fleet reports a maximum of three active crews
- **THEN** the fleet summary shows Afloat 2 / 3, Free Memory, and Free Disk — with no Asleep stat

#### Scenario: Capacity data absent
- **WHEN** the maximum active crew count or free host memory is absent
- **THEN** Radar shows the plain Afloat count when no maximum is available and omits Free Memory when absent

### Requirement: Crew filter is always available

Radar SHALL show a crew filter at all fleet sizes. It SHALL match crew ID and comp, case-insensitively, and SHALL tell the operator when no crew matches.

#### Scenario: Filter on a small fleet
- **WHEN** the fleet has three crews
- **THEN** the filter input is visible

#### Scenario: Filter matches nothing
- **WHEN** the filter text matches no crew
- **THEN** Radar shows a "no crews match" state and does not show "No crews registered"

### Requirement: Loading, empty, error and stale states

Radar SHALL distinguish first load, an empty fleet, a failed fetch and stale data. It SHALL keep showing the last good data when a later fetch fails and SHALL mark it stale after 15 seconds and critically stale after 30 seconds without a successful fetch.

#### Scenario: First load
- **WHEN** no fleet response has arrived yet
- **THEN** Radar shows a loading state, not an empty-fleet message

#### Scenario: Fetch fails after a success
- **WHEN** a fleet fetch fails after an earlier success
- **THEN** the last data remains visible with an error message, and the stale indicators appear at 15 and 30 seconds

#### Scenario: Transport unreachable
- **WHEN** the fleet fetch returns 502, 503 or 504
- **THEN** the error message says the transport is unreachable

### Requirement: Uplift changes presentation, not content

Radar SHALL show every field and offer every action that the pre-migration UI did, except scheduled jobs, which Radar no longer requests (see "No scheduled-jobs request"). Radar MAY show sender, receiving mailbox and timestamp for mailbox history. Radar SHALL NOT show mail bodies or attachments. Presentation, grouping and layout MAY differ. Radar SHALL NOT request data from a route that no portal route serves.

#### Scenario: Every existing field remains
- **WHEN** a crew detail is open
- **THEN** every item the earlier UI actually displayed (image version, each agent task's agent, ID, done state and elapsed time, Captain schedule, current task and check-in times, mailbox subjects, the Credentials action) is still visible or reachable in the redesigned detail

#### Scenario: No new mailbox data
- **WHEN** mailbox subjects are displayed
- **THEN** Radar shows subjects and allowed history metadata without message bodies or attachments

#### Scenario: No scheduled-jobs request
- **WHEN** an operator opens a running crew's detail
- **THEN** Radar sends no request to `/crews/<id>/api/crons` and shows no Scheduled jobs section

### Requirement: Agent tasks are grouped and scannable

Radar SHALL present a crew's agent tasks as cards grouped into running and finished, running first, each card showing the agent name, short task ID, done state and elapsed time. Running tasks SHALL be visually distinct and counted in the group heading, and finished tasks MAY be collapsed behind their count while remaining reachable.

#### Scenario: Mixed running and finished tasks
- **WHEN** a crew has two running tasks and eleven finished tasks
- **THEN** the two running tasks appear first as distinct cards under a "running" heading showing a count of 2, and the finished tasks sit under a heading showing a count of 11

#### Scenario: Finished tasks collapsed
- **WHEN** finished tasks are collapsed
- **THEN** an operator can expand them with the keyboard or pointer and see each task's agent name, short ID and elapsed time

#### Scenario: Unknown agent name
- **WHEN** a task reports an empty agent name
- **THEN** the card shows a neutral "unknown agent" label and the task is still listed

#### Scenario: No active tasks
- **WHEN** a running crew reports no running tasks
- **THEN** Radar shows "No active tasks." as the empty state for the running group

### Requirement: Mailbox subjects are grouped by mailbox
Radar SHALL provide receiving mailbox grouping as an option in history. Each group SHALL show its mailbox name and delivery count. Subjects SHALL wrap.

#### Scenario: Group history by receiving mailbox
- **WHEN** the operator selects To
- **THEN** Radar groups the available deliveries by their receiving mailbox with a count for each group

#### Scenario: Mailboxes with and without subjects
- **WHEN** the operator views unfiltered history grouped by receiving mailbox and `captain` holds 2 subjects and `ghost` holds none
- **THEN** the `captain` section shows a count of 2 and both subjects, and the `ghost` section shows `No messages.`

#### Scenario: Long subject
- **WHEN** a subject is 200 characters long
- **THEN** the full subject is readable by wrapping, without horizontal scrolling

#### Scenario: Mailboxes cannot be read
- **WHEN** the history read fails
- **THEN** Radar shows a single unavailable state for the crew’s mailbox history

### Requirement: Agents and mailbox sections report load failures

Radar SHALL show a loading state for each of the agents and mailbox-subject sections while its request is pending, and an explicit unavailable state when it fails. It SHALL NOT show a failed section as empty, and a failure in one section SHALL NOT change another.

#### Scenario: Agents request fails
- **WHEN** the agents request for an open crew fails
- **THEN** the agents section shows an unavailable state, not "No active tasks"

#### Scenario: One section fails
- **WHEN** the agents request fails while mailbox subjects load
- **THEN** the mailbox section displays its data normally

#### Scenario: Section is genuinely empty
- **WHEN** a request succeeds with no entries
- **THEN** the section shows its empty state, which differs from the unavailable state

### Requirement: Expired session is reported clearly

Radar SHALL interpret a login redirect or an HTML response to a data request as session expiry. It SHALL restore the session through same-origin login when a saved key is available, or present an explicit sign-in state.

#### Scenario: Poll after session expiry
- **WHEN** a fleet poll is redirected to `/dashboard/login` and no saved key exists
- **THEN** Radar shows "Session expired, sign in again" with a sign-in link and stops showing parse errors

#### Scenario: Poll after session expiry with a saved key
- **WHEN** a fleet poll is redirected to `/dashboard/login` and a saved key exists
- **THEN** Radar opens the login flow with the current location preserved so a valid key can restore the session and return to the page

#### Scenario: Poll after session expiry without a saved key
- **WHEN** a fleet poll is redirected to `/dashboard/login` and no saved key exists
- **THEN** Radar shows "Session expired, sign in again" with a sign-in link and stops showing parse errors

#### Scenario: Detail fetch after session expiry
- **WHEN** a crew detail request is redirected to the login page and no saved key exists
- **THEN** the detail shows the same session-expired state

#### Scenario: Login page served as a 200
- **WHEN** a request is answered with HTTP 200 and an HTML body
- **THEN** Radar handles it as session expiry and follows the saved-key or manual-login path

#### Scenario: Empty 200 is not a session expiry
- **WHEN** a request is answered with HTTP 200, no content type and an empty body
- **THEN** Radar treats it as a failed request for that section and does not show "Session expired, sign in again"

#### Scenario: Expiry error remains actionable
- **WHEN** Radar detects a login redirect or HTML response
- **THEN** it preserves the current location for saved-key sign-in or shows Session expired, sign in again with a login link, without a JSON parse error

#### Scenario: Unexpected response is a request failure
- **WHEN** a data response is empty or its body is neither JSON nor HTML
- **THEN** Radar treats it as an ordinary request failure

### Requirement: Light and dark themes

Radar SHALL render in a light or dark theme following the operating system preference and SHALL keep text and status colours at WCAG AA contrast in both.

#### Scenario: System prefers dark
- **WHEN** the browser reports a dark colour scheme preference
- **THEN** Radar renders with the dark theme without a reload prompt

#### Scenario: Preference changes while open
- **WHEN** the system preference changes while Radar is open
- **THEN** Radar switches theme without a reload

### Requirement: Responsive layout
Radar SHALL remain usable at viewport widths down to 360 CSS pixels without horizontal page scrolling, showing each crew's name and expand control, and conveying its state with a group heading or badge, at every width.

#### Scenario: Narrow viewport
- **WHEN** the viewport is 360 CSS pixels wide
- **THEN** the page does not scroll horizontally and every crew shows its name and expand control under its state group, with distinct states labeled where needed

### Requirement: Keyboard and screen-reader access

Radar SHALL let an operator expand and collapse a crew, copy a crew ID, open a dashboard link and use the filter and sort by keyboard alone. It SHALL expose each control with an accessible name and expansion state, and SHALL announce refresh errors.

#### Scenario: Expand by keyboard
- **WHEN** an operator focuses a crew's expand control and presses Enter or Space
- **THEN** the detail toggles and the control reports its expanded state

#### Scenario: Error announced
- **WHEN** a fleet fetch fails
- **THEN** the error message is exposed in a live region for assistive technology

#### Scenario: Copy by keyboard
- **WHEN** an operator activates the copy control for a crew by keyboard
- **THEN** the crew ID is copied and the control confirms it without expanding the row

### Requirement: Copy feedback follows the latest operation
The crew ID copy control SHALL display feedback only for the latest copy operation while mounted. An earlier asynchronous result or timer SHALL NOT replace or clear newer feedback. Unmounting SHALL invalidate pending operations and cancel their feedback timers.

#### Scenario: Copy operations resolve out of order
- **WHEN** a newer copy operation completes before an earlier operation
- **THEN** the earlier result does not replace the newer operation's feedback

#### Scenario: An older feedback timer expires
- **WHEN** a later copy operation is still showing feedback as an earlier operation's timer expires
- **THEN** the earlier timer does not clear the later feedback

#### Scenario: Clipboard write resolves after unmount
- **WHEN** the copy control unmounts while a clipboard write is pending and that write later resolves
- **THEN** it does not update feedback or schedule a feedback timer

### Requirement: Radar preserves the Refresh auth action

Radar SHALL show a Credentials section with a Refresh auth button in each open crew detail. Activating it SHALL send one same-origin `POST /api/crews/{crew_id}/auth/refresh` with no body and SHALL show the returned outcome in that crew's detail.

#### Scenario: Outcome shown with a fixed label
- **WHEN** the refresh response status is `refreshed`, `pending_on_wake`, `current`, `recreate_required`, `credential_missing` or `refresh_failed`
- **THEN** Radar shows that outcome's fixed label and tone, and the transport's guidance message as escaped text, falling back to the outcome's default text when none is sent

#### Scenario: Unrecognised result
- **WHEN** the response is OK but its status is not a known outcome, or its body is not valid JSON
- **THEN** Radar shows "Refresh result unknown" as an error and does not render any response content as markup or style

#### Scenario: One request at a time
- **WHEN** a refresh for a crew is in flight
- **THEN** that crew's button is disabled and marked busy, including after a fleet refresh redraws the table, and activating it again sends no second request

#### Scenario: Outcome kept while the detail stays open
- **WHEN** a refresh finishes and a later fleet refresh arrives while the detail remains open
- **THEN** the outcome stays visible, and it is cleared when the detail is collapsed and reopened

### Requirement: Refresh auth failures are reported distinctly

Radar SHALL tell the operator whether a refresh did not complete because the session expired, Radar rejected the request, the transport was unavailable, or the network failed. It SHALL NOT show any of these as a refresh outcome.

#### Scenario: Session expired during refresh
- **WHEN** the refresh request is redirected to the login page or answered with an HTML page
- **THEN** Radar shows "Session expired" with a sign-in link and nothing is reported as refreshed

#### Scenario: Request rejected or transport unavailable
- **WHEN** the response is 403, or 502, 503 or 504, or another non-OK status
- **THEN** Radar shows "Refresh did not complete" with a reason specific to a same-origin rejection, a transport problem, or an unexpected status

#### Scenario: Network failure
- **WHEN** the request fails before any response arrives
- **THEN** Radar shows "Refresh did not complete" with a network error message and re-enables the button

#### Scenario: No answer within 75 seconds
- **WHEN** a refresh request has received no answer 75 seconds after it was sent
- **THEN** Radar aborts the request and shows "Refresh did not complete: no answer after 75 seconds. It may still finish; check the crew and retry." as a notice that is not one of the six fixed outcomes
- **THEN** the button is re-enabled, and a second refresh may be sent
- **THEN** an answer that arrives after the timeout is ignored and does not change the notice

#### Scenario: Slow refresh is not mistaken for a hang
- **WHEN** a refresh request has been in flight for 10 seconds
- **THEN** the button stays disabled and a "Still working…" note is shown beside it until the request settles, times out or fails

### Requirement: Fleet triage controls

Radar SHALL provide search, All, Afloat, Asleep and Needs attention filters, and a consistent labeled sort menu across List and Cards at every supported width. Search and status filters SHALL combine. The Afloat filter SHALL match crews with status `running` or `launching`.

#### Scenario: Triage a mixed fleet on a phone
- **WHEN** the operator selects Needs attention, enters a crew ID or comp search and selects a Last Task sort direction at 360 CSS pixels
- **THEN** Radar shows only matching crews with attention signals in the requested sort order within their groups
- **AND** every control is visible and operable without horizontal page scrolling

#### Scenario: No matching crews
- **WHEN** the current filters produce no matches in a populated fleet
- **THEN** Radar explains that no crews match and offers a control to clear filters

#### Scenario: Use the same sort across layouts
- **WHEN** the operator chooses creation order or a last-task direction and switches between List and Cards
- **THEN** the sort menu shows the selected choice and both views apply it within each crew group

#### Scenario: Status determines triage placement
- **WHEN** the fleet includes running, launching, confirmed stopped, and other crews
- **THEN** Afloat matches running and launching, Asleep matches confirmed stopped, and other included states appear under Other

#### Scenario: Attention follows health and Captain state
- **WHEN** a crew has an unhealthy running gateway or a stale enabled Captain under the existing rule
- **THEN** the crew appears under Needs attention, while a stopped state alone does not qualify

### Requirement: Responsive crew inspector

Radar SHALL expose a single selected crew alongside the fleet on wide screens and in a full-width inspector with Back to fleet on narrower screens. Existing dashboard and credential actions SHALL retain their API contracts.

#### Scenario: Return from a crew on a narrow screen
- **WHEN** an operator opens a crew from a filtered list and returns to the fleet
- **THEN** Radar restores the filter, sort and list scroll position, with any adjustment needed to keep the focused control visible
- **AND** focus returns to the inspected crew control or the filter if that crew is unavailable

#### Scenario: Switch crews during a pending request
- **WHEN** an operator selects a different crew before the previous crew's detail or credential refresh completes
- **THEN** the previous response never populates the current inspector
- **AND** returning to a crew with a pending credential refresh does not allow a duplicate refresh request

#### Scenario: Follow crew history
- **WHEN** an operator opens a valid crew hash directly or navigates with browser Back or Forward
- **THEN** Radar shows the crew identified by the hash or the fleet view when no crew is selected

#### Scenario: A poll removes the selected crew
- **WHEN** a successful fleet response no longer contains the selected crew
- **THEN** Radar clears the selection and informs the operator while preserving the fleet controls

#### Scenario: Browse crews without returning to the list
- **WHEN** the selected crew is in the filtered fleet and another crew is available in the current sort order
- **THEN** previous and next controls move through that sequence without clearing filters or changing the active inspector view
- **AND** the current position and available directions are visible, the crew hash changes, and focus moves to the new crew heading

#### Scenario: Open an assigned dashboard
- **WHEN** a stopped crew has an assigned dashboard
- **THEN** Radar labels the action as waking and opening the dashboard and opens the assigned URL in a new tab
- **AND** a crew without an assigned dashboard has no open action and shows its assignment state in Overview

#### Scenario: Open detail from the fleet
- **WHEN** the operator opens a crew from the fleet with no inspector already open
- **THEN** Radar opens the Messages view and makes Overview available in the same inspector

#### Scenario: Navigate a long crew view on a narrow screen
- **WHEN** the operator scrolls through a crew view with enough viewport height for pinned navigation
- **THEN** Back to fleet and any available previous and next crew controls stay reachable
- **AND** the return-to-heading action moves both scroll and focus to the crew title

#### Scenario: Inspector sections and actions remain accessible
- **WHEN** the inspector is open at a supported width
- **THEN** the header shows crew identity, status, and available dashboard and copy-ID actions, and Messages and Overview are selectable

#### Scenario: Overview and Messages retain their content
- **WHEN** an operator switches inspector sections
- **THEN** Overview provides metadata, tasks, Captain and Refresh auth, and Messages provides mailbox history

### Requirement: Fleet presentation and header

Radar SHALL show fleet totals, freshness, and connection errors in a full-width Ghostship Radar header. List and Cards SHALL share results and crew actions. Fleet controls and result count SHALL appear above the results without a one-item Fleet sidebar.

#### Scenario: Switch presentation while inspecting a crew
- **WHEN** an operator switches between List and Cards
- **THEN** search, status filter, sort order and selected crew are preserved
- **AND** crew status, attention cues and available dashboard and copy actions remain accessible

#### Scenario: Scan a long desktop list
- **WHEN** an operator scrolls the fleet results in a desktop pane with room for independent scrolling
- **THEN** fleet controls stay available and the visible table column headings stay aligned with both groups
- **AND** using a dashboard or copy action does not change the selected crew

#### Scenario: Header may condense on a phone
- **WHEN** a phone inspector is open for a selected crew
- **THEN** the header can condense while fleet connection errors remain visible

#### Scenario: Fleet groups share columns where space permits
- **WHEN** List has room for a table
- **THEN** Active, Asleep, and Other use the same columns

#### Scenario: Compact list retains actions and state
- **WHEN** List uses the compact layout
- **THEN** selection, quick actions, gateway health, Captain warnings, crew-sent mail totals and available last-task times remain discoverable

#### Scenario: List communicates status by group
- **WHEN** List shows Active and Asleep crews
- **THEN** the headings indicate state without repeating badges on every row, and other statuses retain their own labels

### Requirement: Fleet shows internal mail activity
Radar SHALL show each crew's retained unique crew-sent mail count with the concise label `Mail` in List and Cards. It SHALL NOT show a mail activity sparkline, one-hour count, or separate mail refresh status copy. The activity summary SHALL refresh independently of the five-second fleet poll.

#### Scenario: Crew has retained sent mail
- **WHEN** a crew has retained crew-originated messages
- **THEN** Radar shows the retained unique total in List and Cards
- **AND** multiple recipient copies of one Message-ID count once, while messages from `admiral@localhost` do not count as crew-sent mail

#### Scenario: Crew has no sent mail
- **WHEN** the activity summary succeeds and the crew has no retained crew-sent messages
- **THEN** Radar shows a total of zero

#### Scenario: Activity data is unavailable
- **WHEN** Radar cannot load a crew's activity summary
- **THEN** it shows an unavailable state for that crew rather than presenting zero as a successful count

### Requirement: Crew mailbox history

Radar SHALL show bounded, authenticated, read-only mailbox history for the selected crew in a dedicated Messages view. It SHALL include delivery subjects and metadata when available and SHALL exclude bodies and attachments.

#### Scenario: Regroup history
- **WHEN** the operator switches from Time to From or To
- **THEN** Radar regroups the same deliveries with consistent ordering and wraps long subjects

#### Scenario: Metadata missing from retained mail
- **WHEN** a delivery has no usable sender, timestamp or subject
- **THEN** Radar labels the missing values, keeps the delivery visible and places undated deliveries after dated ones

#### Scenario: History is unavailable or capped
- **WHEN** the history read fails or reaches its configured limit
- **THEN** Radar distinguishes an unavailable response from an empty mailbox and indicates when a successful snapshot is limited

#### Scenario: Read a long message history
- **WHEN** the operator scrolls mail in the desktop inspector
- **THEN** they can still change search, mailbox scope and grouping or refresh the snapshot
- **AND** they can identify the active date or group without returning to the top

#### Scenario: Jump to a group in the current view
- **WHEN** multiple nonempty groups match the active query and mailbox scope
- **THEN** the operator can choose a date, sender or mailbox according to the current grouping and jump directly to its heading
- **AND** focus moves to that heading in the current view without changing the query, scope or grouping

#### Scenario: Messages retains crew context
- **WHEN** an operator opens Messages
- **THEN** the shared header keeps crew identity, status and actions accessible

#### Scenario: History scrolls within the desktop inspector
- **WHEN** the desktop inspector has room for independent scrolling
- **THEN** history controls remain above the scrolling results and the current group heading stays visible as its rows scroll

#### Scenario: History grouping and selection preserve delivery detail
- **WHEN** an operator views or groups mailbox history
- **THEN** the default is newest-first, Time, From and To group by date, sender and receiving mailbox respectively, and deliveries stay newest-first within groups with available subject, time, sender and recipient

#### Scenario: Refresh communicates snapshot time
- **WHEN** an operator views the refresh control
- **THEN** its icon has an accessible name and shows the snapshot time when available

### Requirement: Mailbox history timeout covers the proxy request window
Radar SHALL allow mailbox history requests to complete for at least the configured upstream proxy timeout plus response handling time. If the proxy times out, Radar SHALL show an unavailable or timeout state and SHALL NOT present the result as an empty mailbox.

#### Scenario: Mailbox response arrives after the general browser timeout
- **WHEN** mailbox history responds after the browser's general request timeout but within the configured mailbox request budget
- **THEN** the browser keeps the request active and renders the returned history

#### Scenario: Mailbox proxy request times out
- **WHEN** the proxy returns its timeout or unreachable response
- **THEN** Radar shows mailbox history as unavailable with its retry action available

### Requirement: Fleet freshness stays visible during outages
Radar SHALL keep the last successful refresh time visible beside the fetch error and label stale and critically stale fleet data in text at the existing thresholds. It SHALL announce error and severity transitions without announcing every successful poll.

#### Scenario: Fleet polling fails after a successful refresh
- **WHEN** Radar keeps a successful fleet snapshot after polling fails
- **THEN** the operator can read when the snapshot last refreshed and whether it is stale or critically stale
- **AND** a subsequent successful poll clears the error and stale labels

### Requirement: Mailbox history loads with the selected crew
Radar SHALL load history when a crew is selected, retain it while that crew stays selected and avoid loading history for unselected crews. It SHALL allow retry after failure and prevent results from a previous selection from appearing in the current inspector.

#### Scenario: Inspect a crew
- **WHEN** the operator opens a crew
- **THEN** the inspector opens Messages when entering from the fleet
- **AND** one mailbox history request is sent for the selected crew

#### Scenario: Keep the selected history
- **WHEN** the selected crew remains open while the fleet polls
- **THEN** Radar retains the loaded history and grouping without a duplicate read

#### Scenario: Switch crews while history is loading
- **WHEN** the operator switches crews before the history response arrives
- **THEN** Radar cancels the pending read and never renders the previous crew's response in the new inspector

#### Scenario: Review crew details and return to messages
- **WHEN** the operator switches to Overview and back while the same crew remains selected
- **THEN** the loaded history, search, mailbox scope and grouping remain available without a repeat mail read

### Requirement: Readable fleet triage across pane widths
Radar SHALL use neutral treatment for routine stopped crews, make Captain state explicit where shown, and preserve visible text warnings for crews needing attention.

#### Scenario: Fleet is stopped
- **WHEN** crews are routinely stopped
- **THEN** their state is legible without being styled as an error

#### Scenario: Fleet pane is narrow
- **WHEN** the viewport or open inspector reduces the fleet pane width
- **THEN** crew identity, operational state and available actions remain usable without horizontal scrolling
- **AND** omitted secondary data remains reachable in the inspector

### Requirement: Crew snapshot freshness
Radar SHALL show the last successful read time for displayed task and mail snapshots and offer independent refresh for mailbox history and running task snapshots.

#### Scenario: Refresh fails after a successful read
- **WHEN** the operator refreshes a section and the request fails
- **THEN** Radar keeps the previous snapshot and timestamp, shows the failure and offers retry

#### Scenario: Crew changes during refresh
- **WHEN** the operator switches crews while a refresh is pending
- **THEN** its response does not replace the new crew’s data

### Requirement: Readable mailbox delivery metadata
Radar SHALL prioritize the subject, show sender and recipient clearly, and make the full sender address accessible when a shorter label is shown.

#### Scenario: Local address carries a task suffix
- **WHEN** a delivery has a recognized task-qualified local sender
- **THEN** the sender label is concise and the full sender remains available
- **AND** sender grouping preserves distinct addresses

#### Scenario: Timestamp is unavailable
- **WHEN** a delivery has no valid timestamp
- **THEN** the chronological view places it in a clearly labeled undated group after dated deliveries

### Requirement: Search retained mailbox history
Radar SHALL provide case-insensitive search over retained subjects, sender identities and recipients in the selected crew. Radar SHALL allow filtering to a receiving mailbox independently from grouping, apply that scope together with search, and report the count of retained deliveries that match.

#### Scenario: Search with grouping enabled
- **WHEN** the operator searches in any grouping mode
- **THEN** only matching deliveries are shown, with the selected grouping and applicable retention notice

#### Scenario: No deliveries match
- **WHEN** a query produces no matches in a nonempty snapshot
- **THEN** Radar shows a no-match state and lets the operator clear message filters

### Requirement: Radar offers a header logout action
When a remembered API key exists for the current origin, Radar SHALL show an accessible Logout button at the top right of the header. Successful logout SHALL clear the local key, revoke the current `gs_session` through the existing CSRF-protected endpoint, and navigate to the login page.

#### Scenario: Operator logs out
- **WHEN** an operator selects Logout and the logout request succeeds
- **THEN** Radar removes the saved key, the server revokes and clears the session cookie, and the browser returns to the login page

#### Scenario: Open-access install has no remembered key
- **WHEN** Radar is used on an install that has no saved key for the current origin
- **THEN** the header does not offer a logout action that cannot log out an authenticated session

#### Scenario: Logout request fails
- **WHEN** the server cannot confirm logout
- **THEN** Radar has already removed the saved key, reports that session revocation did not complete, and offers a retry instead of claiming the session was revoked

### Requirement: Radar shows Podman free disk in the fleet summary

Radar SHALL display **Free Disk** alongside available memory in the fleet summary, using the fleet payload's Podman storage reading. It SHALL format byte values in readable units and display Unavailable when the field is null or absent.

#### Scenario: Disk is nearly full
- **WHEN** fleet status reports less than one GiB of available storage, including a measured zero
- **THEN** Radar displays the measured value without rounding a positive reading down to zero

#### Scenario: Older transport or missing measurement
- **WHEN** the fleet response omits the disk field or supplies null
- **THEN** Radar shows Free Disk as Unavailable and the rest of the fleet remains usable

### Requirement: Radar opens verified Bot threads

The crew inspector SHALL show verified roles including unused Bots and offer a thread link when the crew has an active allocated dashboard and verified slug.

#### Scenario: Unused Banshee is verified

- **WHEN** an operator opens the Bots view of a running crew with a dashboard
- **THEN** Banshee is visible and opens its standing thread

#### Scenario: Crew state changes before navigation

- **WHEN** the operator clicks a Bot link after its crew has stopped or its dashboard route has been removed or reassigned
- **THEN** an existing route for the expected crew uses the normal Portal wake path
- **AND** a removed or reassigned route never opens another crew through the stale link

#### Scenario: Thread link is unavailable

- **WHEN** a crew is sleeping, has no dashboard or a role has no verified slug
- **THEN** Radar shows the reason and leaves the crew dashboard and other inspector actions intact

### Requirement: Radar presents native review report state

Radar SHALL distinguish an empty report list from unsupported or unavailable reads and SHALL direct the operator to the existing Bot dashboard to read a report.

#### Scenario: Operator selects a supported report

- **WHEN** the pilot Bot has published a report
- **THEN** Radar shows report metadata and an authorized dashboard link, and mail remains available

#### Scenario: Gateway lacks report support

- **WHEN** the operator selects a Bot on an older gateway
- **THEN** Radar indicates the feature is unavailable without hiding crew mail or the Bot thread

### Requirement: BotsSection openBot flow is tested

The BotsSection component's `openBot` behavior SHALL have automated behavior tests
covering URL construction, stale-roster handling, error paths, and the double-click
guard.

#### Scenario: openBot navigates to the correct URL
- **WHEN** the user clicks "Open" on a Bot entry
- **THEN** navigation is called with the crew dashboard URL carrying the Bot's
  slug as the `member` parameter and the crew id as the `gs_bot_crew` parameter

#### Scenario: openBot handles a stale-roster response
- **WHEN** the fleet refreshes between click and navigation and the Bot is no longer present
- **THEN** the stale-roster notice is shown without crashing

#### Scenario: Double-click guard prevents duplicate navigation
- **WHEN** the user clicks "Open" twice before the first resolves
- **THEN** only one navigation call is made

### Requirement: Radar UI coverage is enforced in CI

The Radar UI test suite SHALL report line coverage and fail CI when it falls below the
configured threshold.

#### Scenario: Coverage below threshold fails CI
- **WHEN** `npm run coverage` is run and line coverage is below 90%
- **THEN** the command exits non-zero
