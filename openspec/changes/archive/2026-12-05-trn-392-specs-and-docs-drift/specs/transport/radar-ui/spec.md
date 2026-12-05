# Spec Delta

## MODIFIED Requirements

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

### Requirement: Fleet triage controls

Radar SHALL provide search, All, Active, Asleep and Needs attention filters, and a consistent labeled sort menu across List and Cards at every supported width. Search and status filters SHALL combine.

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
- **WHEN** the fleet includes running, confirmed stopped, and other crews
- **THEN** Active matches running, Asleep matches confirmed stopped, and other included states appear under Other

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
