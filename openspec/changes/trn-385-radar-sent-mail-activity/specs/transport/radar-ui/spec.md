# Spec Delta

## MODIFIED Requirements

### Requirement: Fleet presentation and header
Radar SHALL use a full-width fleet header titled Ghostship Radar and display Ghost Academy fleet totals and freshness there. A phone inspector MAY condense that header while a crew is selected. Fleet connection errors SHALL remain visible. Radar SHALL omit the one-item Fleet sidebar. Gateway health SHALL remain a crew status. List and Cards SHALL share the fleet results and available crew actions. Fleet controls and the result count SHALL sit above the results. List SHALL use a shared set of columns across the Active, Asleep and Other groups when the pane has room for a table. Crew selection, gateway warnings, crew-sent mail totals and activity trends, available last-task times and quick actions SHALL remain discoverable in the compact list. The Active and Asleep group headings SHALL convey crew state without repeating the same badge on every row. Crew health and Captain warnings SHALL remain visible. Other states SHALL retain their own labels.

#### Scenario: Switch presentation while inspecting a crew
- **WHEN** an operator switches between List and Cards
- **THEN** search, status filter, sort order and selected crew are preserved
- **AND** crew status, attention cues and available dashboard and copy actions remain accessible

#### Scenario: Scan a long desktop list
- **WHEN** the operator scrolls the fleet results in a desktop pane with room for independent scrolling
- **THEN** fleet controls stay available and the visible table column headings stay aligned with both groups
- **AND** using a dashboard or copy action does not change the selected crew

## ADDED Requirements

### Requirement: Fleet shows internal mail activity
Radar SHALL show each crew's total unique crew-sent mail count and a cumulative sparkline for the sliding 60-minute window. The displayed window count SHALL match the sparkline, and the activity summary SHALL refresh independently of the five-second fleet poll.

#### Scenario: Crew has retained sent mail
- **WHEN** a crew has retained crew-originated messages
- **THEN** Radar shows their unique total and the cumulative one-hour activity trend in List and Cards
- **AND** multiple recipient copies of one Message-ID count once, while messages from `admiral@localhost` do not count as crew-sent mail

#### Scenario: Mail ages out of the window
- **WHEN** a crew-sent message becomes older than 60 minutes
- **THEN** it remains in the retained total and no longer contributes to the one-hour count or sparkline

#### Scenario: Crew has no sent mail
- **WHEN** the activity summary succeeds and the crew has no retained crew-sent messages
- **THEN** Radar shows a total of zero and a flat zero-activity sparkline

#### Scenario: Activity data is unavailable
- **WHEN** Radar cannot load a crew's activity summary
- **THEN** it shows an unavailable state for that crew rather than presenting zero as a successful count
