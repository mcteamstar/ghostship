## ADDED Requirements

### Requirement: Failed authentication tracking uses bounded state

Ghostship SHALL cap failed-auth state and expire inactive keys globally while preserving active lockout semantics for bearer and dashboard authentication.

#### Scenario: Inactive callers expire
- **WHEN** The auth throttle contains expired failures for callers that do not return
- **THEN** New requests reclaim the expired entries without requiring those callers to return

#### Scenario: Failed-auth capacity is reached
- **WHEN** Concurrent requests with distinct identities reach the configured capacity
- **THEN** Tracking remains bounded and capacity handling does not erase an active lockout or silently admit untracked attempts
