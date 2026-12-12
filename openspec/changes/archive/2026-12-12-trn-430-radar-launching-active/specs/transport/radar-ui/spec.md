# Delta spec — transport/radar-ui

## Modified Requirements

### Requirement: Status filter treats launching as active, group renamed Afloat

The fleet group and filter previously labelled "Active" SHALL be renamed **Afloat**. The Afloat triage category SHALL include crews with status `launching` in addition to `running`. Radar SHALL place launching crews in the Afloat group, count them in the Afloat fleet summary stat and the page title `N active` count, and match them with the Afloat status filter button. The running status badge SHALL use the label Afloat.

#### Scenario: Status determines triage placement (updated)
- **WHEN** the fleet includes running, launching, confirmed stopped, and other crews
- **THEN** Afloat matches running and launching, Asleep matches confirmed stopped, and other included states appear under Other

#### Scenario: Launching crew counted as active in page title
- **WHEN** the fleet includes one running crew and one launching crew
- **THEN** the page title shows `Fleet Radar (2 active)`

#### Scenario: Launching crew counted in fleet summary
- **WHEN** the fleet includes one running crew and one launching crew with a configured maximum of three
- **THEN** the fleet summary shows Afloat 2 / 3

#### Scenario: Afloat filter includes launching crews
- **WHEN** the operator selects the Afloat filter
- **THEN** both running and launching crews are shown and stopped crews are not

### Requirement: Fleet summary shows launch-capacity stats only

The fleet summary header SHALL show **Afloat** (slot usage), **Free Memory**, and **Free Disk** — the three constraints that gate a launch. It SHALL NOT show a separate Asleep count; the Asleep group heading in the fleet table already conveys that information.

#### Scenario: Summary shown with capacity limit
- **WHEN** two crews are running and the fleet reports a maximum of three active crews
- **THEN** the fleet summary shows Afloat 2 / 3, Free Memory, and Free Disk — with no Asleep stat

#### Scenario: Asleep count absent from header
- **WHEN** crews are stopped
- **THEN** no Asleep count appears in the fleet summary header
