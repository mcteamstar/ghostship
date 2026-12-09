# Spec Delta

## ADDED Requirements

### Requirement: Radar presents native review report state

Radar SHALL distinguish an empty report list from unsupported or unavailable reads and SHALL direct the operator to the existing Bot dashboard to read a report.

#### Scenario: Operator selects a supported report

- **WHEN** the pilot Bot has published a report
- **THEN** Radar shows report metadata and an authorized dashboard link, and mail remains available

#### Scenario: Gateway lacks report support

- **WHEN** the operator selects a Bot on an older gateway
- **THEN** Radar indicates the feature is unavailable without hiding crew mail or the Bot thread
